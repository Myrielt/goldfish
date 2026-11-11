#!/usr/bin/env python3
"""
goldfish — verificación determinista de las afirmaciones de un documento.

Principio: LO COMPROBABLE SE MIDE. Un revisor LLM puede opinar que "las
primeras migraciones no están aplicadas"; una consulta a la tabla de
migraciones lo DEMUESTRA. Las opiniones se discuten, los hechos no.

Por eso este script existe: emite HECHOS medidos contra el repositorio y la base
de datos reales, y marca cada afirmación del documento:

    VERIFIED      el doc coincide con la realidad
    FALSE         la realidad contradice al doc        <-- el hallazgo grave
    STALE         el doc quedó por detrás del repo
    UNVERIFIABLE  no se puede comprobar sin criterio -> lo juzga un LLM

Agnóstico de proyecto: detecta el lenguaje, el framework de migraciones, el
gestor de tests y el fichero de variables de entorno. No asume nada del repo.

Sin dependencias externas. Corre en segundos. No gasta tokens.

    python3 verify.py <documento>
    python3 verify.py <documento> --json /tmp/rep.json
    python3 verify.py --dir docs            # deriva en lote
    python3 verify.py docs/X.md --repo /ruta/al/repo
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# --------------------------------------------------------------------------- util


def sh(cmd: list[str], timeout: int = 15, extra_env: dict | None = None) -> tuple[int, str]:
    """Ejecuta un comando sin lanzar nunca."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, **(extra_env or {})})
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        return 127, f"<no ejecutable: {exc}>"


def _rg(pattern: str, paths: list[Path], mode: str = "l", limit: int = 2000) -> list[str]:
    """Wrapper de ripgrep.

    mode "l" -> ficheros con match      mode "c" -> "fichero:conteo"
    mode "n" -> "fichero:linea:texto"   mode "o" -> solo el texto matcheado
    """
    if not paths:
        return []
    args = ["rg", "--no-heading", f"-{mode}", "-e", pattern] + [str(p) for p in paths]
    code, out = sh(args, timeout=30)
    if code not in (0, 1):
        args = ["grep", "-r", "-E", pattern] + [str(p) for p in paths]
        _, out = sh(args, timeout=30)
    return [ln for ln in out.splitlines() if ln.strip()][:limit]


def count_matches(pattern: str, paths: list[Path]) -> int:
    """Cuenta coincidencias reales, no ficheros que las contienen."""
    total = 0
    for ln in _rg(pattern, paths, mode="c"):
        tail = ln.rsplit(":", 1)[-1]
        if tail.isdigit():
            total += int(tail)
    return total


def files_matching(pattern: str, paths: list[Path], limit: int = 400) -> list[Path]:
    """Ficheros cuyo CONTENIDO matchea el patrón."""
    return [Path(ln) for ln in _rg(pattern, paths, mode="l", limit=limit)]


def files_named(name: str, paths: list[Path], limit: int = 20) -> list[Path]:
    """Ficheros cuyo NOMBRE coincide. `rg -l` matchea contenido, no nombres:
    ese fue el cuarto bug, y hacía que "¿dónde está este fichero?" nunca
    encontrara nada salvo en documentos que lo citaran."""
    out: list[Path] = []
    try:
        p = subprocess.run(["rg", "--files"] + [str(x) for x in paths],
                           capture_output=True, text=True, timeout=40)
        lines = p.stdout.splitlines()
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return out
    for ln in lines:
        if Path(ln).name == name and ln not in out:
            out.append(Path(ln))
            if len(out) >= limit:
                break
    return out


def lines_matching(pattern: str, paths: list[Path], limit: int = 600) -> list[str]:
    return _rg(pattern, paths, mode="n", limit=limit)


# --------------------------------------------------------------------- detección

MIGRATION_TABLES = (
    "seaql_migrations",       # SeaORM
    "refinery_schema_history",  # refinery (rust/go)
    "schema_migrations",      # rails / ecto / genérico
    "_sqlx_migrations",       # sqlx
    "drizzle_migrations",     # drizzle (js)
    "flyway_schema_history",  # flyway
)

# Variables de entorno que el detector de BD respeta, en orden de prioridad.
PG_ENV = ("PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE")


def psql_args(repo: Path) -> list[str]:
    """Argumentos base de psql.

    Respeta PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE. Si no están, intenta
    leerlos de `docker-compose.yml` (el caso más común en desarrollo). Devuelve
    lo que haya: si no hay nada, psql usará sus propios defaults.
    """
    args: list[str] = []
    env = {k: os.environ[k] for k in PG_ENV if os.environ.get(k)}
    if not env.get("PGDATABASE") or not env.get("PGUSER"):
        compose = repo / "docker-compose.yml"
        if compose.is_file():
            txt = compose.read_text(errors="replace")
            for key, var in (("POSTGRES_DB", "PGDATABASE"), ("POSTGRES_USER", "PGUSER"),
                             ("POSTGRES_PASSWORD", "PGPASSWORD")):
                m = re.search(rf"{key}:\s*[\"']?([^\s\"']+)", txt)
                if m and not env.get(var):
                    env[var] = m.group(1)
    # psql usa -h -p -U -d; PGPASSWORD va como entorno, no como flag
    # Sin host explícito, psql usa el socket unix /run/postgresql. Cuando la base
    # es un contenedor (docker-compose) eso falla siempre. TCP por defecto.
    args += ["-h", env.get("PGHOST", "127.0.0.1")]
    if env.get("PGPORT"):
        args += ["-p", env["PGPORT"]]
    if env.get("PGUSER"):
        args += ["-U", env["PGUSER"]]
    if env.get("PGDATABASE"):
        args += ["-d", env["PGDATABASE"]]
    # psql lee PGPASSWORD del ENTORNO, no de un flag. Meterla solo en el
    # diccionario interno hacía que "PG caído" saliera con PG levantado.
    pg_env = {"PGPASSWORD": env["PGPASSWORD"]} if env.get("PGPASSWORD") else {}
    return args, pg_env

TEST_MARKERS = {
    "rust": r"#\[(tokio::)?test\]",
    "node": r"\b(it|test)\s*\(",
    "python": r"^\s*def\s+test_",
}

ENV_EXAMPLES = (".env.example", ".env.sample", ".env.template", ".env.dist")


def detect_languages(repo: Path) -> list[str]:
    langs = []
    for marker, lang in (
        ("Cargo.toml", "rust"), ("go.mod", "go"), ("package.json", "node"),
        ("pyproject.toml", "python"), ("requirements.txt", "python"),
        ("composer.json", "php"), ("Gemfile", "ruby"), ("pom.xml", "java"),
    ):
        if (repo / marker).exists() and lang not in langs:
            langs.append(lang)
    return langs


def detect_migration_table(repo: Path) -> str | None:
    """Devuelve el nombre de la primera tabla de migraciones que exista."""
    names = ", ".join(f"'{t}'" for t in MIGRATION_TABLES)
    args, pg_env = psql_args(repo)
    code, out = sh(["psql"] + args + [
        "-tAc", f"select table_name from information_schema.tables "
                f"where table_schema='public' and table_name in ({names})"],
        extra_env=pg_env)
    if code != 0:
        return None
    for row in out.splitlines():
        t = row.strip()
        if t in MIGRATION_TABLES:
            return t
    return None


def detect_migration_files(repo: Path) -> list[Path]:
    """Ficheros de migración en disco, cualquier framework."""
    hits: list[Path] = []
    for d in ("migrations", "db/migrate", "src/migrations", "prisma/migrations", "alembic/versions"):
        base = repo / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or "node_modules" in p.parts:
                continue
            if re.match(r"^\d+", p.name) or p.suffix in (".sql", ".rs", ".py", ".ts", ".js"):
                hits.append(p)
    return hits


def migration_number(path: Path) -> int | None:
    """Extrae el número de migración del nombre del fichero."""
    m = re.match(r"^(\d+)", path.name)
    return int(m.group(1)) if m else None


# ------------------------------------------------------------------- comprobaciones


def check_migrations(repo: Path, doc_text: str) -> list[dict]:
    """Migraciones en disco vs. registradas en la base real."""
    out: list[dict] = []
    files = detect_migration_files(repo)
    on_disk = sorted({n for n in (migration_number(f) for f in files) if n is not None})

    # ¿El doc afirma algo sobre migraciones sin aplicar?
    m = re.search(
        r"migraciones?\s+(\d+)\s*(?:[–\-a]|to)?\s*(\d+)?[^.]{0,40}?\*?\*?no se (?:aplic|aplica)",
        doc_text, re.I,
    )
    claim = {
        "id": "migraciones.estado",
        "claim": "Migraciones aplicadas en la base real",
        "doc_says": [],
        "reality": {"en_disco": on_disk},
        "verdict": "UNVERIFIABLE",
        "note": "",
    }
    if m:
        claim["doc_says"].append(m.group(0))
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) else lo

    # El rango que el doc nombra no necesita la base: comparar contra disco se
    # puede siempre. Antes vivía detrás del return de "sin PG" y nunca corría.
    st = re.search(r"migraciones?\s+(\d+)\s*[–\-y]\s*(\d+)", doc_text, re.I)
    rango: dict | None = None
    if st and on_disk:
        top = int(st.group(2))
        if top < on_disk[-1]:
            rango = {
                "id": "migraciones.rango",
                "claim": f"Rango de migraciones que el doc nombra: «{st.group(0)}»",
                "doc_says": [st.group(0)],
                "reality": {"maxima_en_disco": on_disk[-1]},
                "verdict": "STALE",
                "note": f"la numeración real llega a {on_disk[-1]}",
            }

    table = detect_migration_table(repo)
    if table is None:
        claim["note"] = "sin tabla de migraciones accesible (¿PG caído?): no se puede dirimir"
        return out + ([rango] if rango else []) + [claim]

    args, pg_env = psql_args(repo)
    code, psql = sh([
        "psql"] + args + [
        "-tAc",
        f"select * from {table}",
    ], extra_env=pg_env)
    applied: list[int] = []
    if code == 0:
        for row in psql.splitlines():
            # m20260114_000014_budgets  |  014_xxx  |  ...
            mm = re.search(r"_(\d+)_", row) or re.match(r"\s*(\d+)", row)
            if mm:
                applied.append(int(mm.group(1)))
    applied = sorted(set(applied))
    claim["reality"]["tabla"] = table
    claim["reality"]["aplicadas"] = applied
    claim["reality"]["faltan"] = sorted(set(on_disk) - set(applied))

    if m:
        pend = [i for i in range(lo, hi + 1) if i in on_disk and i not in applied]
        if pend:
            claim["verdict"] = "VERIFIED"
            claim["note"] = f"realmente sin aplicar: {pend}"
        else:
            claim["verdict"] = "FALSE"
            claim["note"] = (
                f"{table} tiene aplicadas {min(applied)}–{max(applied)} "
                f"({len(applied)} de {len(on_disk)} en disco). La afirmación es falsa."
            )
    else:
        claim["verdict"] = "STALE"
        claim["note"] = f"el doc no dice qué está aplicado; el repo tiene {len(on_disk)} migraciones"
    out.append(claim)

    if rango:
        out.append(rango)
    return out


def check_tests(repo: Path, doc_text: str) -> list[dict]:
    """Recuento de tests por lenguaje/área vs. lo que afirma el doc."""
    out: list[dict] = []
    langs = detect_languages(repo)
    real: dict[str, int] = {}
    if "rust" in langs:
        for area in sorted(p for p in repo.glob("crates/*") if p.is_dir()):
            real[area.name] = count_matches(TEST_MARKERS["rust"], [area])
    elif "node" in langs:
        for area in sorted(p for p in repo.glob("*/src") if p.is_dir()) or [repo]:
            real[str(area.parent.name)] = count_matches(TEST_MARKERS["node"], [area])

    m = re.search(r"(\d+)\s*(?:de\s*)?dominio\s*\+\s*(\d+)\s*(?:de\s*)?integraci[óo]n", doc_text, re.I)
    if m and "domain" in real:
        doc_dom, doc_int = int(m.group(1)), int(m.group(2))
        out.append({
            "id": "tests.dominio",
            "claim": f"Tests de dominio = {doc_dom}",
            "doc_says": [m.group(0)],
            "reality": real,
            "verdict": "VERIFIED" if doc_dom == real["domain"] else ("FALSE" if real["domain"] < doc_dom else "STALE"),
            "note": "coincide" if doc_dom == real["domain"] else f"hay {real['domain']} en el área de dominio",
        })
        out.append({
            "id": "tests.integracion",
            "claim": f"Tests de integración = {doc_int}",
            "doc_says": [m.group(0)],
            "reality": real,
            "verdict": "VERIFIED" if doc_int == real.get("infrastructure", 0) else (
                "FALSE" if real.get("infrastructure", 0) < doc_int else "STALE"),
            "note": "coincide" if doc_int == real.get("infrastructure", 0)
                    else f"hay {real.get('infrastructure', 0)} en el área de infraestructura",
        })
    else:
        out.append({
            "id": "tests.total",
            "claim": "Recuento de tests del repo",
            "doc_says": [],
            "reality": real,
            "verdict": "UNVERIFIABLE",
            "note": f"el doc no da cifra comprable; total real {sum(real.values())}",
        })
    return out


def check_not_implemented(repo: Path, doc_text: str) -> list[dict]:
    """Afirmaciones del tipo «X sigue sin implementar»."""
    out: list[dict] = []
    markers = r"unimplemented!\(\)|raise NotImplementedError|TODO: implement|not implemented"
    for m in re.finditer(r"([A-Z][A-Za-z0-9_]{3,})\s+sigue\s+`[^`]*unimplemented[^`]*`", doc_text):
        sym = m.group(1)
        hits = files_matching(re.escape(sym), [repo / "crates", repo / "src", repo / "lib"], limit=5)
        still = any(
            re.search(markers, (repo / h).read_text(errors="replace"))
            for h in hits if (repo / h).is_file()
        )
        out.append({
            "id": f"notimpl.{sym}",
            "claim": f"{sym} sigue sin implementar",
            "doc_says": [m.group(0)],
            "reality": {"ficheros": [str(h) for h in hits]},
            "verdict": "VERIFIED" if still else "FALSE",
            "note": "confirmado en código" if still else "ya está implementado: el doc quedó atrás",
        })
    return out


SRC_DIRS = ("crates", "src", "lib", "migrations", "frontend/src", "frontend/scripts",
            "scripts", "app", "pkg", "internal", "cmd", ".github", "server", "api")


def check_paths(repo: Path, doc_text: str) -> list[dict]:
    """Toda ruta con barra citada en `backticks` debe existir donde el doc dice.

    Exclusiones aprendidas a costa de dos ejecuciones que dieron 72 y 27 falsos
    positivos: un verificador chillón se ignora, así que aquí solo se marca lo
    que de verdad tiene forma de ruta.
    """
    out: list[dict] = []

    agent_dirs = [repo / ".opencode" / "agents", repo / "agents", repo / ".claude" / "agents"]
    agent_names = {p.stem for d in agent_dirs for p in d.glob("*.md")} if any(d.is_dir() for d in agent_dirs) else set()

    code_dirs = [repo / d for d in SRC_DIRS if (repo / d).exists()]
    rotas: list[str] = []

    for raw in re.findall(r"`([^`\n]+)`", doc_text):
        tok = raw.strip()
        if not tok or re.search(r"[\s`$|<>(){},;=:]", tok):
            continue
        if "*" in tok or "?" in tok or tok.startswith(("...", "../", "/", "-", "#")):
            continue
        if tok in agent_names:
            continue
        home = tok.startswith("~/")
        if not home and "/" not in tok:
            continue
        if re.match(r"^[a-z0-9-]+(/[a-z0-9.-]+)+$", tok) and "." not in tok.rsplit("/", 1)[-1]:
            continue  # proveedor/modelo o dir/dir: ambiguo
        if re.match(r"^(nvidia|meta|openai|opencode|z-ai|google|azure|bedrock|mistral|anthropic)/", tok):
            continue
        if tok.startswith("@") and "/" in tok:
            continue  # paquete npm con scope (@scope/nombre), no es una ruta
        # Artefactos que el port CREA en el proyecto destino o en tiempo de
        # ejecución. Auditando la fuente no existen, y el doc no afirma que
        # existan ahí: describe lo que install.sh siembra. Marcarlos sería un
        # falso positivo medido (7 rutas, 5 de esta clase).
        partes = tok.split("/")
        if partes[0] in (".goldfish", ".opencode"):
            continue  # artefacto de destino/ejecución, no ruta de la fuente
        if tok.endswith("/"):
            # Referencia a un directorio. Puede vivir fuera del repo (un
            # plugin en ~/.config/opencode/plugins/, por ejemplo). Se comprueban
            # SOLO ubicaciones concretas: recorrer ~/.config/opencode entero
            # con rglob cuelga el verificador (node_modules, skills-library).
            nombre = tok.rstrip("/").rsplit("/", 1)[-1]
            candidatos = [
                repo / "plugins" / nombre, repo / ".opencode" / "plugins" / nombre,
                repo / ".opencode" / "agents" / nombre, repo / ".opencode" / "commands" / nombre,
                repo / ".claude" / "agents" / nombre, repo / "agents" / nombre,
                Path.home() / ".config" / "opencode" / "plugins" / nombre,
                Path.home() / ".config" / "opencode" / "commands" / nombre,
                Path.home() / ".config" / "opencode" / "skills" / nombre,
                Path.home() / ".config" / "opencode" / "agents" / nombre,
            ]
            if any(c.is_dir() for c in candidatos):
                continue

        target = Path(os.path.expanduser(tok)) if home else repo / tok
        if target.exists():
            continue

        nombre = tok.rsplit("/", 1)[-1]
        alt = [f.relative_to(repo) for f in files_named(nombre, code_dirs, limit=2)]
        rotas.append(tok + (f"  →  existe como {alt[0]}" if alt else "  →  no está en el repo"))

    if rotas:
        out.append({
            "id": "paths.roticos",
            "claim": f"{len(rotas)} rutas citadas no existen donde el doc dice",
            "doc_says": rotas,
            "reality": {"existen": False},
            "verdict": "FALSE",
            "note": "o el doc quedó atrás, o cita la ruta incompleta",
        })
    return out


def check_env(repo: Path, doc_text: str) -> list[dict]:
    """Variables de entorno citadas que no están en el fichero de ejemplo."""
    out: list[dict] = []
    example = next((repo / f for f in ENV_EXAMPLES if (repo / f).exists()), None)
    if example is None:
        return out

    declared = set(re.findall(r"^\s*([A-Z][A-Z0-9_]{3,})\s*=", example.read_text(errors="replace"), re.M))
    named = set(re.findall(r"\b([A-Z][A-Z0-9_]{5,})\b", doc_text))
    named -= {"README", "TODO", "NOTE", "WARNING", "COGS", "JSON", "HTTP", "HTTPS", "SQL",
              "WCAG", "TDD", "ADR", "JWT", "API", "RBAC", "CRM", "BOM", "HTML", "CSV",
              "PDF", "XLSX", "FCM", "QR", "UUID", "AGENTS", "ECC", "SDD", "EGM", "PRP"}

    candidates = {v for v in named
                  if v in declared
                  or v.endswith(("_ENABLED", "_SECRET", "_FILE", "_ORIGIN", "_NAME", "_NIT",
                                 "_PATH", "_KEY", "_URL", "_TOKEN", "_DAYS", "_JWT"))}
    missing = sorted(v for v in candidates if v not in declared)
    if missing:
        out.append({
            "id": "env.no_declaradas",
            "claim": f"{len(missing)} variables de entorno citadas no están en {example.name}",
            "doc_says": missing,
            "reality": {"declaradas": sorted(declared)},
            "verdict": "FALSE",
            "note": "el doc documenta variables que el operador no verá en el ejemplo",
        })
    return out


def check_routes(repo: Path, doc_text: str) -> list[dict]:
    """Rutas HTTP citadas que no aparecen en el código fuente."""
    out: list[dict] = []
    named = set(re.findall(r"`(/api/[a-z0-9/{}:_-]+)`", doc_text))
    if not named:
        return out
    src = [repo / d for d in SRC_DIRS if (repo / d).exists()]
    # mode="n": las LÍNEAS que declaran rutas, no los nombres de fichero.
    # Con mode="l" (defecto anterior) se comparaba el segmento de la ruta
    # contra una lista de rutas de fichero: "/api/auth/login" se marcaba
    # ausente aunque crates/api/src/routes/auth.rs:34 declare
    # #[post("/login")]. Un FALSE sobre una verdad es el error más caro
    # que puede tener este script.
    body = "\n".join(_rg(r"#\[(get|post|put|delete|patch)\(|\.(get|post|put|delete)\(|@app\.route", src, mode="n", limit=2000))
    missing = [r for r in sorted(named) if r.rstrip("/").rsplit("/", 1)[-1].strip("{}") not in body]
    out.append({
        "id": "rutas",
        "claim": f"{len(missing)} rutas citadas no aparecen en el código" if missing
                 else f"{len(named)} rutas citadas existen en el código",
        "doc_says": missing if missing else sorted(named),
        # `doc_says` cambia de significado según el veredicto (las que faltan
        # o las que existen). `reality` lo deja siempre explícito.
        "reality": {
            "encontradas": sorted(named - set(missing)),
            "ausentes": missing,
            "total_citadas": len(named),
        },
        "verdict": "FALSE" if missing else "VERIFIED",
        "note": "comprobar si se renombraron o nunca se montaron" if missing else "",
    })
    return out


# --------------------------------------------------------------------------- reglas

RULES_FILES = ("goldfish.rules.json", ".goldfish/rules.json")
WEIGHTS = ("blocking", "major", "nit")


def _glob_match(rel: str, pattern: str) -> bool:
    """Glob a regex, versión justa: `**` cruza directorios, `*` no."""
    rx = []
    for part in re.split(r"(\*\*)", pattern):
        if part == "**":
            rx.append(".*")
        else:
            rx.append(re.escape(part).replace(r"\*", "[^/]*").replace(r"\?", "."))
    return re.fullmatch("".join(rx), rel) is not None


def load_project_rules(repo: Path) -> list[dict]:
    """Reglas del proyecto con peso. JSON (sin dependencias) y versionadas:
    viven en la raíz del repo, no en `.goldfish/` (que es estado local)."""
    for name in RULES_FILES:
        p = repo / name
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            return []
        rules = data.get("rules") if isinstance(data, dict) else data
        return [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []
    return []


UNIVERSAL_FILE = Path(__file__).resolve().parent / "rules.universales.json"


def load_universal_rules() -> list[dict]:
    """Las reglas del propio port, con su peso por defecto.

    Están declaradas en un fichero, no en prosa dentro de los comandos: así un
    proyecto puede endurecerlas o debilitarlas de forma explícita, y el
    resultado se puede listar (modo --rules).
    """
    if not UNIVERSAL_FILE.is_file():
        return []
    try:
        data = json.loads(UNIVERSAL_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return []
    rules = data.get("reglas") if isinstance(data, dict) else data
    return [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []


WEIGHT_RANK = {"nit": 0, "major": 1, "blocking": 2}


def effective_rules(repo: Path) -> tuple[list[dict], list[dict]]:
    """Devuelve (registro efectivo, overrides que DEBILITAN una regla).

    Endurecer el peso de una regla universal es libre.
    Debilitarlo exige `por_que` y se reporta como hallazgo: una regla que
    protege la fiabilidad de la revisión no se baja en silencio.
    """
    project = {str(r.get("id")): r for r in load_project_rules(repo) if r.get("id")}
    effective: list[dict] = []
    debilitados: list[dict] = []
    for uni in load_universal_rules():
        uid = str(uni.get("id"))
        local = project.pop(uid, None)
        if not local:
            effective.append({**uni, "origen": "universal"})
            continue
        w_local = str(local.get("weight", uni.get("peso", "major")))
        w_uni = str(uni.get("peso", "major"))
        if WEIGHT_RANK.get(w_local, 1) < WEIGHT_RANK.get(w_uni, 1):
            debilitados.append({
                "id": f"rules.{uid}",
                "claim": f"el proyecto DEBILITA la regla universal '{uid}': {w_uni} → {w_local}",
                "doc_says": [],
                "reality": {"statement": str(uni.get("enunciado", "")), "weight": w_local},
                "verdict": "FALSE",
                "note": str(local.get("por_que", "") or "sin justificación declarada"),
            })
            effective.append({**uni, "peso": w_local,
                             "origen": f"universal (debilitada: {local.get('por_que') or 'sin por_qué'})"})
        else:
            effective.append({**uni, "peso": w_local, "origen": "universal (endurecida por el proyecto)"})
    # las reglas propias del proyecto que no pisan ninguna universal
    for rid, r in project.items():
        effective.append({**r, "peso": r.get("weight", r.get("peso", "major")), "origen": "proyecto"})
    return effective, debilitados


def check_project_rules(repo: Path, doc_text: str) -> list[dict]:
    """Reglas del proyecto: las que tienen `check` se miden contra el repo.

    El peso importa para el arbitraje: una regla `blocking` no se puede
    descartar como un Nit (ver commands/goldfish-resolve.md).
    """
    rules = load_project_rules(repo)
    if not rules:
        return []
    out: list[dict] = []
    respetadas = 0
    for rule in rules:
        rid = str(rule.get("id", "regla"))
        weight = str(rule.get("weight", "major"))
        if weight not in WEIGHTS:
            weight = "major"
        chk = rule.get("check")
        if not isinstance(chk, dict):
            continue  # regla de criterio: la juzgan las lentes, no la máquina
        ctype = chk.get("type")
        excepts = {str(e.get("path")) for e in rule.get("exceptions", []) if isinstance(e, dict)}
        exclude = [str(g) for g in chk.get("exclude", [])]
        hits: list[str] = []
        if ctype == "forbidden":
            pattern = str(chk.get("pattern", ""))
            dirs = [repo / str(d) for d in chk.get("paths", []) if (repo / str(d)).exists()]
            if not pattern or not dirs:
                continue
            for ln in _rg(pattern, dirs, mode="n", limit=1000):
                f = ln.split(":", 1)[0]
                rel = os.path.relpath(f, repo)
                if rel in excepts:
                    continue
                if any(_glob_match(rel, g) for g in exclude):
                    continue
                hits.append(ln)
        elif ctype == "forbidden_path":
            for rel in chk.get("paths", []):
                if (repo / str(rel)).exists():
                    hits.append(str(rel))
        else:
            continue
        if hits:
            out.append({
                "id": f"rules.{rid}",
                "claim": f"la regla '{rid}' (peso {weight}) se incumple en {len(hits)} sitio(s)",
                "doc_says": hits,
                "reality": {
                    "statement": str(rule.get("statement", "")),
                    "weight": weight,
                    "excepciones": sorted(excepts),
                },
                "verdict": "FALSE",
                "note": "regla del proyecto; con peso blocking no se puede descartar como Nit",
            })
        else:
            respetadas += 1
    if respetadas and not out:
        out.append({
            "id": "rules.respetadas",
            "claim": f"{respetadas} regla(s) de proyecto con check se respetan",
            "doc_says": [],
            "reality": {"reglas": respetadas},
            "verdict": "VERIFIED",
            "note": "",
        })
    return out


# --------------------------------------------------------------------------- aprendizaje

JOURNAL = ".goldfish/journal.jsonl"
LEARNED = ".goldfish/learned.json"
UMBRAL_PROMOCION = 3   # veces aplicado antes de proponerlo como regla
UMBRAL_ASENTADO = 2    # veces contestado con prueba antes de darlo por decidido
UMBRAL_RUIDO = 3       # veces registrado sin arreglo antes de dejar de despacharlo


def learn(repo: Path) -> dict:
    """Aprende del uso: qué se repitió, qué se decidió y qué ya es ruido.

    El diario lo escribe /goldfish-resolve, una línea JSON por hallazgo. Aquí se
    agrega y se devuelve el destilado: lo que ya está decidido (no se vuelve a
    litigar), lo que por recurrencia merece ser regla, y lo que por no arreglarse
    nunca merece dejar de despacharse. Verbosity → decisiones.
    """
    j = repo / JOURNAL
    if not j.is_file():
        return {"asentados": [], "promocionables": [], "ruidosos": [], "eventos": 0}
    patrones: dict[str, dict] = {}
    eventos = 0
    for line in j.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        eventos += 1
        key = str(ev.get("patron") or ev.get("hallazgo") or "").strip().lower()
        if not key:
            continue
        p = patrones.setdefault(key, {"patron": key, "aplicado": 0, "contestado": 0,
                                     "declinado": 0, "escalado": 0, "veces": 0,
                                     "docs": set(), "primero": ev.get("ts", "")})
        p["veces"] += 1
        p["docs"].add(str(ev.get("doc", "?")))
        cat = str(ev.get("categoria", "")).upper()
        if cat == "PROPOSE FIX" and str(ev.get("estado", "")).startswith("aplicado"):
            p["aplicado"] += 1
        elif cat == "CONTEST":
            p["contestado"] += 1
        elif cat == "DECLINE":
            p["declinado"] += 1
        elif cat == "ESCALATE":
            p["escalado"] += 1
    asentados = [p for p in patrones.values() if p["contestado"] >= UMBRAL_ASENTADO]
    promocionables = [p for p in patrones.values() if p["aplicado"] >= UMBRAL_PROMOCION]
    ruidosos = [p for p in patrones.values()
                if p["declinado"] + p["escalado"] >= UMBRAL_RUIDO and p["aplicado"] == 0]
    for grupo in (asentados, promocionables, ruidosos):
        for p in grupo:
            p["docs"] = sorted(p["docs"])
    return {"asentados": asentados, "promocionables": promocionables,
            "ruidosos": ruidosos, "eventos": eventos}


def write_learned(repo: Path) -> dict:
    """Escribe el destilado donde los comandos puedan leerlo sin pensar."""
    out = learn(repo)
    dest = repo / LEARNED
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


CHECKS = (check_migrations, check_tests, check_not_implemented, check_routes, check_env,
          check_paths, check_project_rules)


def verify(doc: Path, repo: Path) -> dict:
    text = doc.read_text(errors="replace")
    _, debilitados = effective_rules(repo)
    findings: list[dict] = [f for chk in CHECKS for f in chk(repo, text)] + debilitados
    rank = {"FALSE": 0, "STALE": 1, "VERIFIED": 2, "UNVERIFIABLE": 3}
    findings.sort(key=lambda f: (rank.get(f["verdict"], 9), f["id"]))
    counts = {v: sum(1 for f in findings if f["verdict"] == v)
              for v in ("FALSE", "STALE", "VERIFIED", "UNVERIFIABLE")}
    return {"doc": str(doc), "repo": str(repo), "counts": counts, "findings": findings}


# --------------------------------------------------------------------------- CLI

def h(doc: Path, repo: Path, out: list[str]) -> None:
    r = verify(doc, repo)
    c = r["counts"]
    out.append(f"\n  {doc}")
    out.append("  " + "─" * 62)
    if not r["findings"]:
        out.append("  (sin afirmaciones comprobables: todo pasa al revisor LLM)")
    for f in r["findings"]:
        icon = {"FALSE": "✗ FALSE", "STALE": "↑ STALE",
                "VERIFIED": "✓ verified", "UNVERIFIABLE": "? sin criterio"}[f["verdict"]]
        out.append(f"  {icon:15s} {f['claim']}")
        if f["note"]:
            out.append(f"  {'':15s} └─ {f['note']}")
    out.append("  " + "─" * 62)
    out.append(f"  {c['FALSE']} falsas · {c['STALE']} desactualizadas · "
               f"{c['VERIFIED']} correctas · {c['UNVERIFIABLE']} sin verificar")


def main() -> int:
    ap = argparse.ArgumentParser(description="Verificación determinista de afirmaciones de documentos.")
    ap.add_argument("doc", nargs="?", type=Path, help="documento a verificar")
    ap.add_argument("--repo", type=Path, default=Path.cwd(), help="raíz del repo (default: cwd)")
    ap.add_argument("--dir", type=Path, default=None, help="verificar una carpeta entera de markdown")
    ap.add_argument("--json", type=Path, default=None, help="escribir informe JSON")
    ap.add_argument("--rules", action="store_true",
                    help="listar el registro efectivo de reglas (universales + del proyecto) con su peso")
    ap.add_argument("--learn", action="store_true",
                    help="destilar el diario de resoluciones en decisiones (asentadas, promocionables, ruido)")
    args = ap.parse_args()

    repo = args.repo.resolve()
    if args.rules:
        efectivas, _ = effective_rules(repo)
        print(f"\n  registro efectivo de reglas — {repo}")
        print("  " + "─" * 76)
        print(f"  {'peso':10s} {'id':32s} {'origen':38s}")
        print("  " + "─" * 76)
        for r in sorted(efectivas, key=lambda x: -WEIGHT_RANK.get(str(x.get("peso")), 1)):
            print(f"  {str(r.get('peso')):10s} {str(r.get('id'))[:32]:32s} {str(r.get('origen'))[:38]:38s}")
        print("  " + "─" * 76)
        print(f"  {len(efectivas)} reglas · {sum(1 for r in efectivas if str(r.get('peso'))=='blocking')} blocking")
        return 0

    if args.learn:
        out = write_learned(repo)
        print(f"\n  aprendizaje desde {repo / JOURNAL}")
        print("  " + "─" * 76)
        print(f"  eventos en el diario: {out['eventos']}")
        for grupo, titulo in (("asentados", "DECIDIDOS (no se vuelven a litigar)"),
                              ("promocionables", " PROMOCIONABLES a regla (por recurrencia)"),
                              ("ruidosos", "RUIDO (registrado, nunca arreglado: candidato a no despachar)")):
            filas = out[grupo]
            print(f"\n  {titulo} — {len(filas)}")
            for p in sorted(filas, key=lambda x: -x["veces"])[:12]:
                print(f"    ×{p['veces']:>3}  {p['patron'][:56]:56s} "
                      f"(aplicado {p.get('aplicado',0)}, contestado {p.get('contestado',0)}, "
                      f"declinado {p.get('declinado',0)}, escalado {p.get('escalado',0)})")
        if not (out["asentados"] or out["promocionables"] or out["ruidosos"]):
            print("\n  (nada todavía: hacen falta más ciclos de resolución)")
        print(f"\n  destilado escrito en {repo / LEARNED}")
        return 0

    if args.dir:
        docs = sorted(p for p in args.dir.rglob("*.md") if "node_modules" not in p.parts)
        if not docs:
            print(f"sin markdown en {args.dir}", file=sys.stderr)
            return 2
        out, json_docs = [], []
        for d in docs:
            h(d, repo, out)
            json_docs.append(verify(d, repo))
        print("\n".join(out))
        print(f"\n  tabla de deriva: {args.dir}")
        print(f"  {'documento':52s} FALSE STALE VERIF")
        for d, r in zip(docs, json_docs):
            c = r["counts"]
            flag = "  <-- deriva" if c["FALSE"] or c["STALE"] else ""
            print(f"  {str(d.relative_to(args.dir))[:52]:52s} {c['FALSE']:5d} {c['STALE']:5d} {c['VERIFIED']:5d}{flag}")
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(json_docs, indent=1, ensure_ascii=False), encoding="utf-8")
        return 0 if all(r["counts"]["FALSE"] == 0 for r in json_docs) else 1

    if not args.doc:
        ap.error("hace falta un documento o --dir")
    if not args.doc.exists():
        print(f"no existe {args.doc}", file=sys.stderr)
        return 2

    out: list[str] = []
    h(args.doc, repo, out)
    print("\n".join(out))
    print("\n  Lo UNVERIFIABLE es lo único que debe juzgar un LLM.")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(verify(args.doc, repo), indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if verify(args.doc, repo)["counts"]["FALSE"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
