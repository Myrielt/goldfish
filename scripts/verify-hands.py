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
        [--json ruta.json]

`--touched`/`--test-log` relativos se resuelven contra la raíz del terreno;
`--artifact` es documento del flujo y se resuelve contra el repo del flujo.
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


def sh(cmd: list[str], env: dict | None = None, cwd: Path | None = None) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=cwd, env=env)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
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
    `auto`, o nada (entonces auto sobre el repo del flujo, la conducta de siempre).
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


def check_freshness(t: dict, raiz: Path, touched: list[str]) -> dict:
    """El artefacto de runtime declarado, más nuevo que las fuentes tocadas."""
    rt = t.get("runtime") or {}
    art = rt.get("artefacto")
    if not art:
        return na("runtime_freshness", "artefacto de runtime más nuevo que las fuentes",
                  "terreno sin artefacto de runtime declarado")
    binario = raiz / art
    if not binario.exists():
        return row("runtime_freshness", "artefacto de runtime más nuevo que las fuentes",
                   "UNVERIFIABLE", f"sin {art}", rt.get("ayuda", "compilar antes de concluir de runtime"))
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
               f"{art} más nuevo que {len(cands)} fuente(s)", art)


def check_impresion(t: dict, raiz: Path) -> dict:
    imp = t.get("impresion_prohibida")
    if not imp:
        return na("impresion_prohibida", "cero impresiones prohibidas en código de biblioteca",
                  "terreno no declara regla de impresión")
    rx = re.compile(imp["patron"])
    excl = tuple(imp.get("excluir") or [])
    hits: list[str] = []
    for p in sorted(glob_raiz(raiz, imp["ambito"])):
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
               "0 coincidencias", f"{imp['ambito']} excluyendo {list(excl)}")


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


def check_tests(t: dict, raiz: Path, log: str | None) -> dict:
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
    for patron in suite["patrones"]:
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
    a = ap.parse_args()

    t, raiz, proc = cargar_terreno(a.terreno)
    rows: list[dict] = [check_freshness(t, raiz, a.touched), check_impresion(t, raiz)]
    r1, r2 = check_git()
    rows += [r1, r2, check_db(t), check_migrations(t, raiz, a.migrations_applied),
             check_tests(t, raiz, a.test_log), check_artifact(a.artifact)]

    order = {v: i for i, v in enumerate(VERDICTS)}
    rows.sort(key=lambda r: (order.get(r["verdict"], 9), r["id"]))
    n_false = sum(1 for r in rows if r["verdict"] == "FALSE")

    print(f"# verify-hands — {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}")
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
            {"terreno": t.get("nombre"), "raiz": str(raiz), "rows": rows, "false": n_false},
            indent=2, ensure_ascii=False))
    return 1 if n_false else 0


if __name__ == "__main__":
    sys.exit(main())