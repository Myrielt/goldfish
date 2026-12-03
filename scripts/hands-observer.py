#!/usr/bin/env python3
"""hands-observer.py — Observador de salud /hands (Etapa 4).

Consume evidencia de runs y JSONL de progreso; calcula las siete métricas
del protocolo y publica informe en docs/auditorias/hands-salud-<fecha>.md.

Métricas (protocolo):
1. coste_por_cambio_aceptado     — tokens / cambios aceptados
2. aceptacion_inicial            — % tareas done en primer intento
3. regresion                     — FALSE nuevos en gate agregado vs baseline
4. retrabajo                     — tareas bloqueadas + reintentos / total
5. coordinacion                  — overhead de merge / tiempo total
6. intervencion_humana           — escalados_operador / runs totales
7. tiempo_hasta_integracion_valida — tiempo total (start → merge OK)

Comparación explícita contra baseline v1 (Etapa 0a).
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

FLUJO = Path(os.environ.get("GOLDFISH_FLUJO") or Path(__file__).resolve().parent.parent)


def _proyecto() -> Path:
    declarado = os.environ.get("GOLDFISH_PROYECTO")
    if declarado:
        return Path(declarado).resolve()
    for p in [Path.cwd(), *Path.cwd().parents]:
        if (p / ".goldfish" / "runs").is_dir():
            return p
    try:
        r = subprocess.run(["git", "rev-parse", "--path-format=absolute",
                            "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            comun = Path(r.stdout.strip())
            return comun.parent if comun.name == ".git" else comun
    except Exception:
        pass
    try:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return Path(r.stdout.strip())
    except Exception:
        pass
    return Path.cwd()


PROYECTO = _proyecto()
RUNS = PROYECTO / ".goldfish" / "runs"
BASELINE_DIR = FLUJO / ".goldfish" / "baseline"


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def load_baseline_v1(baseline_dir: Path) -> dict | None:
    """Busca el último baseline-0a en baseline_dir."""
    if not baseline_dir.is_dir():
        return None
    files = sorted(baseline_dir.glob("baseline-0a-*.json"))
    if not files:
        return None
    latest = files[-1]
    return json.loads(latest.read_text())


def collect_runs() -> list[dict]:
    runs = []
    if not RUNS.is_dir():
        return runs
    for f in RUNS.glob("*.json"):
        if f.name.endswith(".subagentes.json") or f.name.endswith(".evidencia."):
            continue
        try:
            runs.append(json.loads(f.read_text()))
        except json.JSONDecodeError:
            pass
    return runs


def load_progreso(tema: str) -> list[dict]:
    p = RUNS / tema / "progreso.jsonl"
    return read_jsonl(p)


def load_evidencia(tema: str) -> dict[str, dict]:
    """Devuelve dict tarea_id -> evidencia (última versión)."""
    ev = {}
    if not RUNS.is_dir():
        return ev
    for f in RUNS.glob(f"{tema}.evidencia.*.json"):
        try:
            data = json.loads(f.read_text())
            # La clave puede ser tarea o subagente
            key = data.get("tarea") or data.get("subagente") or f.stem
            ev[key] = data
        except json.JSONDecodeError:
            pass
    return ev


def calculate_metrics(runs: list[dict], baseline_v1: dict | None) -> dict:
    """Calcula las 7 métricas del protocolo."""
    if not runs:
        return {
            "coste_por_cambio_aceptado": None,
            "aceptacion_inicial": None,
            "regresion": None,
            "retrabajo": None,
            "coordinacion": None,
            "intervencion_humana": None,
            "tiempo_hasta_integracion_valida": None,
            "baseline_v1_comparacion": "sin baseline v1",
        }

    # Métricas agregadas
    total_runs = len(runs)
    total_tareas = 0
    tareas_done_primer_intento = 0
    tareas_bloqueadas = 0
    tareas_reintentos = 0
    total_reintentos = 0
    escalados_operador = 0
    tiempo_total = 0.0
    merge_ok = 0
    false_agregado = 0

    for r in runs:
        # Solo runs con plan (Etapa 0b+)
        if not r.get("tareas_orden"):
            continue

        st = r.get("estado", "")
        if st == "escalado_operador":
            escalados_operador += 1

        # Tiempo hasta integración válida
        if r.get("ts_inicio") and r.get("actualizado"):
            try:
                t0 = datetime.fromisoformat(r["ts_inicio"].replace("Z", "+00:00"))
                t1 = datetime.fromisoformat(r["actualizado"].replace("Z", "+00:00"))
                tiempo_total += (t1 - t0).total_seconds()
            except Exception:
                pass

        # Gate agregado FALSE
        false_agregado += r.get("verify", {}).get("false", 0)

        # Tareas
        for tid, t in r.get("tareas", {}).items():
            total_tareas += 1
            estado = t.get("estado", "")
            if estado == "done":
                tareas_done_primer_intento += 1
            elif estado == "bloqueado":
                tareas_bloqueadas += 1
            reintentos = t.get("reintentos", 0)
            if reintentos > 0:
                tareas_reintentos += 1
                total_reintentos += reintentos

        # Merge OK
        if r.get("gate_commit", {}).get("estado") == "autorizado":
            merge_ok += 1

    # 1. coste_por_cambio_aceptado (tokens / cambios aceptados)
    # Necesitaría tokens del baseline; si no hay, None
    coste_por_cambio = None

    # 2. aceptacion_inicial
    aceptacion = round(tareas_done_primer_intento / total_tareas * 100, 1) if total_tareas else None

    # 3. regresion (FALSE en gate agregado por tarea)
    regresion = round(false_agregado / total_tareas, 2) if total_tareas else None

    # 4. retrabajo
    retrabajo = round((tareas_bloqueadas + tareas_reintentos) / total_tareas * 100, 1) if total_tareas else None

    # 5. coordinacion (overhead de merge / tiempo total)
    coordinacion = None
    if merge_ok > 0 and tiempo_total > 0:
        # Aproximación: tiempo de merge = tiempo_total / merge_ok
        coordinacion = round(tiempo_total / merge_ok / 60, 1)  # minutos

    # 6. intervencion_humana
    intervencion = round(escalados_operador / total_runs * 100, 1) if total_runs else None

    # 7. tiempo_hasta_integracion_valida
    tiempo_integracion = round(tiempo_total / merge_ok / 60, 1) if merge_ok else None

    # Comparación con baseline v1
    baseline_comp = "sin baseline v1"
    if baseline_v1:
        agg = baseline_v1.get("agregado", {})
        total_v1 = agg.get("total", {})
        if total_v1 and total_v1.get("mediana"):
            baseline_comp = f"baseline v1 mediana total: {total_v1['mediana']:.0f}s vs v2 estimado: {tiempo_integracion or 'N/A'}min"

    return {
        "coste_por_cambio_aceptado": coste_por_cambio,
        "aceptacion_inicial": aceptacion,
        "regresion": regresion,
        "retrabajo": retrabajo,
        "coordinacion": coordinacion,
        "intervencion_humana": intervencion,
        "tiempo_hasta_integracion_valida": tiempo_integracion,
        "baseline_v1_comparacion": baseline_comp,
        "raw": {
            "total_runs": total_runs,
            "total_tareas": total_tareas,
            "merge_ok": merge_ok,
            "escalados_operador": escalados_operador,
            "false_agregado": false_agregado,
        },
    }


def generate_report(metrics: dict, runs: list[dict]) -> str:
    fecha = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [
        f"# Informe de Salud /hands — {fecha}",
        "",
        f"**Runs analizados:** {metrics['raw']['total_runs']} | **Tareas totales:** {metrics['raw']['total_tareas']} | **Merges OK:** {metrics['raw']['merge_ok']}",
        "",
        "## Siete Métricas del Protocolo",
        "",
        "| Métrica | Valor | Interpretación |",
        "| --- | --- | --- |",
        f"| **Coste por cambio aceptado** | {metrics['coste_por_cambio_aceptado'] or 'N/A (requiere tokens)'} | tokens / cambio |",
        f"| **Aceptación inicial** | {metrics['aceptacion_inicial'] or 'N/A'}% | tareas done en 1er intento |",
        f"| **Regresión** | {metrics['regresion'] or 'N/A'} FALSE/tarea | FALSE en gate agregado |",
        f"| **Retrabajo** | {metrics['retrabajo'] or 'N/A'}% | tareas bloqueadas + reintentos |",
        f"| **Coordinación** | {metrics['coordinacion'] or 'N/A'} min | overhead merge / tarea |",
        f"| **Intervención humana** | {metrics['intervencion_humana'] or 'N/A'}% | runs escalados a operador |",
        f"| **Tiempo hasta integración válida** | {metrics['tiempo_hasta_integracion_valida'] or 'N/A'} min | start → merge OK |",
        "",
        "## Comparación con Baseline v1 (Etapa 0a)",
        "",
        metrics['baseline_v1_comparacion'],
        "",
        "## Detalle por Run",
        "",
        "| Tema | Estado | Tareas | Merge | FALSE | Escalado |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in runs:
        if not r.get("tareas_orden"):
            continue
        lines.append(f"| {r['tema']} | {r.get('estado','?')} | {len(r.get('tareas',{}))} | "
                     f"{'✅' if r.get('gate_commit',{}).get('estado')=='autorizado' else '❌'} | "
                     f"{r.get('verify',{}).get('false',0)} | "
                     f"{'⚠️' if r.get('estado')=='escalado_operador' else '—'} |")

    lines += [
        "",
        "## Detalle de Evidencia",
        "",
    ]
    for r in runs:
        if not r.get("tareas_orden"):
            continue
        lines.append(f"### {r['tema']}")
        for tid, t in r.get("tareas", {}).items():
            ejes = f"ejecucion={t.get('ejecucion','-')} conformidad={t.get('conformidad','-')} validacion={t.get('validacion','-')} integracion={t.get('integracion','-')}"
            lines.append(f"- **{tid}**: {t.get('estado','?')} · {ejes}")

    lines += [
        "",
        f"_Generado: {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}_",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true", help="escribir informe en docs/auditorias/hands-salud-<fecha>.md")
    ap.add_argument("--json", action="store_true", help="salida JSON a stdout")
    ap.add_argument("--baseline-dir", default=str(BASELINE_DIR), help="directorio de baselines v1")
    a = ap.parse_args()

    baseline_dir = Path(a.baseline_dir)

    runs = collect_runs()
    baseline_v1 = load_baseline_v1(baseline_dir)
    metrics = calculate_metrics(runs, baseline_v1)

    if a.json:
        print(json.dumps(metrics, indent=2, ensure_ascii=False))
        return 0

    report = generate_report(metrics, runs)
    print(report)

    if a.write:
        out_dir = PROYECTO / "docs" / "auditorias"
        out_dir.mkdir(parents=True, exist_ok=True)
        fecha = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        out_path = out_dir / f"hands-salud-{fecha}.md"
        out_path.write_text(report)
        print(f"\nInforme escrito: {out_path}")

    return 0


if __name__ == "__main__":
    import subprocess
    import argparse
    sys.exit(main())