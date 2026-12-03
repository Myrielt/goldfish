#!/usr/bin/env python3
"""measure-baseline.py — Etapa 0a: medir antes de construir andamiaje.

Lanza N corridas completas de `/hands` sobre un repo real y mide, por fase, el
tiempo de pared que consume el flujo tal como está hoy:

    start  ->  agente  ->  test  ->  task  ->  verify  ->  report

Qué mide y qué no:

- Mide orquestación (start/task/verify/report), trabajo del agente y build.
- NO mide calidad del cambio, coste por cambio aceptado ni tokens si la salida
  de `opencode run --format json` no los expone. Lo que falta se declara
  `no_verificado`; no se estima.
- `verify` corre antes de `report`, así que el check `artefacto_ejecucion` sale
  FALSE por construcción del runner. Se cuenta y se separa del resto del gate.

Cada corrida usa un tema único, su worktree y su estado. Al terminar se borran
worktree, rama y memoria del run; los logs quedan como evidencia. `--keep`
conserva todo para inspección.

Sin dependencias externas. No commitea ni pushea.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HANDS = ROOT / "scripts" / "hands-run.py"
TERRENOS = ROOT / "reference" / "terrenos"
DEFAULT_DESIGN = ROOT / "reference" / "baseline" / "diseno-baseline.md"
DEFAULT_REPO = Path(os.environ.get("GOLDFISH_REPO", "/ruta/al/proyecto"))
BASE_DIR = ROOT / ".goldfish" / "baseline"
LOGS = BASE_DIR / "logs"

# Mismo patrón que declara `reference/terrenos/rust-demo.json`.
SUITE_RE = re.compile(
    r"test result: (?P<estado>\w+)\. (?P<passed>\d+) passed; (?P<failed>\d+) failed"
)

PROMPT = """Trabajas en un worktree aislado de este repositorio. La ruta del worktree es:
{worktree_path}

Implementa SOLO la tarea t1 de un fixture de medición. No es una feature de producto.

1. Crea el fichero {worktree_path}/crates/domain/src/baseline_probe.rs con exactamente este contenido:

//! Sonda de medición del baseline 0a. Sin lógica de negocio.

/// Devuelve el valor recibido. La identidad hace trivial el test.
pub fn baseline_probe(value: u32) -> u32 {{
    value
}}

#[cfg(test)]
mod tests {{
    use super::*;

    #[test]
    fn baseline_probe_devuelve_el_mismo_valor() {{
        assert_eq!(baseline_probe(7), 7);
    }}
}}

2. Añade la línea `pub mod baseline_probe;` a {worktree_path}/crates/domain/src/lib.rs, en el bloque de módulos y en orden alfabético (entre `affiliate` y `budget`).

Reglas duras:
- Usa rutas ABSOLUTAS para todas las operaciones de archivo (read, write, edit).
- No toques ningún otro fichero.
- No añadas dependencias.
- No ejecutes cargo, tests ni builds: el harness los corre después.
- No commitees ni hagas push.

Cuando termines, responde solo con la lista de ficheros que modificaste."""


# ---------- utilidades ----------

def ahora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def git(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                           text=True, timeout=120)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def run_timed(cmd: list[str], cwd: Path, env: dict, timeout: int, prefix: Path) -> dict:
    """Ejecuta un comando y devuelve tiempo de pared y resultado. En timeout mata
    el grupo de procesos completo: `opencode` y `cargo` tienen hijos."""
    prefix.parent.mkdir(parents=True, exist_ok=True)
    out_log = Path(str(prefix) + ".out.log")
    err_log = Path(str(prefix) + ".err.log")
    t0 = time.perf_counter()
    inicio = ahora()
    timed_out = False
    p = subprocess.Popen(cmd, cwd=str(cwd), env=env, text=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        out, err = p.communicate()
    segundos = round(time.perf_counter() - t0, 3)
    out = out or ""
    err = err or ""
    out_log.write_text(out)
    err_log.write_text(err)
    meta = {"comando": cmd, "cwd": str(cwd), "inicio": inicio,
            "segundos": segundos, "rc": p.returncode, "timeout": timed_out}
    Path(str(prefix) + ".meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return {"segundos": segundos, "rc": p.returncode, "timeout": timed_out,
            "inicio": inicio, "log": str(out_log)}


def extract_tokens(log_path: Path) -> dict:
    """Tokens desde la salida JSON de opencode. En el esquema medido (2026-11-18)
    cada evento `step_finish` trae el uso de ese paso; se suman los pasos. Si no
    hay eventos de paso, se toma el último bloque y se declara el método."""
    if not log_path.exists():
        return {"estado": "no_verificado", "valor": None,
                "motivo": "sin log de salida del agente"}
    texto = log_path.read_text(errors="replace")
    eventos = []
    for line in texto.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            eventos.append(json.loads(line))
        except json.JSONDecodeError:
            continue

    def flatten(obj: dict, prefix: str = "") -> dict:
        plano = {}
        for kk, vv in obj.items():
            clave = f"{prefix}{kk}"
            if isinstance(vv, (int, float)) and not isinstance(vv, bool):
                plano[clave] = vv
            elif isinstance(vv, dict):
                plano.update(flatten(vv, clave + "."))
        return plano

    def bloques(obj) -> list[dict]:
        out: list[dict] = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                if str(k).lower() in ("tokens", "usage", "token_usage") and isinstance(v, dict):
                    plano = flatten(v)
                    if plano:
                        out.append(plano)
                out += bloques(v)
        elif isinstance(obj, list):
            for item in obj:
                out += bloques(item)
        return out

    pasos: list[dict] = []
    otros: list[dict] = []
    costes_paso: list[float] = []
    for evento in eventos:
        tipo = str(evento.get("type") or "")
        parte = evento.get("part") or {}
        es_paso = tipo in ("step_finish", "step-finish") or \
            str(parte.get("type") or "") in ("step_finish", "step-finish")
        encontrados = bloques(evento)
        if es_paso:
            pasos += encontrados
            coste = parte.get("cost", evento.get("cost"))
            if isinstance(coste, (int, float)) and not isinstance(coste, bool):
                costes_paso.append(float(coste))
        else:
            otros += encontrados

    if not pasos and not otros:
        return {"estado": "no_verificado", "valor": None,
                "motivo": "la salida --format json no contiene contadores de tokens",
                "eventos_json": len(eventos)}

    if pasos:
        suma: dict = {}
        for bloque in pasos:
            for k, v in bloque.items():
                suma[k] = suma.get(k, 0) + v
        valor = suma
        metodo = f"suma de {len(pasos)} bloques step_finish"
        ultimo = pasos[-1]
    else:
        valor = otros[-1]
        metodo = "último bloque (sin eventos step_finish)"
        ultimo = otros[-1]

    return {"estado": "reportado", "valor": valor,
            "coste": round(sum(costes_paso), 6) if costes_paso else None,
            "metodo": metodo,
            "ultimo_bloque": ultimo,
            "eventos_json": len(eventos),
            "fuente": str(log_path)}


def parse_suite(log_path: Path) -> dict:
    if not log_path.exists():
        return {"passed": 0, "failed": 0, "resumenes": 0, "fuente": None}
    texto = log_path.read_text(errors="replace")
    passed = failed = resumenes = 0
    for m in SUITE_RE.finditer(texto):
        resumenes += 1
        passed += int(m.group("passed"))
        failed += int(m.group("failed"))
    return {"passed": passed, "failed": failed, "resumenes": resumenes,
            "fuente": str(log_path)}


def state_path(tema: str) -> Path:
    return ROOT / ".goldfish" / "runs" / f"{tema}.json"


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def read_gate(tema: str) -> dict | None:
    data = read_json(ROOT / ".goldfish" / "runs" / f"{tema}.verify.json")
    if not data:
        return None
    rows = data.get("rows") or []
    por_id = {}
    for r in rows:
        if r.get("verdict") == "FALSE":
            por_id[r.get("id", "?")] = r.get("evidence", "")
    return {"false": sum(1 for r in rows if r.get("verdict") == "FALSE"),
            "unverifiable": sum(1 for r in rows if r.get("verdict") == "UNVERIFIABLE"),
            "na": sum(1 for r in rows if r.get("verdict") == "N/A"),
            "verdicts": {r.get("id", "?"): r.get("verdict") for r in rows},
            "false_por_id": por_id,
            "filas": len(rows)}


def cleanup(tema: str, repo: Path) -> dict:
    """Borra worktree, rama y memoria del run. Los logs no se tocan."""
    resultado = {"worktree": None, "rama": None, "estado": None, "artefacto": None, "errores": []}
    st = read_json(state_path(tema)) or {}
    wt = Path(st["worktree_abs"]) if st.get("worktree_abs") else None
    rama = st.get("rama")
    if wt and wt.exists():
        rc, out = git(["worktree", "remove", "--force", str(wt)], repo)
        resultado["worktree"] = "borrado" if rc == 0 else f"falló: {out.strip()[:300]}"
        if rc != 0:
            resultado["errores"].append("worktree remove")
    elif wt:
        resultado["worktree"] = "ya no existía"
    git(["worktree", "prune"], repo)
    if rama:
        rc, out = git(["branch", "-D", rama], repo)
        resultado["rama"] = "borrada" if rc == 0 else f"falló: {out.strip()[:300]}"
        if rc != 0:
            resultado["errores"].append("branch -D")
    informe = st.get("informe")
    if informe and tema in Path(informe).name:
        p = ROOT / informe
        if p.exists():
            p.unlink()
            resultado["artefacto"] = "borrado"
    runs = ROOT / ".goldfish" / "runs"
    if runs.is_dir():
        for p in runs.glob(f"{tema}*"):
            p.unlink(missing_ok=True)
    resultado["estado"] = "borrado" if not state_path(tema).exists() else "quedó estado"
    return resultado


def agg(valores: list[float]) -> dict | None:
    if not valores:
        return None
    n = len(valores)
    return {"n": n,
            "mediana": round(statistics.median(valores), 3),
            "media": round(statistics.fmean(valores), 3),
            "desv": round(statistics.stdev(valores), 3) if n > 1 else None,
            "min": round(min(valores), 3),
            "max": round(max(valores), 3)}


def entorno(repo: Path, opencode: str) -> dict:
    rc, commit = git(["rev-parse", "HEAD"], repo)
    rc2, rama = git(["rev-parse", "--abbrev-ref", "HEAD"], repo)
    rc3, dirty = git(["status", "--porcelain"], repo)
    cpu = ""
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    rc4, version = git(["--version"], repo)
    return {
        "fecha": ahora(),
        "host": platform.node(),
        "kernel": platform.release(),
        "cpu": cpu,
        "nproc": os.cpu_count(),
        "python": platform.python_version(),
        "git": version.strip() if rc4 == 0 else "no verificado",
        "opencode": opencode_version(opencode),
        "repo": str(repo),
        "commit": commit.strip() if rc == 0 else None,
        "rama": rama.strip() if rc2 == 0 else None,
        "dirty": [l for l in dirty.splitlines() if l.strip()] if rc3 == 0 else [],
    }


def opencode_version(binario: str) -> str:
    try:
        r = subprocess.run([binario, "--version"], capture_output=True, text=True, timeout=30)
        return (r.stdout or r.stderr).strip() or "sin versión"
    except (OSError, subprocess.TimeoutExpired):
        return "no verificado"


# ---------- preflight ----------

def resolve_terreno(nombre: str) -> Path | None:
    p = Path(nombre)
    if p.is_file():
        return p
    cand = TERRENOS / f"{nombre}.json"
    return cand if cand.is_file() else None


def preflight(args) -> tuple[bool, list[str], list[str]]:
    """Devuelve (ok, errores, avisos). No escribe nada."""
    errores: list[str] = []
    avisos: list[str] = []
    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        errores.append(f"el repo no existe: {repo}")
    else:
        rc, out = git(["rev-parse", "--show-toplevel"], repo)
        if rc != 0:
            errores.append(f"el repo no es un árbol git: {repo}")
        else:
            toplevel = Path(out.strip()).resolve()
            if toplevel != repo:
                avisos.append(f"--repo no es la raíz del repo; la raíz es {toplevel}")

    design = Path(args.design).expanduser().resolve()
    if not design.is_file():
        errores.append(f"el diseño no existe: {design}")
    else:
        texto = design.read_text(errors="replace")
        if not ("## Norte" in texto or "## Problema y objetivo" in texto):
            errores.append("al diseño le falta `## Norte` (o `## Problema y objetivo`)")
        if "## Detailed Implementation Plan" not in texto:
            errores.append("al diseño le falta `## Detailed Implementation Plan`")

    if not HANDS.is_file():
        errores.append(f"falta el runner: {HANDS}")
    if not args.opencode:
        errores.append("no se encontró el binario de opencode; usa --opencode RUTA")
    if not args.no_test and not shutil.which("cargo"):
        errores.append("cargo no está en PATH; sin fase test usa --no-test (mide menos)")

    if args.terreno != "auto":
        desc = resolve_terreno(args.terreno)
        if not desc:
            errores.append(f"terreno no encontrado en el catálogo: {args.terreno}")
        else:
            d = read_json(desc) or {}
            raiz = Path(d.get("raiz", "")).resolve()
            if not raiz.is_dir():
                errores.append(f"la raíz del terreno no existe: {raiz}")
            elif repo.is_dir() and raiz != repo:
                avisos.append(f"la raíz del terreno ({raiz}) no coincide con --repo ({repo})")
    elif not any((repo / m).exists() for m in ("Cargo.toml", "package.json", "pyproject.toml", "setup.py")):
        avisos.append("terreno auto y el repo no tiene marcadores reconocibles: el gate saldrá vacío")

    if args.runs < 0 or (args.runs == 0 and not args.continuar):
        errores.append("--runs debe ser >= 1 (0 solo vale con --continuar para re-agregar)")
    return not errores, errores, avisos


def print_plan(args, repo: Path, design: Path) -> None:
    print("Preflight OK")
    print(f"  repo:    {repo}")
    print(f"  diseño:  {design}")
    print(f"  terreno: {args.terreno}")
    print(f"  agente:  {args.agente}" + (f" (modelo {args.modelo})" if args.modelo else ""))
    print(f"  corridas: {args.runs}")
    print(f"  test:    {'omitido (--no-test)' if args.no_test else 'cargo test -p domain baseline_probe'}")
    print("\nPor corrida (tema único por iteración):")
    print(f"  python3 {HANDS} start <tema> --design {design} --approved ... --terreno {args.terreno}")
    print(f"  {args.opencode} run --agent {args.agente} --format json --auto --archived <prompt>  (cwd=worktree)")
    print("  cargo test -p domain baseline_probe  (cwd=worktree, CARGO_TARGET_DIR del repo)")
    print(f"  python3 {HANDS} task <tema> t1 --estado done|fail --nota ...")
    print(f"  python3 {HANDS} verify <tema> --test-log <log>")
    print(f"  python3 {HANDS} report <tema>")
    print("  limpieza: git worktree remove --force · git branch -D · borrar estado del run")


# ---------- una corrida ----------

def one_run(args, i: int, repo: Path, design: Path, env: dict) -> dict:
    sello = time.strftime("%Y%m%d-%H%M%S")
    tema = f"base0a-{sello}-{i}-{uuid.uuid4().hex[:4]}"
    rec: dict = {"i": i, "tema": tema, "fases": {}, "notas": [],
                 "tokens": None, "gate": None, "estado_run": None,
                 "trabajo": {"fichero_nuevo": None, "modulo_declarado": None,
                             "test": None, "ok": False, "diff": None}}
    wt = None
    try:
        rec["fases"]["start"] = run_timed(
            [sys.executable, str(HANDS), "start", tema,
             "--design", str(design),
             "--approved", f"baseline 0a · corrida {i}/{args.runs} · fixture de medición",
             "--metrica", "t1 implementada y test en verde; tiempos de pared por fase",
             "--tasks", "1",
             "--terreno", args.terreno],
            ROOT, env, args.timeout, LOGS / f"{tema}.start")
        if rec["fases"]["start"]["rc"] != 0:
            rec["notas"].append("start falló: no hay run que medir")
            return rec

        st = read_json(state_path(tema)) or {}
        wt = Path(st["worktree_abs"]) if st.get("worktree_abs") else None
        if not wt or not wt.is_dir():
            rec["notas"].append("start no dejó worktree: no hay dónde trabajar")
            return rec
        rec["contexto"] = {"worktree": str(wt), "rama": st.get("rama"), "base": st.get("base")}

        rec["fases"]["agente"] = run_timed(
            [args.opencode, "run", "--agent", args.agente, "--format", "json",
             "--auto", "--archived", "--title", f"baseline {tema}"]
            + (["--model", args.modelo] if args.modelo else [])
            + [PROMPT.format(worktree_path=str(wt))],
            wt, env, args.agent_timeout, LOGS / f"{tema}.agente")
        rec["tokens"] = extract_tokens(Path(str(LOGS / f"{tema}.agente") + ".out.log"))

        nuevo = wt / "crates" / "domain" / "src" / "baseline_probe.rs"
        lib = wt / "crates" / "domain" / "src" / "lib.rs"
        rec["trabajo"]["fichero_nuevo"] = nuevo.is_file()
        rec["trabajo"]["modulo_declarado"] = bool(
            lib.is_file() and "pub mod baseline_probe;" in lib.read_text(errors="replace"))
        rc_diff, diff = git(["-C", str(wt), "status", "--porcelain"], repo)
        rec["trabajo"]["diff"] = diff.strip().splitlines() if rc_diff == 0 else []
        rec["trabajo"]["ficheros_declarados"] = len(rec["trabajo"]["diff"] or [])

        if not args.no_test:
            log_test = LOGS / f"{tema}.test.out.log"
            rec["fases"]["test"] = run_timed(
                ["cargo", "test", "-p", "domain", "baseline_probe"],
                wt, env, args.test_timeout, LOGS / f"{tema}.test")
            rec["trabajo"]["test"] = parse_suite(log_test)
        else:
            rec["notas"].append("fase test omitida: no se comprobó compilación ni test")

        test = rec["trabajo"]["test"]
        test_ok = bool(test and test["passed"] >= 1 and test["failed"] == 0)
        rec["trabajo"]["ok"] = bool(
            rec["trabajo"]["fichero_nuevo"] and rec["trabajo"]["modulo_declarado"]
            and (args.no_test or test_ok))
        estado_tarea = "done" if rec["trabajo"]["ok"] else "fail"
        nota = (f"fichero={rec['trabajo']['fichero_nuevo']} "
                f"modulo={rec['trabajo']['modulo_declarado']} "
                f"test={test['passed'] if test else 'omitido'}")

        rec["fases"]["task"] = run_timed(
            [sys.executable, str(HANDS), "task", tema, "t1",
             "--estado", estado_tarea, "--nota", nota],
            ROOT, env, args.timeout, LOGS / f"{tema}.task")

        cmd_verify = [sys.executable, str(HANDS), "verify", tema]
        if not args.no_test:
            cmd_verify += ["--test-log", str(LOGS / f"{tema}.test.out.log")]
        rec["fases"]["verify"] = run_timed(
            cmd_verify, ROOT, env, args.timeout, LOGS / f"{tema}.verify")
        rec["gate"] = read_gate(tema)

        rec["fases"]["report"] = run_timed(
            [sys.executable, str(HANDS), "report", tema],
            ROOT, env, args.timeout, LOGS / f"{tema}.report")
        st2 = read_json(state_path(tema)) or {}
        rec["estado_run"] = st2.get("estado")
        rec["informe"] = st2.get("informe")

        fases = rec["fases"]
        rec["total_s"] = round(sum(v["segundos"] for v in fases.values()), 3)
        rec["ok"] = bool(rec["trabajo"]["ok"] and not any(v["timeout"] for v in fases.values()))
        return rec
    finally:
        if not args.keep:
            rec["limpieza"] = cleanup(tema, repo)
        else:
            rec["limpieza"] = {"omitida": "--keep", "worktree": str(wt) if wt else None}


# ---------- informe ----------

def agregar(runs: list[dict]) -> dict:
    fases = ("start", "agente", "test", "task", "verify", "report")
    todas = {f: agg([r["fases"][f]["segundos"] for r in runs
                     if f in r["fases"] and r["fases"][f].get("segundos") is not None])
             for f in fases}
    totales = [r["total_s"] for r in runs if r.get("total_s") is not None]
    calientes = [r["total_s"] for r in runs[1:] if r.get("total_s") is not None]
    consumos = []
    costes = []
    for r in runs:
        t = r.get("tokens") or {}
        v = t.get("valor") or {}
        if t.get("estado") == "reportado" and v:
            consumos.append(v.get("input", 0) + v.get("output", 0) + v.get("reasoning", 0))
            if t.get("coste") is not None:
                costes.append(t["coste"])
    return {"fases": todas, "total": agg(totales), "total_caliente": agg(calientes),
            "trabajo_ok": sum(1 for r in runs if r.get("ok")),
            "gate_sin_false": sum(1 for r in runs if r.get("gate") and r["gate"]["false"] == 0),
            "tokens_reportados": sum(1 for r in runs if (r.get("tokens") or {}).get("estado") == "reportado"),
            "tokens_mediana": round(statistics.median(consumos), 1) if consumos else None,
            "coste_total": round(sum(costes), 6) if costes else None}


def limites() -> list[str]:
    return [
        "El agente no compila ni ejecuta tests; la fase test corre después y mide el build.",
        "El worktree comparte CARGO_TARGET_DIR con el repo: la primera corrida paga caché frío.",
        "Los tokens se leen de los bloques step_finish de opencode y se suman; si la salida no los trae, quedan no_verificado.",
        "verify corre antes de report, así que artefacto_ejecucion sale FALSE por construcción; se cuenta aparte en gate.false_por_id.",
        "No mide calidad del cambio ni coste por cambio aceptado (B-02 sigue abierto).",
        "Una corrida no prueba el paralelismo: es la línea base contra la que Etapa 1 comparará.",
    ]


def imprimir_resumen(doc: dict, out: Path) -> None:
    ag = doc["agregado"]
    print(f"\nBaseline 0a · {len(doc['runs'])} corridas · {doc['entorno']['repo']} "
          f"@ {(doc['entorno']['commit'] or 'sin commit')[:12]}")
    print(f"{'fase':<10} {'n':>3} {'mediana':>9} {'media':>9} {'desv':>9} {'min':>9} {'max':>9}")
    for fase in ("start", "agente", "test", "task", "verify", "report"):
        a = ag["fases"].get(fase)
        if not a:
            continue
        print(f"{fase:<10} {a['n']:>3} {a['mediana']:>9.2f} {a['media']:>9.2f} "
              f"{(a['desv'] if a['desv'] is not None else 0):>9.2f} {a['min']:>9.2f} {a['max']:>9.2f}")
    t = ag["total"]
    if t:
        print(f"{'TOTAL':<10} {t['n']:>3} {t['mediana']:>9.2f} {t['media']:>9.2f} "
              f"{(t['desv'] if t['desv'] is not None else 0):>9.2f} {t['min']:>9.2f} {t['max']:>9.2f}")
    print(f"\ntrabajo correcto: {ag['trabajo_ok']}/{len(doc['runs'])} · "
          f"gate sin FALSE: {ag['gate_sin_false']}/{len(doc['runs'])} · "
          f"tokens reportados: {ag['tokens_reportados']}/{len(doc['runs'])}")
    if ag.get("tokens_mediana") is not None:
        print(f"tokens por corrida (input+output+reasoning): mediana {ag['tokens_mediana']:.0f}"
              + (f" · coste total {ag['coste_total']}" if ag.get("coste_total") is not None else ""))
    falsos: dict[str, int] = {}
    for r in doc["runs"]:
        for ident in ((r.get("gate") or {}).get("false_por_id") or {}):
            falsos[ident] = falsos.get(ident, 0) + 1
    if falsos:
        print("FALSE por check: " + ", ".join(f"{k}×{v}" for k, v in sorted(falsos.items())))
    for r in doc["runs"]:
        if not r.get("ok"):
            print(f"  corrida {r['i']} no correcta: {'; '.join(r.get('notas') or ['trabajo o test falló'])}")
    print(f"\nJSON: {out}")
    print(f"logs: {LOGS}")
    if doc.get("keep"):
        print("--keep: worktrees y estados conservados; bórralos a mano cuando termines.")


# ---------- main ----------

def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=str(DEFAULT_REPO),
                    help=f"raíz del repo real donde medir (por defecto {DEFAULT_REPO})")
    ap.add_argument("--terreno", default="rust-demo",
                    help="nombre del catálogo, ruta al JSON o 'auto'")
    ap.add_argument("--design", default=str(DEFAULT_DESIGN),
                    help="diseño que pasa la puerta de /hands (Norte + Plan)")
    ap.add_argument("--agente", default="general", help="agente de opencode para la tarea")
    ap.add_argument("--modelo", default=os.environ.get("BASELINE_MODEL")
                    or "nvidia/stepfun-ai/step-5-preview",
                    help="modelo provider/model#variant (por defecto el free de este entorno; "
                         "cámbialo con --modelo o BASELINE_MODEL)")
    ap.add_argument("--opencode", default=os.environ.get("OPENCODE_BIN")
                    or shutil.which("opencode") or str(Path.home() / ".opencode" / "bin" / "opencode"))
    ap.add_argument("--runs", type=int, default=5,
                    help="corridas nuevas a ejecutar (por defecto 5; con --continuar se suman)")
    ap.add_argument("--continuar", default=None,
                    help="JSON previo del mismo objetivo: añade corridas y reutiliza las ya medidas")
    ap.add_argument("--timeout", type=int, default=300,
                    help="timeout de start/task/verify/report en segundos (300)")
    ap.add_argument("--agent-timeout", type=int, default=1800,
                    help="timeout del trabajo del agente en segundos (1800)")
    ap.add_argument("--test-timeout", type=int, default=1800,
                    help="timeout de la fase test en segundos (1800)")
    ap.add_argument("--out", default=None, help="ruta del JSON de resultados")
    ap.add_argument("--json", action="store_true", help="imprimir el informe JSON a stdout")
    ap.add_argument("--dry-run", action="store_true",
                    help="validar precondiciones e imprimir el plan sin gastar tokens")
    ap.add_argument("--keep", action="store_true",
                    help="no borrar worktree, rama ni estado al terminar")
    ap.add_argument("--no-test", action="store_true",
                    help="omitir la fase cargo test (mide menos; el gate queda sin suite)")
    ap.add_argument("--fail-fast", action="store_true",
                    help="parar en la primera corrida cuyo start o agente falle")
    args = ap.parse_args()

    repo = Path(args.repo).expanduser().resolve()
    design = Path(args.design).expanduser().resolve()

    ok, errores, avisos = preflight(args)
    for a in avisos:
        print(f"aviso: {a}")
    if not ok:
        for e in errores:
            print(f"error: {e}", file=sys.stderr)
        return 2

    if args.dry_run:
        print_plan(args, repo, design)
        return 0

    if args.out:
        out = Path(args.out).expanduser()
        out = out if out.is_absolute() else Path.cwd() / out
    else:
        out = BASE_DIR / f"baseline-0a-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["GOLDFISH_PROYECTO"] = str(ROOT)
    env["GOLDFISH_FLUJO"] = str(ROOT)
    env["CARGO_TARGET_DIR"] = str(repo / "target")

    doc = {
        "esquema": 1,
        "etapa": "0a",
        "objetivo": {
            "repo": str(repo),
            "commit": None,
            "terreno": args.terreno,
            "design": str(design),
            "design_sha256": hashlib.sha256(design.read_bytes()).hexdigest(),
            "agente": args.agente,
            "modelo": args.modelo,
            "prompt": PROMPT,
            "runs_pedidas": args.runs,
            "fase_test": not args.no_test,
        },
        "entorno": None,
        "runs": [],
        "agregado": None,
        "limites": limites(),
        "keep": args.keep,
    }
    doc["entorno"] = entorno(repo, args.opencode)
    doc["objetivo"]["commit"] = doc["entorno"]["commit"]

    if args.continuar:
        previo = read_json(Path(args.continuar).expanduser())
        if not previo or not previo.get("runs"):
            print("error: --continuar no apunta a un informe con corridas", file=sys.stderr)
            return 2
        claves = ("repo", "commit", "terreno", "design_sha256", "agente", "modelo", "fase_test")
        distintos = [k for k in claves if (previo.get("objetivo") or {}).get(k) != doc["objetivo"].get(k)]
        if distintos:
            print(f"error: el informe previo no es comparable; cambian {distintos}", file=sys.stderr)
            return 2
        doc = previo
        doc["limites"] = limites()
        doc["keep"] = args.keep
        for r in doc["runs"]:
            fuente = (r.get("tokens") or {}).get("fuente")
            if fuente and Path(fuente).exists():
                r["tokens"] = extract_tokens(Path(fuente))
        print(f"continuando: {len(doc['runs'])} corrida(s) previas reutilizadas")

    inicio = len(doc["runs"]) + 1
    for i in range(inicio, inicio + args.runs):
        print(f"corrida {i}/{inicio + args.runs - 1} ...", flush=True)
        rec = one_run(args, i, repo, design, env)
        doc["runs"].append(rec)
        print(f"  {rec['tema']} · total {rec.get('total_s', 0):.1f}s · "
              f"trabajo {'ok' if rec.get('ok') else 'no ok'} · "
              f"gate FALSE {((rec.get('gate') or {}).get('false', 'sin verify'))}", flush=True)
        doc["agregado"] = agregar(doc["runs"])
        out.write_text(json.dumps(doc, indent=2, ensure_ascii=False))
        fallo_duro = (rec["fases"].get("start", {}).get("rc") not in (0, None)
                      or (rec["fases"].get("agente", {}).get("rc") not in (0, None)))
        if args.fail_fast and fallo_duro:
            print("--fail-fast: se detiene la medición.", file=sys.stderr)
            break

    doc["agregado"] = agregar(doc["runs"])
    doc["objetivo"]["runs_totales"] = len(doc["runs"])
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False))

    if args.json:
        print(json.dumps(doc, indent=2, ensure_ascii=False))
    else:
        imprimir_resumen(doc, out)

    arrancadas = sum(1 for r in doc["runs"] if r["fases"].get("start", {}).get("rc") == 0)
    return 0 if arrancadas else 1


if __name__ == "__main__":
    sys.exit(main())
