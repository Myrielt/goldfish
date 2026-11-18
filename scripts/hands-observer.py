#!/usr/bin/env python3
"""hands-observer.py — el lazo de auto-mejora de /hands.

Lee la memoria de runs que `hands-run.py` dejó en `.goldfish/runs/` (fuera del
worktree a propósito: medido el 2026-11-13, borrar el worktree borraba la
historia) y produce dos cosas:

1. **Salud del flujo**: runs por estado, tareas, rondas, qué comprobación del
   gate yerra más, qué UNVERIFIABLE se repite (trabajo que nadie declara).
2. **Hallazgos de auto-mejora**: anti-patrones medibles, cada uno con los seis
   campos del contrato único (`.opencode/goldfish/plantilla-hallazgo.md`),
   numerados —que es lo que convierte una observación en trabajo.

Anti-patrones que detecta (cada uno con su efectyo en el informe):
- run colgado: worktree borrado con el run todavía `en-curso`.
- convergido con pendientes: el run se cerró declarando deuda.
- report sin verify: artefacto escrito con los hechos medidos vacíos.
- gate no corregido: run convergido con la última corrida en FALSE.
- tarea sin nota: ejecución que no dejó aprendizaje.
- run revertido: tocó terreno prohibido (producto) y hubo que revertir.
- memoria perdida: RUNS vacío pero existen artefactos hands-* previos.

Uso:
    python3 scripts/hands-observer.py            # informe por stdout
    python3 scripts/hands-observer.py --write    # escribe docs/auditorias/hands-salud-<fecha>.md
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def _proyecto() -> Path:
    """Raíz del proyecto: `GOLDFISH_PROYECTO`, o el toplevel de git, o el cwd."""
    declarado = os.environ.get("GOLDFISH_PROYECTO")
    if declarado:
        return Path(declarado).resolve()
    # Ancla de estado: el ancestro más cercano con .goldfish/runs. Así un cwd
    # dentro de un worktree o de un repo anidado encuentra el estado real.
    for p in [Path.cwd(), *Path.cwd().parents]:
        if (p / ".goldfish" / "runs").is_dir():
            return p
    try:
        # --git-common-dir apunta al .git del repo principal también cuando el
        # cwd es un worktree: el estado debe ser uno, no uno por worktree.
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


# El observador mide el PROYECTO (estado y artefactos), no el kit (código).
PROYECTO = _proyecto()
RUNS = PROYECTO / ".goldfish" / "runs"
WORKTREES = PROYECTO / ".goldfish" / "worktrees"
ARTEFACTOS = PROYECTO / "docs" / "auditorias"

SEV = {"Block🔴": 0, "Major🟡": 1, "Nit🟢": 2}

# Tarea declarada "bajo" que supera esto en duración real subestima la
# planificación: el dato existe desde ts_inicio + ts por tarea (2026-11-14).
UMBRAL_SUBESTIMACION_MIN = 20


def hallazgo(n: int, sev: str, ambito: str, discrepancia: str, fundamento: str,
             efecto: str, accion: str) -> dict:
    return {"n": n, "sev": sev, "ambito": ambito, "disc": discrepancia,
            "fundo": fundamento, "efecto": efecto, "accion": accion}


def observar() -> tuple[list[dict], list[dict]]:
    states = sorted(RUNS.glob("*.json")) if RUNS.exists() else []
    runs = []
    for p in states:
        if p.name.endswith(".verify.json") or p.name.endswith("-enjambre.json"):
            continue  # la memoria del meta-enjambre no es un run (falso medido 2026-11-13)
        try:
            runs.append((p.name[:-5], json.loads(p.read_text())))
        except json.JSONDecodeError:
            runs.append((p.name[:-5], {"estado": "estado-corrupto"}))
    hallazgos: list[dict] = []
    n = 0

    if not runs:
        previos = sorted(ARTEFACTOS.glob("hands-*.md")) if ARTEFACTOS.exists() else []
        if previos:
            hallazgos.append(hallazgo(1, "Major🟡", ".goldfish/runs/",
                "no hay memoria de runs pero sí artefactos hands-* previos",
                f"{len(previos)} artefactos en docs/auditorias/ y 0 estados en .goldfish/runs/",
                "sin estados no hay salud que medir: el lazo de auto-mejora se queda ciego",
                "revisar si los runs se crearon antes del fix de persistencia (2026-11-13)"))
        return [], hallazgos

    # anti-patrones por run
    colgados = convergidos_con_pendientes = sin_verify = false_convergidos = 0
    tareas_sin_nota = revertidos = 0
    subestimadas: list[tuple[str, str, int]] = []  # (tema, tarea, minutos reales)
    skills_sin_registrar = 0
    for tema, st in runs:
        wt = Path(st["worktree_abs"]) if st.get("worktree_abs") else WORKTREES / tema
        if st.get("estado") == "en-curso" and not wt.exists():
            colgados += 1
        if st.get("estado") == "convergido" and st.get("pendientes"):
            convergidos_con_pendientes += 1
        if st.get("informe_escrito") and not st.get("verify", {}).get("rows"):
            sin_verify += 1
        if st.get("estado") == "convergido" and st.get("verify", {}).get("false", 0) > 0:
            false_convergidos += 1
        if any(not v.get("nota") for v in st.get("tareas", {}).values() if v.get("estado") == "done"):
            tareas_sin_nota += 1
        if st.get("revertido"):
            revertidos += 1
        # estimación declarada vs duración real (ts_inicio y ts por tarea)
        prev = st.get("ts_inicio")
        tareas_ordenadas = sorted(st.get("tareas", {}).items(),
                                  key=lambda kv: kv[1].get("ts") or 0)
        for tid, tv in tareas_ordenadas:
            ts = tv.get("ts")
            if (tv.get("estado") == "done" and tv.get("estimacion") == "bajo"
                    and ts and prev and ts > prev):
                dur_min = round((ts - prev) / 60e9)
                if dur_min > UMBRAL_SUBESTIMACION_MIN:
                    subestimadas.append((tema, tid, dur_min))
            if ts:
                prev = ts
        dones = [v for v in st.get("tareas", {}).values() if v.get("estado") == "done"]
        if dones and not any(v.get("skills") for v in dones):
            skills_sin_registrar += 1

    if revertidos:
        n += 1
        hallazgos.append(hallazgo(n, "Block🔴", "frontera de terreno",
            f"{revertidos} run(s) marcados revertidos",
            "campo revertido=true en el estado del run",
            "el runbook permitió tocar terreno del producto: la muestra gratis salió cara",
            "mantener la prohibición de hands.md y no crear excepciones sin registro"))
    if false_convergidos:
        n += 1
        hallazgos.append(hallazgo(n, "Block🔴", "gate determinista",
            f"{false_convergidos} run(s) convergidos con su última corrida en FALSE",
            "estado=convergido con verify.false>0 al cierre",
            "el gate no bloquea: converger con FALSE es gate-hacking, no verificación",
            "endurecer cmd_report: negarse a converger con FALSE sin revertido o escalado"))
    if colgados:
        n += 1
        hallazgos.append(hallazgo(n, "Major🟡", "worktrees",
            f"{colgados} run(s) en-curso sin worktree",
            "worktree borrado con estado en-curso",
            "el run parece vivo y no lo está: la reanudación falla silenciosamente",
            "marcar run colgado como tope-alcanzado y exigir worktree para reanudar"))
    if sin_verify:
        n += 1
        hallazgos.append(hallazgo(n, "Major🟡", "artefacto",
            f"{sin_verify} artefacto(s) escritos sin hechos medidos",
            "informe_escrito presente con verify.rows vacío",
            "el artefacto parece ejecución y no lo es: documento que adorna",
            "cmd_report debe negar el informe sin verify previo (ya añade pendiente: pasarlo a rechazo)"))
    if convergidos_con_pendientes:
        n += 1
        hallazgos.append(hallazgo(n, "Nit🟢", "cierre",
            f"{convergidos_con_pendientes} run(s) convergidos con pendientes",
            "estado=convergido con lista de pendientes no vacía",
            "la deuda se cierra en palabra y queda abierta en los hechos",
            "distinguir convergido-limpio de convergido-con-deuda en el estado"))
    if tareas_sin_nota:
        n += 1
        hallazgos.append(hallazgo(n, "Nit🟢", "tareas",
            f"{tareas_sin_nota} run(s) con tareas done sin nota",
            "tarea done con campo nota vacío",
            "sin nota no hay aprendizaje por tarea: el run no enseña nada",
            "exigir --nota o declarar la excepción"))
    if subestimadas:
        n += 1
        detalle = ", ".join(f"{t}/{tid} ({m} min)" for t, tid, m in subestimadas[:5])
        hallazgos.append(hallazgo(n, "Major🟡", "planificacion",
            f"{len(subestimadas)} tarea(s) declaradas 'bajo' superaron {UMBRAL_SUBESTIMACION_MIN} min reales",
            detalle,
            "la estimación declarativa no discrimina: la próxima tarea del mismo porte se planifica igual de ciega",
            "trocearla o reclasificarla 'alto' al replanificar; el dato sale de ts_inicio vs ts de la tarea"))
    if skills_sin_registrar:
        n += 1
        hallazgos.append(hallazgo(n, "Nit🟢", "tareas",
            f"{skills_sin_registrar} run(s) con tareas done y ninguna skill registrada",
            "campo skills vacío en todas las tareas done del run",
            "sin registro no hay forma de saber si el inventario del flujo (docs/reference/skills-flujo.md) se usa",
            "registrar --skills al cerrar cada tarea, o 'ninguna' explícito"))

    return runs, hallazgos


def escribir_informe(runs: list[tuple[str, dict]], hallazgos: list[dict], ruta: Path) -> None:
    filas = ["# Salud del flujo /hands", "",
             f"**Fecha:** {time.strftime('%Y-%m-%d')} · **Runs observados:** {len(runs)}", "",
             "## Hechos medidos", "",
             f"- runs en memoria: {len(runs)}",
             f"- runs revertidos: {sum(1 for _, s in runs if s.get('revertido'))}",
             f"- runs con gate en FALSE al cierre: "
             f"{sum(1 for _, s in runs if s.get('verify', {}).get('false', 0) > 0)}"]
    estados: dict[str, int] = {}
    for _, st in runs:
        estados[st.get("estado", "?")] = estados.get(st.get("estado", "?"), 0) + 1
    filas += ["", "| Estado | Runs |", "| --- | --- |"]
    filas += [f"| {k} | {v} |" for k, v in sorted(estados.items())]
    filas += ["", "## Hallazgos de ejecución", ""]
    if hallazgos:
        filas += ["| # | Severidad | Ámbito | Discrepancia | Fundamento | Efecto | Acción |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for h in hallazgos:
            filas.append(f"| {h['n']} | {h['sev']} | {h['ambito']} | {h['disc']} | {h['fundo']} "
                         f"| {h['efecto']} | {h['accion']} |")
    else:
        filas.append("Sin anti-patrones medibles en la muestra. Muestra pequeña: no es prueba de salud.")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(filas) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true", help="escribe docs/auditorias/hands-salud-<fecha>.md")
    a = ap.parse_args()

    runs, hallazgos = observar()
    lineas = [f"# Salud del flujo /hands — {time.strftime('%Y-%m-%d')}", "",
              f"Runs observados: {len(runs)}"]
    for tema, st in runs:
        lineas.append(f"  - {tema}: {st.get('estado','?')} · tareas {st.get('tarea_actual',0)}"
                      f"/{st.get('tareas_total','?')} · FALSE {st.get('verify',{}).get('false','?')}"
                      f" · revertido={st.get('revertido', False)}")
    lineas += ["", f"Hallazgos de auto-mejora: {len(hallazgos)}"]
    for h in hallazgos:
        lineas.append(f"  {h['n']}. [{h['sev']}] {h['ambito']}: {h['disc']}")
        lineas.append(f"     efecto: {h['efecto']}")
        lineas.append(f"     acción: {h['accion']}")
    print("\n".join(lineas))
    if a.write:
        ruta = ARTEFACTOS / f"hands-salud-{time.strftime('%Y-%m-%d')}.md"
        escribir_informe(runs, hallazgos, ruta)
        print(f"\nescrito: {ruta.relative_to(PROYECTO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
