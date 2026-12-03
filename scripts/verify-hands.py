#!/usr/bin/env python3
"""verify-hands.py — comprobaciones deterministas del terreno para /hands.

El gemelo de ejecución de `~/.config/opencode/goldfish/verify.py`: donde aquel
mide las afirmaciones de un documento, este mide los hechos que una sesión de
/hands declara sobre la ejecución. Cada fila es VERIFIED, STALE, FALSE,
UNVERIFIABLE o N/A — hechos medidos, no opiniones. Las FALSE no se reabren:
se arreglan o se escalan.

**Agnóstico de stack** (medido el 2026-11-14): las manos trabajan sobre ideas,
no sobre un lenguaje. Cada sonda se lee del descriptor de terreno
(`docs/reference/terrenos/<nombre>.json`, ver su README): la ruta del artefacto
de runtime, el glob de fuentes, el formato del resumen de la suite, el
directorio de migraciones, la base transaccional y la impresión prohibida. Lo
que el terreno no declara sale **N/A** con su razón —no FALSE por no saber, no
inventado—. Sin descriptor ni marcadores reconocibles, el gate arranca vacío y
lo dice: es trabajo por declarar, no un pase.

Uso:
    python3 scripts/verify-hands.py \
        [--touched crates/domain/src/lib.rs ...] \
        [--terreno rust-demo|/ruta/al/terreno.json|auto] \
        [--test-log /tmp/opencode/test-domain.log] \
        [--migrations-applied 24] \
        [--artifact docs/auditorias/hands-<tema>-<fecha>.md] \
        [--json ruta.json] \
        [--partial --tarea <id> --plan <plan>] \
        [--aggregate --plan <plan>]

`--touched`/`--test-log` relativos se resuelven contra la raíz del terreno;
`--artifact` es documento del proyecto y se resuelve contra el proyecto.
Exit 1 si alguna fila es FALSE (para gates), 0 en otro caso.

Límites conocidos (no son defectos ocultos, son el alcance):
- la impresión prohibida puede dar falsos positivos en bloques de test inline:
  la lista se emite con file:line y el operador juzga.
- la frescura del artefacto de runtime es por mtime; no mide si el
  comportamiento cambió.
- las migraciones aplicadas son un hecho que declara quien corrió el comando
  del terreno (`--migrations-applied N`); este script no consulta la base.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# FLUJO = el kit (catálogo y contratos); PROYECTO = el repo medido (logs, artefactos).
FLUJO = Path(os.environ.get("GOLDFISH_FLUJO") or Path(__file__).resolve().parent.parent)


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


PROYECTO = _proyecto()
TERRENOS = FLUJO / "reference" / "terrenos"

# Auto-detección por marcadores del repo destino: probes por defecto para no
# obligar a declarar antes de la primera pasada. Declarar sigue siendo mejor:
# la detección adivina, la declaración es contrato.
AUTO = {
    "Cargo.toml": {
        "fuentes": {"extensiones": [".rs", ".toml"], "glob": "crates/**/*.rs"},
        "suite": {"comando": "cargo test", "patrones": [
            r"test result: (?P<estado>\w+)\. (?P<passed>\d+) passed; (?P<failed>\d+) failed"]},
        "impresion_prohibida": {
            "ambito": "crates/**/*.rs", "patron": r"\b(?:println!|eprintln!)",
            "excluir": ["/tests/", "/benches/", "_test.rs"]},
    },
    "package.json": {
        "fuentes": {"extensiones": [".ts", ".tsx", ".json"], "glob": "**/*.ts"},
        "suite": {"comando": "bun test", "patrones": [
            r"(?P<passed>\d+)\s+pass\b", r"(?P<failed>\d+)\s+fail\b"]},
        "impresion_prohibida": {
            "ambito": "**/*.ts", "patron": r"\bconsole\.log\(",
            "excluir": ["/test/", ".test.ts"]},
    },
    "pyproject.toml": {
        "fuentes": {"extensiones": [".py"], "glob": "**/*.py"},
        "suite": {"comando": "pytest", "patrones": [
            r"(?P<passed>\d+) passed", r"(?P<failed>\d+) failed"]},
        "impresion_prohibida": {
            "ambito": "**/*.py", "patron": r"\bprint\(", "excluir": ["/tests/", "test_.py"]},
    },
    "setup.py": {
        "fuentes": {"extensiones": [".py"], "glob": "**/*.py"},
        "suite": {"comando": "pytest", "patrones": [
            r"(?P<passed>\d+) passed", r"(?P<failed>\d+) failed"]},
        "impresion_prohibida": {
            "ambito": "**/*.py", "patron": r"\bprint\(", "excluir": ["/tests/", "test_.py"]},
    },
}

VERDICTS = ("FALSE", "STALE", "UNVERIFIABLE", "N/A", "VERIFIED")

# Directorios que nunca se pisan al buscar fuentes: son dependencias o salida
# de build, no código escrito a mano. Medido el 2026-11-14: `**/*.ts` sobre un
# repo Bun con node_modules se colgaba minutos.
PRUNADOS = {"node_modules", ".git", "__pycache__", ".next", ".cache", ".venv",
            "target", "dist", "build", ".turbo"}


def glob_raiz(raiz: Path, patron: str) -> list[Path]:
    """Glob con poda: `**` cruza cualquier número de directorios y los podados
    nunca se abren. `dir/*.ext` y `**/*.ext` son las formas usadas."""
    out: list[Path] = []

    def walk(d: Path, rest: list[str]) -> None:
        if not rest:
            if d.is_file():
                out.append(d)
            return
        seg = rest[0]
        if seg == "**":
            walk(d, rest[1:])  # ** también puede ser cero directorios
            for h in sorted(d.iterdir()):
                if h.is_dir() and h.name not in PRUNADOS:
                    walk(h, rest)
            return
        for h in sorted(d.glob(seg)):
            if h.is_dir():
                if h.name not in PRUNADOS:
                    walk(h, rest[1:])
            elif len(rest) == 1:
                out.append(h)

    walk(raiz, patron.split("/"))
    return out


def _res(pedidos: list[str], raiz: Path) -> list[Path]:
    """Relativos: primero contra el cwd (donde se corrió el gate), luego contra
    la raíz del terreno declarado. Absolutos, tal cual."""
    out = []
    for t in pedidos:
        p = Path(t)
        if p.is_absolute():
            out.append(p)
            continue
        cands = [Path.cwd() / p, raiz / p]
        out.append(next((c for c in cands if c.exists()), cands[-1]))
    return out


def sh(cmd: list[str], env: dict | None = None, cwd: Path | None = None, timeout: int = 60) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd, env=env)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout}s"
    except Exception as e:  # noqa: BLE001 — un fallo de ejecución es un hecho, no un crash
        return 127, f"error: {e}"


def row(ident: str, check: str, verdict: str, result: str, evidence: str) -> dict:
    return {"id": ident, "check": check, "verdict": verdict, "result": result, "evidence": evidence}


def na(ident: str, check: str, razon: str) -> dict:
    """No aplica: el terreno no declara esa sonda. Ni FALSE ni UNVERIFIABLE."""
    return row(ident, check, "N/A", razon, "terreno sin declarar")


def cargar_terreno(pedido: str | None) -> tuple[dict, Path, str]:
    """Devuelve (descriptor, raíz del terreno, procedencia). Acepta:
    ruta a un JSON, nombre del catálogo (`docs/reference/terrenos/<nombre>.json`),
    `auto`, o nada (entonces auto sobre el proyecto).
    """
    raiz_flujo = Path.cwd()
    if pedido and pedido != "auto":
        p = Path(pedido)
        cand = [p] if p.is_absolute() else [Path.cwd() / p, PROYECTO / p, TERRENOS / f"{pedido}.json"]
        for c in cand:
            if c.is_file():
                d = json.loads(c.read_text(errors="replace"))
                raiz = Path(d.get("raiz") or c.resolve().parent)
                return d, raiz, str(c)
        sys.exit(f"error: terreno no encontrado: {pedido} "
                 f"(buscado en {[str(c) for c in cand]}; catálogo en el kit: reference/terrenos/)")
    # auto: marcadores del repo donde se corre el gate
    for marcador, probes in AUTO.items():
        if (raiz_flujo / marcador).is_file():
            d = {"nombre": f"auto-{marcador}", "raiz": str(raiz_flujo), **probes}
            return d, raiz_flujo, f"auto-detectado por {marcador}"
    return {"nombre": "auto-vacio", "raiz": str(raiz_flujo)}, raiz_flujo, "sin marcadores reconocibles"


def cargar_plan(ruta: str, raiz: Path) -> dict:
    """Carga y valida un plan YAML. Sale con error si no pasa."""
    try:
        import yaml
    except ImportError:
        sys.exit("error: PyYAML no instalado. `pip install pyyaml` o usa el entorno del kit.")
    p = Path(ruta)
    if not p.is_absolute():
        p = PROYECTO / p
    if not p.is_file():
        sys.exit(f"error: plan no encontrado: {ruta}")
    plan = yaml.safe_load(p.read_text())
    if plan.get("version") != 1:
        sys.exit("error: version del plan debe ser 1")
    tareas = plan.get("tasks") or []
    if not isinstance(tareas, list) or not tareas:
        sys.exit("error: tasks debe ser una lista no vacía")
    ids = {t.get("id") for t in tareas}
    for t in tareas:
        tid = t.get("id")
        if not tid:
            sys.exit("error: tarea sin id")
        for dep in t.get("dependencias") or []:
            if dep not in ids:
                sys.exit(f"error: tarea {tid}: dependencia desconocida: {dep}")
    # Detectar ciclos (Kahn)
    grafo = {t["id"]: set(t.get("dependencias") or []) for t in tareas}
    sin_entrada = [n for n, deps in grafo.items() if not deps]
    visitados = set()
    while sin_entrada:
        n = sin_entrada.pop()
        visitados.add(n)
        for m, deps in grafo.items():
            if n in deps:
                deps.remove(n)
                if not deps and m not in visitados:
                    sin_entrada.append(m)
    if len(visitados) != len(grafo):
        sys.exit("error: ciclo en dependencias")
    return plan


def check_freshness(t: dict, raiz: Path, touched: list[str]) -> dict:
    """El artefacto de runtime declarado, más nuevo que las fuentes tocadas.
    Usa CARGO_TARGET_DIR del entorno si está disponible (Etapa 5 aislamiento)."""
    rt = t.get("runtime") or {}
    art = rt.get("artefacto")
    if not art:
        return na("runtime_freshness", "artefacto de runtime más nuevo que las fuentes",
                  "terreno sin artefacto de runtime declarado")
    # Resolver artefacto contra CARGO_TARGET_DIR si existe (Etapa 5 aislamiento)
    cargo_target = os.environ.get("CARGO_TARGET_DIR")
    if cargo_target:
        binario = Path(cargo_target) / Path(art).name
    else:
        binario = raiz / art
    if not binario.exists():
        return row("runtime_freshness", "artefacto de runtime más nuevo que las fuentes",
                   "UNVERIFIABLE", f"sin {art} (buscado en {binario})", rt.get("ayuda", "compilar antes de concluir de runtime"))
    exts = set((t.get("fuentes") or {}).get("extensiones") or [])
    bin_m = binario.stat().st_mtime
    cands: list[Path] = []
    if touched:
        for p in _res(touched, raiz):
            if p.exists() and p.suffix in exts:
                cands.append(p)
        if not cands:
            return row("runtime_freshness", "artefacto de runtime más nuevo que las fuentes",
                       "UNVERIFIABLE", "los ficheros tocados no incluyen código",
                       f"la comparación solo aplica a {sorted(exts)}; docs no envejecen el artefacto")
    else:
        glob = (t.get("fuentes") or {}).get("glob")
        cands = sorted(glob_raiz(raiz, glob), key=lambda p: p.stat().st_mtime)[-5:] if glob else []
    if not cands:
        return na("runtime_freshness", "artefacto de runtime más nuevo que las fuentes",
                  "terreno sin fuentes que comparar")
    newer = [c for c in cands if c.stat().st_mtime > bin_m]
    try:
        ev = ", ".join(str(c.relative_to(raiz)) for c in newer[:5])
    except ValueError:
        ev = ", ".join(str(c) for c in newer[:5])
    if newer:
        return row("runtime_freshness", "artefacto de runtime más nuevo que las fuentes", "STALE",
                   f"{len(newer)} fuente(s) más nuevas que {art}", ev)
    return row("runtime_freshness", "artefacto de runtime más nuevo que las fuentes", "VERIFIED",
               f"{art} más nuevo que {len(cands)} fuente(s) (artefacto en {binario})", str(binario))


def check_impresion(t: dict, raiz: Path, filtro: list[str] | None = None) -> dict:
    imp = t.get("impresion_prohibida")
    if not imp:
        return na("impresion_prohibida", "cero impresiones prohibidas en código de biblioteca",
                  "terreno no declara regla de impresión")
    rx = re.compile(imp["patron"])
    excl = tuple(imp.get("excluir") or [])
    hits: list[str] = []
    ambito_glob = imp["ambito"]
    if filtro:
        # Filtrar el ámbito a los patrones del sub-agente
        # Solo buscamos dentro de las rutas de `toca` del sub-agente
        todos = sorted(glob_raiz(raiz, ambito_glob))
        filtrados = [p for p in todos if any(str(p.relative_to(raiz)).startswith(f.rstrip("*")) for f in filtro)]
    else:
        filtrados = sorted(glob_raiz(raiz, ambito_glob))
    for p in filtrados:
        rel = p.relative_to(raiz).as_posix()
        if any(x in f"/{rel}" or rel.endswith(x) for x in excl):
            continue
        for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
            if rx.search(line):
                hits.append(f"{rel}:{i}")
    if hits:
        return row("impresion_prohibida", "cero impresiones prohibidas en código de biblioteca", "FALSE",
                   f"{len(hits)} coincidencia(s) de {imp['patron']}",
                   "; ".join(hits[:10]) + ("; …" if len(hits) > 10 else ""))
    return row("impresion_prohibida", "cero impresiones prohibidas en código de biblioteca", "VERIFIED",
               "0 coincidencias", f"{ambito_glob} excluyendo {list(excl)}")


def check_git(cwd: Path | None = None) -> tuple[dict, dict]:
    """Estado git del árbol que se está ejecutando (el cwd: el worktree del run),
    no de la raíz del terreno: medido el 2026-11-14, medir la raíz reportaba la
    rama del operador (main) mientras el run trabajaba en su propia rama."""
    cwd = Path.cwd() if cwd is None else cwd
    rc, branch = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd)
    rc2, n = sh(["git", "rev-list", "--count", "main..HEAD"], cwd=cwd)
    try:
        commits = int(n.strip())
    except ValueError:
        commits = None
    row_branch = row("git_branch", "rama de trabajo con commits sobre main",
                     "VERIFIED" if branch.strip() and branch.strip() != "main" else "UNVERIFIABLE",
                     f"rama={branch.strip()}", f"commits sobre main: {commits if commits is not None else '?'}")
    rc3, dirty = sh(["git", "status", "--porcelain"], cwd=cwd)
    row_dirty = row("git_dirty", "working tree declarado",
                    "VERIFIED" if rc3 == 0 else "UNVERIFIABLE",
                    ("sucio: " + " | ".join(dirty.strip().splitlines()[:5])) if dirty.strip() else "limpio",
                    "git status --porcelain")
    return row_branch, row_dirty


def check_db(t: dict) -> dict:
    db = t.get("db")
    if not db:
        return na("db_colgada", "sin transacciones colgadas en la base del terreno",
                  "terreno sin base transaccional declarada")
    if db.get("tipo") != "postgres":
        return na("db_colgada", "sin transacciones colgadas en la base del terreno",
                  f"tipo de base no sondado: {db.get('tipo')}")
    url_env = db.get("url_env", "DATABASE_URL")
    if not os.environ.get(url_env):
        return row("db_colgada", "sin transacciones colgadas en la base del terreno", "UNVERIFIABLE",
                   f"sin {url_env} en el entorno", "levanta la base del terreno antes de la suite de integración")
    rc, out = sh(["psql", os.environ[url_env], "-t", "-A", "-c",
                  "select count(*) from pg_stat_activity where state='idle in transaction'"])
    try:
        n = int(out.strip().splitlines()[0])
    except (ValueError, IndexError):
        return row("db_colgada", "sin transacciones colgadas en la base del terreno", "UNVERIFIABLE",
                   f"psql no respondió: {out.strip()[:80]}", out.strip()[:120])
    if n:
        return row("db_colgada", "sin transacciones colgadas en la base del terreno", "FALSE",
                   f"{n} backend(s) idle in transaction",
                   "select pg_terminate_backend(pid) from pg_stat_activity where state='idle in transaction'")
    return row("db_colgada", "sin transacciones colgadas en la base del terreno", "VERIFIED",
               "0 backends colgados", "pg_stat_activity")


def check_migrations(t: dict, raiz: Path, applied: int | None) -> dict:
    mig = t.get("migraciones")
    if not mig:
        return na("migraciones_aplicadas", "migraciones del terreno aplicadas",
                  "terreno sin migraciones declaradas")
    files = sorted((raiz / mig["directorio"]).glob("*.sql"))
    if applied is None:
        return row("migraciones_aplicadas", "migraciones del terreno aplicadas", "UNVERIFIABLE",
                   f"{len(files)} ficheros en {mig['directorio']}, applied no declarado",
                   f"pasa --migrations-applied N con la salida de `{mig.get('comando', 'el comando del terreno')}`")
    if len(files) == applied:
        return row("migraciones_aplicadas", "migraciones del terreno aplicadas", "VERIFIED",
                   f"{applied} aplicadas = {len(files)} ficheros", mig["directorio"])
    return row("migraciones_aplicadas", "migraciones del terreno aplicadas", "FALSE",
               f"{applied} aplicadas vs {len(files)} ficheros en disco", mig.get("comando", "?"))


def check_tests(t: dict, raiz: Path, log: str | None, filtro: list[str] | None = None) -> dict:
    suite = t.get("suite")
    if not suite:
        return na("suite_corrida", "suite del terreno corrida con cifra real",
                  "terreno sin suite declarada")
    if not log:
        return row("suite_corrida", "suite del terreno corrida con cifra real", "UNVERIFIABLE",
                   "sin --test-log", f"{suite.get('comando', 'la suite del terreno')} con nohup y pasa el log")
    lp = Path(log)
    if lp.is_absolute():
        p = lp
    else:
        cands = [Path.cwd() / lp, raiz / lp]
        p = next((c for c in cands if c.exists()), cands[-1])
    if not p.exists():
        return row("suite_corrida", "suite del terreno corrida con cifra real", "UNVERIFIABLE",
                   f"log ausente: {log}", f"nohup {suite.get('comando', 'suite')} > LOG 2>&1")
    text = p.read_text(errors="replace")
    passed = failed = 0
    matches = 0
    # Si hay test_mapping y filtro, usamos el patrón de test_mapping
    patrones = suite["patrones"]
    if filtro and t.get("test_mapping"):
        patrones = [t["test_mapping"]["filtro"]]
    for patron in patrones:
        for m in re.finditer(patron, text):
            matches += 1
            g = m.groupdict()
            passed += int(g.get("passed") or 0)
            failed += int(g.get("failed") or 0)
    if not matches:
        return row("suite_corrida", "suite del terreno corrida con cifra real", "UNVERIFIABLE",
                   "log sin líneas de resumen de la suite", f"revisa {log}")
    if failed:
        return row("suite_corrida", "suite del terreno corrida con cifra real", "FALSE",
                   f"{passed} passed / {failed} failed en {matches} resúmenes", str(p))
    return row("suite_corrida", "suite del terreno corrida con cifra real", "VERIFIED",
               f"{passed} passed, {failed} failed en {matches} resúmenes", str(p))


def check_type_check(t: dict, raiz: Path, filtro: list[str] | None = None) -> dict:
    tc = t.get("type_check")
    if not tc:
        return na("type_check", "type-check del terreno sin errores", "terreno no declara type_check")
    comando = tc.get("comando")
    directorio = tc.get("directorio", ".")
    if not comando:
        return na("type_check", "type-check del terreno sin errores", "terreno sin comando type_check")
    # Si hay filtro, intentar filtrar el comando (solo si el tool lo soporta)
    # En v1 corremos el type-check completo; el filtro se declara como omitido
    cwd = raiz / directorio
    rc, out = sh(["sh", "-c", comando], cwd=cwd, timeout=180)
    if rc != 0:
        return row("type_check", "type-check del terreno sin errores", "FALSE",
                   f"type-check falló (rc={rc})", out.strip()[:200])
    return row("type_check", "type-check del terreno sin errores", "VERIFIED",
               "type-check OK", comando)


def check_no_toca(t: dict, raiz: Path, base_commit: str, no_toca: list[str]) -> dict:
    """Valida que no se han tocado archivos en no_toca[] comparando con base_commit."""
    if not no_toca:
        return row("no_toca", "sin archivos prohibidos tocados", "VERIFIED",
                   "no_toca vacío", "—")
    if not base_commit:
        return row("no_toca", "sin archivos prohibidos tocados", "UNVERIFIABLE",
                   "base_commit no disponible", "git rev-parse base")
    rc, out = sh(["git", "diff", "--name-only", base_commit], cwd=raiz)
    if rc != 0:
        return row("no_toca", "sin archivos prohibidos tocados", "UNVERIFIABLE",
                   f"git diff falló: {out.strip()[:100]}", out.strip()[:120])
    modificados = [p.strip() for p in out.splitlines() if p.strip()]
    violaciones = []
    for f in modificados:
        for nt in no_toca:
            if f.startswith(nt.rstrip("*")) or (nt.endswith("*") and f.startswith(nt[:-1])):
                violaciones.append(f)
    if violaciones:
        return row("no_toca", "sin archivos prohibidos tocados", "FALSE",
                   f"{len(violaciones)} archivo(s) en no_toca tocados",
                   "; ".join(violaciones[:10]) + ("; …" if len(violaciones) > 10 else ""))
    return row("no_toca", "sin archivos prohibidos tocados", "VERIFIED",
               f"0 violaciones en {len(no_toca)} patrón(es)", ", ".join(no_toca))


def check_artifact(path: str | None) -> dict:
    if not path:
        return row("artefacto_ejecucion", "artefacto de ejecución escrito", "UNVERIFIABLE",
                   "sin --artifact", "docs/auditorias/hands-<tema>-<fecha>.md")
    p = Path(path) if Path(path).is_absolute() else PROYECTO / path
    if not p.exists():
        return row("artefacto_ejecucion", "artefacto de ejecución escrito", "FALSE",
                   f"ausente: {path}", "un turno de /hands sin artefacto no existe")
    text = p.read_text(errors="replace")
    need = ["## Hechos medidos", "## Hallazgos de ejecución"]
    missing = [s for s in need if s not in text]
    if missing:
        return row("artefacto_ejecucion", "artefacto de ejecución escrito", "FALSE",
                   f"faltan secciones: {missing}", path)
    return row("artefacto_ejecucion", "artefacto de ejecución escrito", "VERIFIED",
               "artefacto con secciones obligatorias", path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--touched", nargs="*", default=[], help="ficheros tocados en el turno (relativos al terreno)")
    ap.add_argument("--terreno", help="descriptor de terreno: nombre del catálogo, ruta al JSON, o 'auto'")
    ap.add_argument("--test-log", help="log de la suite del terreno corrido con nohup")
    ap.add_argument("--migrations-applied", type=int, help="número declarado por el comando de migraciones del terreno")
    ap.add_argument("--artifact", help="docs/auditorias/hands-<tema>-<fecha>.md del turno (documento del flujo)")
    ap.add_argument("--json", help="escribe el informe a este fichero además de stdout")

    # Etapa 2: flags para gate parcial y agregado
    ap.add_argument("--partial", action="store_true", help="gate filtrado por partición de tarea")
    ap.add_argument("--tarea", help="ID de la tarea para --partial")
    ap.add_argument("--plan", help="ruta al plan YAML (para --partial/--aggregate)")
    ap.add_argument("--aggregate", action="store_true", help="gate agregado post-merge")
    ap.add_argument("--base-commit", help="commit base para comparar no_toca (--aggregate)")

    a = ap.parse_args()

    if a.partial and not (a.tarea and a.plan):
        sys.exit("error: --partial requiere --tarea y --plan")
    if a.aggregate and not a.plan:
        sys.exit("error: --aggregate requiere --plan")

    t, raiz, proc = cargar_terreno(a.terreno)

    plan = None
    filtro_toca = None
    no_toca_tarea = None
    lee_tarea = None
    if a.partial:
        plan = cargar_plan(a.plan, raiz)
        tarea_info = next((t for t in plan["tasks"] if t["id"] == a.tarea), None)
        if not tarea_info:
            sys.exit(f"error: tarea '{a.tarea}' no encontrada en plan")
        filtro_toca = tarea_info.get("toca", [])
        no_toca_tarea = tarea_info.get("no_toca", [])
        lee_tarea = tarea_info.get("lee", [])
    elif a.aggregate:
        plan = cargar_plan(a.plan, raiz)
        # En aggregate no se filtra por una sola tarea; se valida todo el plan
        filtro_toca = None
        no_toca_tarea = None
        lee_tarea = None

    rows: list[dict] = []

    if a.partial:
        # Gate parcial: solo checks filtrados por la partición del sub-agente
        rows.append(check_freshness(t, raiz, a.touched))
        rows.append(check_impresion(t, raiz, filtro_toca))
        rows.append(check_tests(t, raiz, a.test_log, filtro_toca))
        rows.append(check_migrations(t, raiz, a.migrations_applied))
        r1, r2 = check_git()
        rows += [r1, r2]
        rows.append(check_db(t))
        # type_check y no_toca NO se ejecutan en partial (omitidos)
        rows.append(row("type_check", "type-check del terreno sin errores", "N/A",
                        "omitido en --partial (se valida en --aggregate)",
                        "ver --aggregate --plan ..."))
        rows.append(row("no_toca", "sin archivos prohibidos tocados", "N/A",
                        "omitido en --partial (se valida en --aggregate)",
                        "ver --aggregate --plan ..."))
        rows.append(check_artifact(a.artifact))
    elif a.aggregate:
        # Gate agregado: todos los checks + no_toca + type_check
        rows.append(check_freshness(t, raiz, a.touched))
        rows.append(check_impresion(t, raiz))
        rows.append(check_tests(t, raiz, a.test_log))
        rows.append(check_migrations(t, raiz, a.migrations_applied))
        r1, r2 = check_git()
        rows += [r1, r2]
        rows.append(check_db(t))
        rows.append(check_type_check(t, raiz))
        # Validar no_toca de TODAS las tareas del plan
        base_commit = a.base_commit
        if not base_commit:
            # Intentar obtener base_commit del estado del run (si existe)
            for run_file in PROYECTO.glob(".goldfish/runs/*.json"):
                try:
                    st = json.loads(run_file.read_text())
                    if "base_commit" in st:
                        base_commit = st["base_commit"]
                        break
                except Exception:
                    pass
        for t_info in plan["tasks"]:
            no_toca = t_info.get("no_toca", [])
            if no_toca:
                rows.append(check_no_toca(t, raiz, base_commit or "", no_toca))
        rows.append(check_artifact(a.artifact))
    else:
        # Gate completo clásico (compatibilidad hacia atrás)
        rows.append(check_freshness(t, raiz, a.touched))
        rows.append(check_impresion(t, raiz))
        r1, r2 = check_git()
        rows += [r1, r2, check_db(t), check_migrations(t, raiz, a.migrations_applied),
                 check_tests(t, raiz, a.test_log), check_artifact(a.artifact)]

    order = {v: i for i, v in enumerate(VERDICTS)}
    rows.sort(key=lambda r: (order.get(r["verdict"], 9), r["id"]))
    n_false = sum(1 for r in rows if r["verdict"] == "FALSE")

    print(f"# verify-hands — {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}")
    modo = "partial" if a.partial else ("aggregate" if a.aggregate else "completo")
    if a.tarea:
        print(f"modo: {modo} · tarea: {a.tarea}")
    print(f"terreno: {t.get('nombre', '?')} ({proc}) · raíz: {raiz}\n")
    print("| Veredicto | Comprobación | Resultado | Evidencia |")
    print("| --- | --- | --- | --- |")
    for r in rows:
        print(f"| {r['verdict']} | {r['id']} | {r['result']} | {r['evidence']} |")
    print(f"\n{len(rows)} comprobaciones · {n_false} FALSE · "
          f"{sum(1 for r in rows if r['verdict'] == 'UNVERIFIABLE')} UNVERIFIABLE · "
          f"{sum(1 for r in rows if r['verdict'] == 'N/A')} N/A")

    if a.json:
        Path(a.json).write_text(json.dumps(
            {"terreno": t.get("nombre"), "raiz": str(raiz), "rows": rows, "false": n_false, "modo": modo},
            indent=2, ensure_ascii=False))
    return 1 if n_false else 0


if __name__ == "__main__":
    sys.exit(main())