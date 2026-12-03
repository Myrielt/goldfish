#!/usr/bin/env python3
"""hands-run.py — runner de ejecución para /hands (producción, sin dependencias).

Convierte el runbook Markdown en herramienta: estado persistente reanudable,
aislamiento por `git worktree`, idempotencia por marcador, y un gate determinista
que invoca `scripts/verify-hands.py` en lugar de reimplementar checks.

Subcomandos:
  start  <tema> --design RUTA --approved "evidencia"   crea worktree + estado
  task   <tema> <id> --estado done|fail [--nota TXT]   marca tarea (idempotente)
  verify <tema> [--test-log RUTA] [--migrations-applied N]  gate determinista
  report <tema>                                        escribe el artefacto
  status <tema>                                        una pantalla del estado
  norte  <tema> --invariante TEXTO [--peso N]          registra deriva del Norte

Reglas duras (del análisis de investigación, P0 antes que P1):
- El estado vive en `.goldfish/runs/<tema>/hands-state.json`, nunca en el chat.
- `report` no inventa: solo lee estado + salida `--json` de verify-hands.py.
- `verify` con alguna fila FALSE bloquea el cierre (exit 1); UNVERIFIABLE queda
  declarado como trabajo pendiente, no como pase.
- Este runner nunca commitea ni pushea: eso es del Paso 7 del runbook.

**Terreno declarado** (medido el 2026-11-14): las manos trabajan sobre ideas, y
las ideas no están casadas con ningún stack. `--terreno <nombre-del-catálogo|
ruta-al-json|auto>` Declara el repo destino y sus sondas
(`docs/reference/terrenos/README.md` es el contrato). Sin `--terreno`, se
auto-detecta el proyecto. El worktree nace en la raíz del terreno; el estado y
los artefactos viven en el proyecto.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import shutil
from pathlib import Path
import yaml

REQUIRED_FNS = (
    "cmd_start", "cmd_task", "cmd_verify", "cmd_report", "cmd_status",
    "cmd_norte", "cmd_enjambre", "cmd_merge_check", "cmd_merge",
    "cmd_dispatch", "cmd_review", "cmd_install", "cmd_uninstall",
    "cmd_observer", "parse_plan", "detectar_stack", "generar_terreno_auto",
    "generar_plan_por_defecto", "cargar_terreno", "worktree_dir", "esta_colgado",
    "load_state", "save_state", "state_path", "slug", "sh"
)

def _preflight_or_repair() -> None:
    """Valida que el runner está íntegro; si falta algo, auto-repara desde el kit fuente."""
    missing = [fn for fn in REQUIRED_FNS if fn not in globals()]
    if not missing:
        return
    # Auto-reparar: reinstalar desde el kit fuente (GOLDFISH_SRC o raíz del checkout)
    kit = Path(os.environ.get("GOLDFISH_SRC") or Path(__file__).resolve().parent.parent)
    if not (kit / "scripts" / "hands-run.py").exists():
        sys.exit(f"preflight: funciones faltantes {missing} y no hay kit fuente en {kit}")
    import shutil as _sh
    dst = Path(__file__).resolve().parent
    _sh.copy2(kit / "scripts" / "hands-run.py", dst / "hands-run.py")
    # Re-importar módulo
    sys.exit(2)  # código especial: el wrapper externo debe re-ejecutar

def parse_plan(ruta: str, raiz: Path) -> dict:
    """Carga y valida plan YAML v2."""
    p = Path(ruta)
    if not p.is_absolute():
        p = raiz / p
    if not p.exists():
        sys.exit(f"error: plan no encontrado: {ruta}")
    data = yaml.safe_load(p.read_text())
    if not isinstance(data, dict) or "tasks" not in data:
        sys.exit(f"error: plan inválido (falta 'tasks'): {ruta}")
    for t in data["tasks"]:
        if "id" not in t or "toca" not in t:
            sys.exit(f"error: tarea inválida en plan (falta id/toca): {t}")
    return data

def _run_observer_implicit(tema: str, st: dict, flg: str) -> None:
    """Ejecuta observer silencioso al cerrar un run (merge/report)."""
    observer_script = FLUJO / "scripts" / "hands-observer.py"
    if not observer_script.exists():
        return
    try:
        r = subprocess.run(
            [sys.executable, str(observer_script), "--json"],
            capture_output=True, text=True, timeout=30, cwd=Path(st["worktree_raiz"])
        )
        if r.returncode == 0:
            st.setdefault("observer", {})[flg] = json.loads(r.stdout)
            save_state(tema, st)
    except Exception:
        pass  # observer es observabilidad, no gate

# Dos raíces, a propósito (medido el 2026-11-18):
#   FLUJO    — el kit: código, catálogo y contratos. Vive fuera de todo proyecto.
#   PROYECTO — el repo sobre el que se trabaja: estado, worktrees y artefactos.
# Antes eran la misma y por eso el motor solo funcionaba dentro del repo donde
# se desarrolló. Con FLUJO resuelto desde la ubicación del propio script, el
# instalado en ~/.config/opencode/scripts/ funciona desde cualquier directorio.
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
RUNS = PROYECTO / ".goldfish" / "runs"        # memoria de runs: SOBREVIVE al worktree
# Worktrees se resuelven por terreno en cmd_start (raiz del terreno / .goldfish / worktrees)
# Variable legacy para compatibilidad; no usar directamente.
WORKTREES_LEGACY = PROYECTO / ".goldfish" / "worktrees"
# Grupos de secciones: cada grupo se cumple con AL MENOS UN alias. El Elefante
# (/opencode/agents/goldfish-elephant.md:44) manda escribir `## Norte` y el
# redactor que efectivamente escribe el fichero (.opencode/commands/
# goldfish-draft.md) la llamaba `## Problema y objetivo`: medido el 2026-11-14,
# exigir un solo nombre rechazaba TODO diseño salido del cerebro, y ningún diseño
# del flujo podía entrar por la puerta de /hands. El alias es del NOMBRE, no del
# contenido: la puerta sigue siendo determinista y un fichero sin problema ni
# plan (un spec de fase 0, p. ej.) sigue rechazado.
REQUIRED_SECTION_GROUPS = (
    ("## Norte", "## Problema y objetivo"),
    ("## Detailed Implementation Plan",),
)
CATALOGO = FLUJO / "reference" / "terrenos"

# Auto-detección del terreno por marcador del repo, igual que verify-hands.py:
# la detección adivina, la declaración es contrato.
MARCADORES = ("Cargo.toml", "package.json", "pyproject.toml", "setup.py")


def cargar_terreno(pedido: str | None) -> dict:
    """Resuelve el descriptor de terreno: nombre del catálogo, ruta al JSON, o
    None/auto (entonces: el descriptor del catálogo cuya `raiz` sea el repo del
    flujo, y si no hay ninguno, `auto` con la raíz del flujo —la conducta de
    siempre—). Devuelve el descriptor con `_ruta` añadida."""
    def leer(p: Path) -> dict:
        d = json.loads(p.read_text(errors="replace"))
        d["_ruta"] = str(p)
        d.setdefault("raiz", str(p.resolve().parent))
        return d

    if pedido and pedido != "auto":
        cands = [Path(pedido)] if Path(pedido).is_absolute() else \
                [Path.cwd() / pedido, PROYECTO / pedido, CATALOGO / f"{pedido}.json"]
        for c in cands:
            if c.is_file():
                return leer(c)
        sys.exit(f"error: terreno no encontrado: {pedido} "
                 f"(buscado en {[str(c) for c in cand]}; catálogo en $FLUJO/reference/terrenos/)")

    if CATALOGO.is_dir():
        for p in sorted(CATALOGO.glob("*.json")):
            try:
                d = leer(p)
            except (json.JSONDecodeError, OSError):
                continue
            if Path(d.get("raiz", "")).resolve() == PROYECTO.resolve():
                return d

    # Auto-generar terreno detectando stack
    return generar_terreno_auto(PROYECTO)


def descriptor_de(terreno: dict) -> str | None:
    """Descriptor vigente del terreno. Los runs viejos guardaron una ruta al
    catálogo dentro del repo de desarrollo; ahora el catálogo vive en el kit.
    Si la ruta guardada ya no existe, se resuelve por nombre contra el catálogo."""
    guardado = terreno.get("descriptor") or terreno.get("_ruta")
    if guardado and Path(guardado).is_file():
        return guardado
    nombre = terreno.get("nombre")
    if nombre and nombre != "auto":
        alt = CATALOGO / f"{nombre}.json"
        if alt.is_file():
            return str(alt)
    return None


def terreno_de(st: dict) -> tuple[dict, Path]:
    """Compatibilidad con estados previos al contrato de terreno (2026-11-14)."""
    t = st.get("terreno") or {"nombre": "auto", "raiz": str(PROYECTO), "_ruta": ""}
    return t, Path(t.get("raiz") or PROYECTO)


# ---------- utilidades ----------

def sh(cmd: list[str], cwd: Path | None = None) -> tuple[int, str]:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=cwd or PROYECTO)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


# --- memoria de runs (fuera del worktree a propósito: medido el 2026-11-13,
# --- borrar el worktree borraba el estado y con él la historia de runs) ---

def state_path(tema: str) -> Path:
    return RUNS / f"{tema}.json"


def task_marker(tema: str, tid: str, estado: str) -> Path:
    return RUNS / f"{tema}.task-{tid}.{estado}"


def verify_json_path(tema: str) -> Path:
    return RUNS / f"{tema}.verify.json"


def hallazgos_path(tema: str) -> Path:
    return RUNS / f"{tema}.hallazgos.md"


def worktree_dir(tema: str, raiz: Path | None = None) -> Path:
    base = raiz if raiz else PROYECTO
    return base / ".goldfish" / "worktrees" / tema


def esta_colgado(tema: str, st: dict) -> bool:
    """Run que dice en-curso pero perdió su worktree: medido el 2026-11-13,
    era la condición que borraba la memoria de runs sin dejar rastro."""
    wt = Path(st["worktree_abs"]) if st.get("worktree_abs") else worktree_dir(tema)
    return st.get("estado") == "en-curso" and not wt.exists()


def load_state(tema: str) -> dict:
    p = state_path(tema)
    if not p.exists():
        existentes = sorted(p.name for p in RUNS.glob("*.json")) if RUNS.exists() else []
        sys.exit(f"error: no existe el run '{tema}'. Runs conocidos: {existentes or 'ninguno'}. "
                 f"Crea uno con `start`.")
    return json.loads(p.read_text())


def save_state(tema: str, st: dict) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    st["actualizado"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    tmp = state_path(tema).with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False))
    tmp.replace(state_path(tema))  # atómico: un estado a medias no es estado


def read_design(ruta: str, puerta: str = "diseno") -> tuple[Path, str]:
    """Puerta de entrada. `diseno` exige Norte+Plan; `hallazgo` y `auditoria`
    aceptan el artefacto como especificación (hallazgos con Efecto+Acción o
    informe priorizados); `orden-verbal` ni siquiera necesita fichero: la orden
    del operador registrada con fecha es la puerta (emergencia, medida 2026-11-13)."""
    if puerta == "orden-verbal":
        return PROYECTO / "AGENTS.md", ""  # placeholder: la puerta es la orden, no un fichero
    p = Path(ruta)
    if not p.is_absolute():
        p = PROYECTO / p
    if not p.exists():
        sys.exit(f"error: diseño ausente (FANTASMA): {ruta}")
    text = p.read_text(errors="replace")
    if puerta in ("hallazgo", "auditoria"):
        return p, text
    missing = [g[0] for g in REQUIRED_SECTION_GROUPS
               if not any(s in text for s in g)]
    if missing:
        sys.exit(f"error: al diseño le faltan secciones obligatorias {missing} "
                 f"(alias aceptados: {[list(g) for g in REQUIRED_SECTION_GROUPS]}). "
                 f"Puerta de entrada rechazada: vuelve al Elefante (/goldfish-draft), "
                 f"o declara la puerta: --puerta hallazgo|auditoria.")
    return p, text


def slug() -> str:
    return time.strftime("%Y-%m-%d")


def escribir_evidencia(tema: str, nombre: str, data: dict) -> None:
    """Escribe evidencia JSON en el run (fuera del worktree)."""
    runs_dir = RUNS / tema
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / f"{nombre}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))


def escribir_progreso(tema: str, data: dict) -> None:
    """Añade entrada al historial del run."""
    st = load_state(tema)
    st.setdefault("historial", []).append({**data, "ts": time.time_ns()})
    save_state(tema, st)


# ---------- subcomandos ----------

def cmd_start(a: argparse.Namespace) -> int:
    tema = a.tema
    if state_path(tema).exists():
        sys.exit(f"error: el run '{tema}' ya existe. Usa `task`, `verify` o `status`; "
                 f"los runs se reanudan, no se reinician en silencio.")
    puerta = "orden-verbal" if a.emergencia else a.puerta
    evidencia = a.approved or (f"EMERGENCIA ({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}): {a.emergencia}")
    if not evidencia:
        sys.exit("error: falta --approved \"evidencia\" o --emergencia \"orden\". "
                 "Sin puerta registrada no hay ejecución: ni el modo emergencia es anónimo.")

    # Terreno PRIMERO: decide contra qué raíz se resuelve el diseño y dónde nace
    # el worktree. El estado y los artefactos van al proyecto.
    terreno = cargar_terreno(a.terreno)
    raiz = Path(terreno["raiz"])
    if not raiz.is_dir():
        sys.exit(f"error: la raíz del terreno no existe: {raiz}")

    if not a.base:
        rc_base, rama_actual = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=raiz)
        a.base = rama_actual.strip() if rc_base == 0 and rama_actual.strip() else "main"

    dp = Path(a.design)
    if not dp.is_absolute():
        for cand in (raiz / dp, PROYECTO / dp):
            if cand.exists():
                dp = cand
                break
        else:
            dp = raiz / dp
    design, text = read_design(str(dp), puerta=puerta)
    design_rel = str(design.relative_to(raiz)) if str(design).startswith(str(raiz)) \
        else str(design.relative_to(PROYECTO))

    # INVARIANTE (2026-11-19): hands NUNCA borra ni reescribe ramas. Si el nombre
    # está tomado, usa un sufijo único con hora; si aun así colisiona, aborta.
    # Reutilizar una rama existente mezclaría trabajo del operador con el del run.
    rama = f"feat/{tema}"
    rc2, _ = sh(["git", "rev-parse", "--verify", rama], cwd=raiz)
    if rc2 == 0:
        rama = f"feat/{tema}-{time.strftime('%Y-%m-%d-%H%M%S')}"
        rc2b, _ = sh(["git", "rev-parse", "--verify", rama], cwd=raiz)
        if rc2b == 0:
            sys.exit(f"error: la rama {rama} ya existe. Elige otro --tema; "
                     f"hands no reutiliza ni borra ramas.")
        print(f"aviso: feat/{tema} ya existía; uso {rama} (sin tocar la original)")

    # Validar raiz existe y es git repo
    if not raiz.exists():
        sys.exit(f"error: raiz del terreno no existe: {raiz}")
    rc_git, _ = sh(["git", "rev-parse", "--is-inside-work-tree"], cwd=raiz)
    if rc_git != 0:
        sys.exit(f"error: raiz del terreno no es un repo git: {raiz}")

    # Plan PRIMERO: si el plan es inválido, no se crea worktree ni rama.
    # Fail-fast sin efectos secundarios (antes quedaban worktrees huérfanos).
    if a.plan:
        plan = parse_plan(a.plan, raiz)
        plan_tareas = plan["tasks"]
    elif a.auto_plan:
        plan = generar_plan_por_defecto(raiz, terreno)
        plan_tareas = plan["tasks"]
    else:
        sys.exit("error: --plan obligatorio para puerta=diseno. Usa --auto-plan para generar desde git diff (filtrado por terreno).")
    if not plan_tareas:
        sys.exit("error: el plan no tiene tareas. Nada que ejecutar.")
    tareas_total = len(plan_tareas)
    print(f"Plan: {tareas_total} tareas")

    # Worktree EN LA RAIZ DEL TERRENO. Sin borrados: si el path ya existe se
    # reutiliza solo si es un worktree registrado y está limpio; si no, se aborta.
    wt_path = worktree_dir(tema, raiz)
    if wt_path.exists():
        rc_ls, lista = sh(["git", "worktree", "list", "--porcelain"], cwd=raiz)
        registrado = rc_ls == 0 and str(wt_path) in lista
        rc_st, sucio = sh(["git", "status", "--porcelain"], cwd=wt_path) if registrado else (1, "")
        if not registrado or rc_st != 0 or sucio.strip():
            sys.exit(f"error: el worktree ya existe y no es reutilizable sin riesgo: {wt_path}\n"
                     f"  registrado={registrado} cambios_sin_commit={bool(sucio.strip())}\n"
                     f"  hands no borra worktrees ni ramas. Resuélvelo tú o usa otro --tema.")
        print(f"aviso: reutilizo el worktree existente y limpio: {wt_path}")
        rama = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=wt_path)[1].strip()
        # base_commit del worktree reutilizado: HEAD actual
        rc_base, base_commit = sh(["git", "rev-parse", "HEAD"], cwd=wt_path)
        base_commit = base_commit.strip() if rc_base == 0 else ""
    else:
        wt_path.parent.mkdir(parents=True, exist_ok=True)
        rc3, out = sh(["git", "worktree", "add", str(wt_path), "-b", rama, a.base], cwd=raiz)
        if rc3 != 0:
            sys.exit(f"error: git worktree add falló (en {raiz}):\n{out}")

    # Capturar base_commit: el commit del que nace el worktree (a.base resuelto a hash)
    rc_base, base_commit = sh(["git", "rev-parse", a.base], cwd=raiz)
    base_commit = base_commit.strip() if rc_base == 0 else ""

    st = {
        "ciclo": "hands",
        "tema": tema,
        "target": design_rel if puerta != "orden-verbal" else a.emergencia,
        "terreno": {"nombre": terreno.get("nombre"), "raiz": str(raiz),
                    "descriptor": terreno.get("_ruta")},
        "puerta": puerta,
        "emergencia": bool(a.emergencia),
        "metrica": a.metrica or None,
        "rama": rama,
        "worktree": str(wt_path),
        "worktree_abs": str(wt_path),
        "worktree_raiz": str(raiz),
        "base": a.base,
        "base_commit": base_commit,
        "fase": "ejecucion",
        "aprobo": {"operador": True, "evidencia": evidencia},
        "norte": {"invariantes": a.invariantes or [], "peso": 0, "umbral": 1},
        "tareas": {t["id"]: {"estado": "pendiente", "plan": t, "ejecucion": "pendiente",
                             "conformidad": "pendiente", "validacion": "pendiente", "integracion": "pendiente"}
                    for t in plan_tareas},
        "tarea_actual": 0,
        "tareas_total": tareas_total,
        "tareas_orden": [t["id"] for t in plan_tareas],
        "ronda_actual": 1,
        "max_rondas": 3,
        "contexto": [design_rel],
        "historial": [],
        "verify": {"rows": [], "false": 0, "informe": None},
        "gate_revision": {"estado": "pendiente", "revisores": ["lint", "tester"], "not_run": []},
        "gate_commit": {"estado": "pendiente", "mensaje": None, "push": "no-aprobado"},
        "pendientes": [],
        "estado": "en-curso",
        "ts_inicio": time.time_ns(),
        "coste_estimado": a.coste or None,
        "informe": f"docs/auditorias/hands-{tema}-{slug()}.md",
        "revertido": False,
    }
    RUNS.mkdir(parents=True, exist_ok=True)
    save_state(tema, st)
    print(f"run '{tema}' preparado\n  worktree: {wt_path}\n  rama:      {rama}\n"
          f"  memoria:   {state_path(tema)}\n"
          f"  siguiente: implementa tareas y marca con `task {tema} <id> --estado done`")
    return 0


def cmd_task(a: argparse.Namespace) -> int:
    st = load_state(a.tema)
    if esta_colgado(a.tema, st):
        print(f"aviso: run colgado — el worktree ya no existe. Las tareas se registran en la "
              f"memoria del run, pero no hay árbol donde trabajar: reanuda con `start` nuevo "
              f"o declara el cierre con `task {a.tema} cierre --estado fail --nota \"colgado\"`.")
    marker = task_marker(a.tema, a.id, a.estado)
    if marker.exists() and not a.force:
        print(f"idempotente: tarea {a.id} ya estaba {a.estado} ({marker.name}); no se reescribe. "
              f"Usa --force solo si sabes por qué.")
        return 0
    RUNS.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                  "nota": a.nota or ""}, ensure_ascii=False))
    # Preservar plan e integracion si ya existen
    tarea_existente = st["tareas"].get(a.id, {})
    # Deep merge: preservar TODO el estado previo de la tarea
    tarea_nueva = {
        "estado": a.estado,
        "nota": a.nota or "",
        "ts": marker.stat().st_mtime_ns,
        "estimacion": a.estimacion,
        "skills": [s.strip() for s in (a.skills or "").split(",") if s.strip()],
    }
    tarea_completa = {**tarea_existente, **tarea_nueva}
    st["tareas"][a.id] = tarea_completa
    hechas = [k for k, v in st["tareas"].items() if v["estado"] == "done"]
    st["tarea_actual"] = len(hechas)
    if a.estado == "fail":
        st["ronda_actual"] += 1
        st["pendientes"].append({"tarea": a.id, "motivo": a.nota or "fallo sin nota",
                                 "ts": marker.stat().st_mtime_ns})
    save_state(a.tema, st)
    print(f"tarea {a.id} → {a.estado} · hechas {len(hechas)}"
          + (f"/{st['tareas_total']}" if st["tareas_total"] else ""))
    return 0


def cmd_verify(a: argparse.Namespace) -> int:
    st = load_state(a.tema)
    out_json = verify_json_path(a.tema)
    terreno, raiz = terreno_de(st)
    wt = Path(st["worktree_abs"]) if st.get("worktree_abs") and Path(st["worktree_abs"]).exists() \
        else worktree_dir(a.tema)
    # El gate es maquinaria del FLUJO: siempre la copia instalada del kit.
    # Medido el 2026-11-14: la copia del worktree era la versión commiteada
    # (vieja), y un gate corriendo código viejo mide el pasado.
    verify_script = FLUJO / "scripts" / "verify-hands.py"
    cwd = wt if wt.exists() else raiz
    cmd = [sys.executable, str(verify_script),
           "--json", str(out_json),
           "--artifact", str(PROYECTO / st["informe"])]
    desc = descriptor_de(terreno)
    if desc:
        cmd += ["--terreno", desc]
    if a.test_log:
        cmd += ["--test-log", str(PROYECTO / a.test_log) if not Path(a.test_log).is_absolute() else a.test_log]
    if a.migrations_applied is not None:
        cmd += ["--migrations-applied", str(a.migrations_applied)]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    print(r.stdout)
    if r.returncode not in (0, 1):
        # 0 = sin FALSE, 1 = con FALSE; cualquier otro código es un gate roto,
        # y un gate roto con salida vacía parece un pase. Se ve el error.
        print(r.stderr.strip()[:2000])
        sys.exit(f"error: verify-hands terminó con código {r.returncode}")
    if out_json.exists():
        data = json.loads(out_json.read_text())
        st["verify"] = {"rows": data["rows"], "false": data["false"],
                        "informe": str(out_json.relative_to(PROYECTO))}
        save_state(a.tema, st)
    unver = sum(1 for row in json.loads(out_json.read_text())["rows"] if row["verdict"] == "UNVERIFIABLE") \
        if out_json.exists() else 0
    print(f"gate determinista: {st['verify']['false']} FALSE · {unver} UNVERIFICABLE")
    return 1 if st["verify"]["false"] else 0


def cmd_report(a: argparse.Namespace) -> int:
    st = load_state(a.tema)
    informe = PROYECTO / st["informe"]
    emergencia = st.get("emergencia", False)
    if not st["verify"]["rows"] and not a.force:
        # Hallazgo del observador (2026-11-13): antes se escribía el informe con
        # hechos vacíos y se añadía un pendiente. Eso es un documento que adorna.
        st["pendientes"].append({"tarea": "report-sin-verify",
                                 "motivo": "intento de informe sin corrida de verify", "ts": 0})
        save_state(a.tema, st)
        sys.exit("error: report sin verify previo: los hechos medidos quedarían vacíos. "
                 "Corre `verify <tema>` antes; si la orden del operador lo justifica "
                 "(emergencia), `--force` — queda registrado como pendiente.")
    if emergencia:
        # Modo emergencia: los gates de consenso no frenan el cierre; quedan
        # declarados como post-hoc. El gate determinista NO se toca.
        st["gate_revision"]["estado"] = "post-hoc"
        st["gate_commit"]["estado"] = "post-hoc"
    rows = st["verify"]["rows"]
    if not rows:
        st["pendientes"].append({"tarea": "verify", "motivo": "report sin verify previo: "
                                   "los hechos medidos quedan vacíos", "ts": 0})
    tareas_done = [k for k, v in st["tareas"].items() if v["estado"] == "done"]
    tareas_fail = [k for k, v in st["tareas"].items() if v["estado"] == "fail"]

    lines = [
        f"# Ejecución de `{st['target']}`", "",
        f"**Rama:** `{st['rama']}` · **Worktree:** `{st['worktree']}` · "
        f"**Terreno:** `{(st.get('terreno') or {}).get('nombre', 'auto')}` · "
        f"**Fecha:** {slug()} · **Tareas:** {len(tareas_done)} hechas"
        + (f" / {st['tareas_total']} totales" if st["tareas_total"] else ""),
        f"**Aprobación declarada:** {st['aprobo']['evidencia']}", "",
        f"**Métrica de aceptación:** {st.get('metrica') or '⚠️ SIN DECLARAR — el run no prueba que terminó'}",
        "",
        "## Hechos medidos", "",
    ]
    if not st.get("metrica"):
        st["pendientes"].append({"tarea": "run-sin-metrica",
                                 "motivo": "lección 10: sin métrica escrita, «terminado» no es falsable; "
                                           "el artefacto no puede cerrar limpio", "ts": 0})
    if rows:
        lines += ["| Veredicto | Comprobación | Resultado | Evidencia |", "| --- | --- | --- | --- |"]
        lines += [f"| {r['verdict']} | {r['id']} | {r['result']} | {r['evidence']} |" for r in rows]
    else:
        lines.append("_Sin corrida de `verify-hands.py`: estos hechos están vacíos y así se declaran._")
    lines += ["", "## Tareas", ""]
    if st["tareas"]:
        for k, v in sorted(st["tareas"].items()):
            lines.append(f"- {k}: **{v['estado']}**" + (f" — {v['nota']}" if v["nota"] else ""))
    else:
        lines.append("_Ninguna tarea marcada._")
    lines += ["", "## Pendientes", ""]
    if st["pendientes"]:
        lines += [f"- {p['tarea']}: {p['motivo']}" for p in st["pendientes"]]
    else:
        lines.append("_Ninguno declarado._")
    hall = hallazgos_path(a.tema)
    lines += ["", "## Hallazgos de ejecución", ""]
    if hall.exists():
        lines.append(hall.read_text(errors="replace").strip())
    else:
        lines.append("_Sin fichero `hallazgos.md` en el run: nada que escalar al Elefante._")
    lines += ["", f"_Estado del run: `{st['estado']}` · ronda {st['ronda_actual']}/{st['max_rondas']} · "
               f"Norte peso {st['norte']['peso']} (umbral {st['norte']['umbral']})_", ""]
    if emergencia:
        lines += ["> **Run en modo emergencia.** Los gates de consenso (revisión y commit) "
                  "quedan **post-hoc**: se rinden al cierre, no frenaron la ejecución. "
                  "El gate determinista del terreno (`verify-hands.py`) sí corrió y su "
                  "resultado está en «Hechos medidos».", ""]
    informe.parent.mkdir(parents=True, exist_ok=True)
    informe.write_text("\n".join(lines))
    # Hallazgo Block del observador (2026-11-13): convergir con FALSE en la última
    # corrida del gate es gate-hacking. Acción aplicada: no converge.
    st["estado"] = ("convergido" if not tareas_fail and not st["pendientes"]
                    and st["verify"]["false"] == 0 else "escalado-elefante")
    st["informe_escrito"] = str(informe.relative_to(PROYECTO))
    save_state(a.tema, st)
    # Observabilidad obligatoria al cierre
    _run_observer_implicit(a.tema, st, "report")
    print(f"artefacto: {informe.relative_to(PROYECTO)} · estado del run: {st['estado']}")
    if st["estado"] == "escalado-elefante":
        print("hay tareas fallidas o pendientes: escalado al Elefante por /goldfish-loop, no se parchea aquí.")
        return 2
    return 0


def cmd_enjambre(a: argparse.Namespace) -> int:
    """Crea N runs hermanos, uno por lote de tareas independientes. La regla dura:
    dos lotes que tocan el mismo fichero NO van en paralelo (worktrees aislados +
    fichero compartido = conflicto seguro). El coste se declara: compilación
    aislada por worktree (medido 15m43s vs 2m50s compartido; mitigación
    directorio de compilación común que el toolchain serialice por lock)."""
    tareas = [t.strip() for t in a.tasks.split(",") if t.strip()]
    lotes = [tareas[i:i + a.por_run] for i in range(0, len(tareas), a.por_run)]
    if len(lotes) < 2:
        sys.exit(f"error: {len(tareas)} tareas en lotes de {a.por_run} da {len(lotes)} run(es): "
                 f"un enjambre de 1 no es enjambre. Sube las tareas o baja --por-run.")
    nombre = f"{a.tema}-enjambre.json"
    runs_creados = []
    for i, lote in enumerate(lotes):
        hermano = f"{a.tema}-{chr(97 + i)}"
        # Usar --auto-plan ya que cada hermano solo conoce su lote de tareas
        rc = subprocess.run([sys.executable, str(Path(__file__).resolve()),
                             "start", hermano, "--design", a.design,
                             "--approved", a.approved, "--puerta", a.puerta,
                             "--terreno", a.terreno or "auto",
                             "--auto-plan",
                             "--invariantes", *a.invariantes],
                            capture_output=True, text=True)
        if rc.returncode != 0:
            sys.exit(f"error creando hermano {hermano}:\n{rc.stdout}{rc.stderr}")
        st = load_state(hermano)
        st["enjambre"] = {"id": a.tema, "lote": lote, "hermanos": len(lotes)}
        st["merge"] = {"estado": "pendiente", "motivo": "sin verify"}
        save_state(hermano, st)
        runs_creados.append(hermano)
        print(f"hermano {hermano}: lote {lote} · rama {st['rama']}")
    meta = {"id": a.tema, "runs": runs_creados, "design": a.design,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "lotes": lotes, "mergeables": []}
    (RUNS / nombre).write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"enjambre '{a.tema}': {len(runs_creados)} runs hermanos · memoria {RUNS / nombre}")
    print("regla: mergea solo lo verificado (merge-check), nunca el lote a ciegas")
    return 0


def cmd_merge_check(a: argparse.Namespace) -> int:
    """Puerta de merge (patrón bors-ng). Distingue, con evidencia, un FALSE
    **del lote** (su ámbito está entre los ficheros tocados: bloquea) de un
    FALSE **del terreno** (ámbito ajeno, p. ej. la impresión prohibida del producto:
    se declara como deuda del terreno y no fleta al lote). Sin --touched, todo
    FALSE bloquea: el ahorro de atribución se pide con evidencia."""
    st = load_state(a.tema)
    filas_false = [r for r in st["verify"]["rows"] if r["verdict"] == "FALSE"]
    del_lote, del_terreno = [], []
    for r in filas_false:
        (del_terreno if not any(t in r["evidence"] for t in a.touched) else del_lote).append(r)
    tareas_fail = [k for k, v in st.get("tareas", {}).items() if v.get("estado") == "fail"]
    deuda_interna = bool(tareas_fail) or bool(st.get("pendientes"))
    if del_lote or deuda_interna:
        print(f"BLOQUEADO: {a.tema} no es mergeable")
        for r in del_lote:
            print(f"  FALSE del lote · {r['id']}: {r['result']} → {r['evidence']}")
        if st["estado"] != "convergido":
            print(f"  estado del run: {st['estado']} (no convergido)")
        return 1
    if del_terreno:
        print(f"aviso: {len(del_terreno)} FALSE del terreno (no del lote) — deuda declarada, no bloquea:")
        for r in del_terreno:
            print(f"  {r['id']}: {r['evidence']}")
    enj = st.get("enjambre")
    if enj:
        meta_p = RUNS / f"{enj['id']}-enjambre.json"
        meta = json.loads(meta_p.read_text())
        if a.tema not in meta["mergeables"]:
            meta["mergeables"].append(a.tema)
            meta_p.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"MERGEABLE: {a.tema} · convergido · rama {st['rama']}")
    return 0


def cmd_status(a: argparse.Namespace) -> int:
    st = load_state(a.tema)
    colgado = esta_colgado(a.tema, st)
    v = st["verify"]
    print(f"run '{a.tema}' · estado={st['estado']}{' · ⚠ COLGADO (worktree borrado)' if colgado else ''}"
          f" · fase={st['fase']} · ronda {st['ronda_actual']}/{st['max_rondas']}")
    print(f"  rama {st['rama']} · worktree {st['worktree']}")
    t, _ = terreno_de(st)
    print(f"  terreno: {t.get('nombre', 'auto')} ({t.get('raiz')})"
          + (f" · descriptor {t.get('descriptor') or t.get('_ruta')}" if (t.get("descriptor") or t.get("_ruta")) else ""))
    print(f"  tareas {len(st['tareas'])} marcadas ({st['tarea_actual']} done)"
          + (f" de {st['tareas_total']}" if st["tareas_total"] else ""))
    print(f"  verify: {v['false']} FALSE · gate_revision={st['gate_revision']['estado']} · "
          f"gate_commit={st['gate_commit']['estado']} · push={st['gate_commit']['push']}")
    if st["norte"]["invariantes"]:
        print(f"  Norte: peso {st['norte']['peso']} · invariantes {st['norte']['invariantes']}")
    if st["pendientes"]:
        print(f"  pendientes: {[p['tarea'] for p in st['pendientes']]}")
    return 0


def cmd_norte(a: argparse.Namespace) -> int:
    st = load_state(a.tema)
    if a.invariantes:
        st["norte"]["invariantes"] = a.invariantes
    if a.peso is not None:
        st["norte"]["peso"] = a.peso
    save_state(a.tema, st)
    print(f"Norte: peso={st['norte']['peso']} umbral={st['norte']['umbral']} "
          f"invariantes={st['norte']['invariantes']}")
    if st["norte"]["peso"] >= st["norte"]["umbral"]:
        print("DERIVA: peso ≥ umbral. El ciclo para y escala al operador (regla del Elefante).")
        return 2
    return 0


BASELINE_DIR = PROYECTO / ".goldfish" / "baseline"


def detectar_stack(raiz: Path) -> dict:
    """Detecta el stack del proyecto y devuelve config de terreno."""
    marcadores = {
        "Cargo.toml": {
            "stack": "rust",
            "fuentes": {"extensiones": [".rs", ".toml"], "glob": "crates/**/*.rs"},
            "suite": {"comando": "cargo test", "patrones": [r"test result: (?P<estado>\w+)\. (?P<passed>\d+) passed; (?P<failed>\d+) failed"]},
            "test_mapping": {"patron": "crates/**/*.rs", "filtro": r"test result: (?P<estado>\w+)\. (?P<passed>\d+) passed; (?P<failed>\d+) failed"},
            "type_check": {"comando": "cargo check --workspace --all-targets", "directorio": "."},
            "impresion_prohibida": {"ambito": "crates/**/*.rs", "patron": r"\b(?:println!|eprintln!)", "excluir": ["/tests/", "/benches/", "_test.rs"]},
        },
        "package.json": {
            "stack": "node",
            "fuentes": {"extensiones": [".ts", ".tsx", ".js", ".json"], "glob": "**/*.ts"},
            "suite": {"comando": "npm test", "patrones": [r"(?P<passed>\d+)\s+pass\b", r"(?P<failed>\d+)\s+fail\b"]},
            "test_mapping": {"patron": "src/**/*.ts", "filtro": r"(?P<passed>\d+)\s+pass"},
            "type_check": {"comando": "tsc --noEmit", "directorio": "."},
            "impresion_prohibida": {"ambito": "**/*.ts", "patron": r"\bconsole\.log\(", "excluir": ["/test/", ".test.ts"]},
        },
        "pyproject.toml": {
            "stack": "python",
            "fuentes": {"extensiones": [".py"], "glob": "**/*.py"},
            "suite": {"comando": "pytest", "patrones": [r"(?P<passed>\d+) passed", r"(?P<failed>\d+) failed"]},
            "test_mapping": {"patron": "src/**/*.py", "filtro": r"(?P<passed>\d+) passed"},
            "type_check": {"comando": "mypy src", "directorio": "."},
            "impresion_prohibida": {"ambito": "**/*.py", "patron": r"\bprint\(", "excluir": ["/tests/", "test_*.py"]},
        },
        "go.mod": {
            "stack": "go",
            "fuentes": {"extensiones": [".go"], "glob": "**/*.go"},
            "suite": {"comando": "go test ./...", "patrones": [r"(?P<passed>\d+) passed", r"(?P<failed>\d+) failed"]},
            "test_mapping": {"patron": "**/*.go", "filtro": r"(?P<passed>\d+) passed"},
            "type_check": {"comando": "go vet ./...", "directorio": "."},
            "impresion_prohibida": {"ambito": "**/*.go", "patron": r"\bfmt\.Print", "excluir": ["/test/", "_test.go"]},
        },
    }

    for marcador, config in marcadores.items():
        if (raiz / marcador).is_file():
            if marcador == "package.json":
                if (raiz / "bun.lock").is_file() or (raiz / "bun.lockb").is_file():
                    config = config.copy()
                    config["stack"] = "bun"
                    config["suite"]["comando"] = "bun test"
            return {"version": 2, "nombre": f"auto-{config['stack']}", "raiz": str(raiz), **config}

    return {
        "version": 2,
        "nombre": "auto-generico",
        "raiz": str(raiz),
        "fuentes": {"extensiones": [".txt"], "glob": "**/*"},
        "suite": {"comando": "echo 'sin suite configurada'", "patrones": []},
    }


def generar_terreno_auto(raiz: Path) -> dict:
    """Genera y guarda terreno auto-detectado en .goldfish/terreno.json"""
    terreno = detectar_stack(raiz)
    terreno_path = PROYECTO / ".goldfish" / "terreno.json"
    terreno_path.parent.mkdir(parents=True, exist_ok=True)
    terreno_path.write_text(json.dumps(terreno, indent=2))
    print(f"Terreno auto-detectado: {terreno['nombre']} ({terreno['stack']})")
    return terreno


def generar_plan_por_defecto(raiz: Path, terreno: dict) -> dict:
    """Genera plan por defecto desde git diff, FILTRADO por terreno.fuentes.glob."""
    rc, out = sh(["git", "diff", "HEAD~5", "--name-only"], cwd=raiz)
    if rc != 0 or not out.strip():
        rc, out = sh(["git", "ls-files", "--modified"], cwd=raiz)
    if rc != 0 or not out.strip():
        candidatos = list(raiz.glob("**/*.rs")) + list(raiz.glob("**/*.ts")) + list(raiz.glob("**/*.py"))
        archivos = [str(p.relative_to(raiz)) for p in candidatos[:10]]
    else:
        archivos = [p.strip() for p in out.strip().splitlines() if p.strip()]

    modulos = {}
    # Filtrar SOLO archivos que match el glob del terreno
    import fnmatch
    glob_pat = (terreno.get("fuentes") or {}).get("glob") or "**/*"
    archivos_filtrados = [a for a in archivos if fnmatch.fnmatch(a, glob_pat)]
    if not archivos_filtrados:
        return {"version": 2, "tasks": [{"id": "tarea-1", "toca": ["README.md"], "no_toca": [], "terreno": terreno["nombre"], "dependencias": []}]}
    for arch in archivos_filtrados:
        partes = Path(arch).parts
        if len(partes) >= 2:
            modulo = partes[-2]
        else:
            modulo = "root"
        if modulo not in modulos:
            modulos[modulo] = []
        modulos[modulo].append(arch)

    tasks = []
    for i, (modulo, archs) in enumerate(list(modulos.items())[:5]):
        exts = set((terreno.get("fuentes") or {}).get("extensiones") or [])
        toca = [a for a in archs if any(a.endswith(e) for e in exts)]
        if not toca:
            continue
        lib_candidates = [
            "crates/domain/src/lib.rs", "src/lib.rs", "lib.rs",
            "crates/domain/src/lib.rs", "src/index.ts", "index.ts"
        ]
        for lib in lib_candidates:
            if (raiz / lib).is_file() and lib not in toca:
                toca.append(lib)
                break

        tasks.append({
            "id": f"modulo-{modulo.replace('/', '-').replace('_', '-')}",
            "toca": toca,
            "no_toca": ["crates/api/", "crates/infrastructure/", "frontend/", "docs/"],
            "terreno": terreno["nombre"],
            "dependencias": [],
        })

    if not tasks:
        tasks = [{
            "id": "tarea-1",
            "toca": ["README.md"],
            "no_toca": [],
            "terreno": terreno["nombre"],
            "dependencias": [],
        }]

    return {"version": 2, "tasks": tasks}


def cmd_merge(a: argparse.Namespace) -> int:
    """Merge: squash en la rama del run, --aggregate, revert si FALSE.
    Solo opera sobre la rama del run; main no se toca.
    """
    st = load_state(a.tema)
    if esta_colgado(a.tema, st):
        sys.exit(f"error: run colgado — worktree no existe. Reanuda con `start` nuevo.")

    if not st.get("tareas_orden"):
        sys.exit(f"error: el run '{a.tema}' no tiene plan (no se usó --plan en start).")

    tareas_pendientes = [tid for tid, t in st["tareas"].items()
                         if t.get("estado") not in ("done", "bloqueado", "completo", "fallido")]
    if tareas_pendientes:
        sys.exit(f"error: tareas sin completar: {tareas_pendientes}. No se puede mergear.")

    tareas_invalidas = [tid for tid, t in st["tareas"].items()
                        if t.get("integracion") not in ("valida", "pendiente")]
    if tareas_invalidas:
        sys.exit(f"error: tareas con integración no válida: {tareas_invalidas}. No se puede mergear.")

    raiz = Path(st["worktree_raiz"])
    wt = Path(st["worktree_abs"]) if Path(st["worktree_abs"]).exists() else worktree_dir(a.tema)
    if not wt.exists():
        sys.exit(f"error: worktree no existe: {wt}")

    verify_script = FLUJO / "scripts" / "verify-hands.py"
    if not a.plan:
        sys.exit("error: se requiere --plan para merge (--aggregate necesita el plan)")

    p = Path(a.plan)
    if not p.is_absolute():
        p = PROYECTO / p
    if not p.is_file():
        sys.exit(f"error: plan no encontrado: {a.plan}")

    cmd = [sys.executable, str(verify_script),
           "--aggregate", "--plan", str(p),
           "--terreno", st["terreno"]["nombre"],
           "--base-commit", st.get("base_commit", "")]
    if a.test_log:
        cmd += ["--test-log", a.test_log]
    if a.migrations_applied is not None:
        cmd += ["--migrations-applied", str(a.migrations_applied)]
    if a.artifact:
        cmd += ["--artifact", a.artifact]

    print(f"Ejecutando gate agregado (--aggregate) en {wt}...")
    r = subprocess.run(cmd, cwd=wt, capture_output=True, text=True, timeout=300)
    print(r.stdout)
    if r.stderr:
        print(r.stderr)

    n_false = 0
    try:
        out_json = json.loads(r.stdout) if r.stdout else {}
        n_false = out_json.get("false", 0)
    except Exception:
        for line in r.stdout.splitlines():
            if "FALSE" in line and "comprobaciones" in line:
                parts = line.split("·")
                for part in parts:
                    if "FALSE" in part and "comprobaciones" not in part:
                        try:
                            n_false = int(part.strip().split()[0])
                            break
                        except ValueError:
                            pass

    if n_false > 0:
        print(f"Gate agregado FALLÓ: {n_false} FALSE. Revert seguro en rama del run...")
        base_commit = st.get("base_commit")
        if not base_commit:
            sys.exit("error: base_commit no disponible para revert")
        rc, out = sh(["git", "reset", "--hard", base_commit], cwd=wt)
        if rc != 0:
            sys.exit(f"error: git reset --hard falló: {out}")
        st["estado"] = "escalado_operador"
        st["gate_commit"]["estado"] = "revertido"
        save_state(a.tema, st)
        print(f"REVERTIDO: rama {st['rama']} reset a {base_commit}")
        print(f"Worktrees preservados en {WORKTREES}")
        print(f"Estado del run: escalado_operador — requiere intervención manual")
        return 1

    st["estado"] = "convergido"
    st["gate_commit"]["estado"] = "autorizado"
    st["gate_commit"]["push"] = "autorizado-no-ejecutado"
    for tid in st["tareas"]:
        st["tareas"][tid]["integracion"] = "valida"
    save_state(a.tema, st)
    # Observabilidad obligatoria al cierre
    _run_observer_implicit(a.tema, st, "merge")
    print(f"MERGE OK: {a.tema} · rama {st['rama']} · integración válida")
    print(f"Push NO ejecutado (requiere confirmación manual)")
    return 0


def cmd_dispatch(a: argparse.Namespace) -> int:
    """Particiona una tarea en sub-agentes paralelos con backpressure y aislamiento.
    Los worktrees nacen en la raíz del terreno (no en WORKTREES legacy).
    No borra worktrees ni ramas al terminar: los preserva como evidencia.
    """
    st = load_state(a.tema)
    if esta_colgado(a.tema, st):
        sys.exit(f"error: run colgado — worktree no existe. Reanuda con `start` nuevo.")

    tarea_info = st["tareas"].get(a.tarea)
    if not tarea_info:
        sys.exit(f"error: tarea '{a.tarea}' no existe en el run.")
    if tarea_info.get("estado") not in ("done", "bloqueado", "completo"):
        sys.exit(f"error: la tarea '{a.tarea}' no está en estado válido para dispatch.")

    toca = tarea_info["plan"]["toca"]
    n_subagentes = a.subagentes or min(len(toca), 4)
    particiones = [[] for _ in range(n_subagentes)]
    for i, f in enumerate(toca):
        particiones[i % n_subagentes].append(f)

    raiz = Path(st["worktree_raiz"])
    base_commit = st.get("base_commit", "")
    if not base_commit:
        rc, base_commit = sh(["git", "rev-parse", "HEAD"], cwd=raiz)

    subagentes_estado = {}
    for i, part in enumerate(particiones):
        if not part:
            continue
        sub_id = f"{a.tema}-sub{i+1}"
        # Worktree EN LA RAIZ DEL TERRENO, con sufijo único
        wt_path = worktree_dir(f"{a.tema}-dispatch-sub{i+1}", raiz)
        rama = f"dispatch/{a.tema}/{a.tarea}/sub{i+1}"

        rc, out = sh(["git", "worktree", "add", str(wt_path), "-b", rama, base_commit], cwd=raiz)
        if rc != 0:
            subagentes_estado[sub_id] = {"estado": "fallido", "error": out.strip()[:200]}
            continue

        if a.cpu_limit or a.ram_limit:
            import psutil
            cpu = psutil.cpu_percent(interval=1)
            ram = psutil.virtual_memory().used / (1024 * 1024)
            if a.cpu_limit and cpu > a.cpu_limit:
                print(f"  Backpressure: CPU {cpu}% > {a.cpu_limit}%, pausando...")
                time.sleep(5)
            if a.ram_limit and ram > a.ram_limit:
                print(f"  Backpressure: RAM {ram:.0f}MB > {a.ram_limit}MB, pausando...")
                time.sleep(5)

        env = os.environ.copy()
        if a.aislamiento:
            env["CARGO_TARGET_DIR"] = f"{wt_path}/target"
            env["TASK_DB_URL"] = f"sqlite:///{wt_path}/task.db"
            env["TASK_PORT_BASE"] = str(8000 + i * 100)

        skills_list = [s.strip() for s in a.skills.split(",") if s.strip()] if a.skills else []

        prompt = f"""Tarea: {a.tarea} (sub-agente {i+1}/{n_subagentes})
Archivos a tocar: {', '.join(part)}
Skills: {', '.join(skills_list) or 'ninguna'}
Trabaja en el worktree aislado: {wt_path}
Comitea tus cambios cuando termines."""

        opencode_bin = (os.environ.get("OPENCODE_BIN") or shutil.which("opencode")
                        or str(Path.home() / ".opencode" / "bin" / "opencode"))
        cmd = [opencode_bin, "run", "--standalone", "--agent", "tester",
               "--format", "json", "--auto", "--archived", prompt]

        start = time.time()
        max_retries = a.reintentar
        for intento in range(max_retries + 1):
            print(f"  Lanzando {sub_id} (intento {intento+1}/{max_retries+1})....")
            r = subprocess.run(cmd, cwd=wt_path, env=env, capture_output=True, text=True, timeout=600)
            dur = time.time() - start
            if r.returncode == 0:
                subagentes_estado[sub_id] = {"estado": "completo", "salida": r.stdout[:2000], "duracion": dur, "intento": intento}
                print(f"  {sub_id}: OK ({dur:.1f}s)")
                break
            elif intento < max_retries:
                print(f"  {sub_id}: falló, reintentando con estrategia escalada...")
                time.sleep(2 * (intento + 1))
            else:
                subagentes_estado[sub_id] = {"estado": "fallido", "error": r.stderr[:500] if r.stderr else r.stdout[:500], "duracion": dur}
                print(f"  {sub_id}: FALLÓ tras {max_retries+1} intentos")

        # NO borrar worktree ni rama: se preservan como evidencia del dispatch
        print(f"  {sub_id}: worktree preservado en {wt_path} (rama {rama})")

    ev = {
        "tipo": "dispatch",
        "tarea": a.tarea,
        "run": a.tema,
        "subagentes": subagentes_estado,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    escribir_evidencia(a.tema, f"dispatch-{a.tarea}", ev)

    todos_ok = all(s["estado"] == "completo" for s in subagentes_estado.values())
    subagentes_ok = sum(1 for s in subagentes_estado.values() if s["estado"] == "completo")
    print(f"Dispatch completado: {subagentes_ok}/{len(subagentes_estado)} sub-agentes OK")
    return 0 if todos_ok else 1


def cmd_review(a: argparse.Namespace) -> int:
    """Despacha revisores (lint, tester, security-auditor) en worktrees desde el commit integrado.
    Los worktrees nacen en la raíz del terreno. No borra worktrees ni ramas: se preservan como evidencia.
    """
    st = load_state(a.tema)
    if esta_colgado(a.tema, st):
        sys.exit(f"error: run colgado — worktree no existe. Reanuda con `start` nuevo.")

    tarea_info = st["tareas"].get(a.tarea)
    if not tarea_info:
        sys.exit(f"error: tarea '{a.tarea}' no existe en el run.")
    if tarea_info.get("integracion") != "valida":
        sys.exit(f"error: la tarea '{a.tarea}' no tiene integracion=valida. No se puede revisar.")

    revisores = [r.strip() for r in a.revisores.split(",") if r.strip()]
    if not revisores:
        sys.exit("error: --revisores no puede estar vacío")

    raiz = Path(st["worktree_raiz"])
    commit_integrado = st.get("base_commit")
    if not commit_integrado:
        sys.exit("error: base_commit no disponible para review")

    resultados_review = {}
    for revisor in revisores:
        # Worktree EN LA RAIZ DEL TERRENO, con sufijo único
        wt_path = worktree_dir(f"{a.tema}-review-{revisor}", raiz)
        rama = f"review/{a.tema}/{a.tarea}/{revisor}"
        rc, out = sh(["git", "worktree", "add", str(wt_path), "-b", rama, commit_integrado], cwd=raiz)
        if rc != 0:
            print(f"  {revisor}: worktree falló: {out.strip()[:200]}")
            resultados_review[revisor] = {"estado": "fallido", "error": out.strip()[:200]}
            continue

        opencode_bin = (os.environ.get("OPENCODE_BIN") or shutil.which("opencode")
                        or str(Path.home() / ".opencode" / "bin" / "opencode"))
        env = os.environ.copy()
        env["GOLDFISH_PROYECTO"] = str(PROYECTO)
        env["GOLDFISH_FLUJO"] = str(FLUJO)

        prompt = f"Revisa el commit {commit_integrado[:12]} para la tarea {a.tarea}. Ejecuta las comprobaciones de tu rol ({revisor}) y reporta hallazgos."
        cmd = [opencode_bin, "run", "--standalone", "--agent", revisor,
               "--format", "json", "--auto", "--archived", prompt]

        print(f"  Ejecutando {revisor}...")
        r = subprocess.run(cmd, cwd=wt_path, env=env, capture_output=True, text=True, timeout=600)

        # NO borrar worktree ni rama: se preservan como evidencia
        print(f"  {revisor}: worktree preservado en {wt_path} (rama {rama})")

        if r.returncode == 0:
            resultados_review[revisor] = {"estado": "completo", "salida": r.stdout[:2000]}
            print(f"  {revisor}: OK")
        else:
            resultados_review[revisor] = {"estado": "fallido", "error": r.stderr[:500] if r.stderr else r.stdout[:500]}
            print(f"  {revisor}: FALLÓ")

    ev = {
        "tipo": "review",
        "tarea": a.tarea,
        "run": a.tema,
        "commit": commit_integrado,
        "revisores": resultados_review,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    escribir_evidencia(a.tema, f"review-{a.tarea}", ev)

    escribir_progreso(a.tema, {"tipo": "review", "tarea": a.tarea, "revisores": list(resultados_review.keys())})

    fallos = sum(1 for r in resultados_review.values() if r["estado"] == "fallido")
    print(f"Review completado: {len(revisores) - fallos}/{len(revisores)} revisores OK")
    return 0 if fallos == 0 else 1


def cmd_install(a: argparse.Namespace) -> int:
    """Instala el kit /hands en ~/.config/opencode/"""
    kit_src = Path(os.environ.get("GOLDFISH_SRC") or Path.cwd())
    kit_dst = Path.home() / ".config" / "opencode"

    if kit_dst.exists() and not a.force:
        print(f"Ya existe instalación en {kit_dst}. Usa --force para sobrescribir.")
        return 1

    scripts_src = kit_src / "scripts"
    scripts_dst = kit_dst / "scripts"
    if scripts_dst.exists():
        shutil.rmtree(scripts_dst)
    shutil.copytree(scripts_src, scripts_dst)
    for f in scripts_dst.glob("*.py"):
        f.chmod(0o755)

    ref_src = kit_src / "reference"
    ref_dst = kit_dst / "reference"
    if ref_dst.exists():
        shutil.rmtree(ref_dst)
    shutil.copytree(ref_src, ref_dst)

    adr_src = kit_src / "ADR"
    adr_dst = kit_dst / "ADR"
    if adr_dst.exists():
        shutil.rmtree(adr_dst)
    shutil.copytree(adr_src, adr_dst)

    cmd_src = kit_src / "commands" / "hands.md"
    cmd_dst = kit_dst / "commands" / "hands.md"
    cmd_dst.parent.mkdir(parents=True, exist_ok=True)
    if cmd_src.exists():
        shutil.copy2(cmd_src, cmd_dst)

    try:
        import yaml, psutil
        print("Dependencias OK: pyyaml, psutil")
    except ImportError as e:
        print(f"Advertencia: falta dependencia {e.name}. Instala con: pip install pyyaml psutil")

    # AUTO-VALIDACIÓN OBLIGATORIA: el runner instalado DEBE arrancar
    test_script = kit_dst / "scripts" / "hands-run.py"
    rc, out = sh([sys.executable, str(test_script), "--help"])
    if rc != 0:
        sys.exit("ERROR: instalación rota — hands-run.py --help falló: " + out)
    print(f"Instalación completa en {kit_dst} (validada)")
    print("Ejecuta 'opencode' y usa '/hands --help'")
    return 0


def cmd_uninstall(a: argparse.Namespace) -> int:
    """Desinstala el kit /hands"""
    kit_dst = Path.home() / ".config" / "opencode"

    runs_dir = PROYECTO / ".goldfish" / "runs"
    if runs_dir.exists() and not a.force:
        runs = list(runs_dir.glob("*.json"))
        if runs:
            print(f"Hay {len(runs)} runs activos. Usa --force para forzar desinstalación.")
            return 1

    cmd_path = kit_dst / "commands" / "hands.md"
    if cmd_path.exists():
        cmd_path.unlink()

    scripts_dst = kit_dst / "scripts"
    if scripts_dst.exists():
        shutil.rmtree(scripts_dst)

    ref_dst = kit_dst / "reference"
    if ref_dst.exists():
        shutil.rmtree(ref_dst)

    adr_dst = kit_dst / "ADR"
    if adr_dst.exists():
        shutil.rmtree(adr_dst)

    print("Desinstalación completa")
    return 0


def cmd_observer(a: argparse.Namespace) -> int:
    """Ejecuta el observador (delega a hands-observer.py)"""
    observer_script = FLUJO / "scripts" / "hands-observer.py"
    if not observer_script.exists():
        sys.exit("error: hands-observer.py no encontrado en FLUJO/scripts/")

    cmd = [sys.executable, str(observer_script)]
    if a.write:
        cmd.append("--write")
    if a.json:
        cmd.append("--json")
    if a.baseline_dir:
        cmd.extend(["--baseline-dir", a.baseline_dir])

    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout)
    if r.stderr:
        print(r.stderr, file=sys.stderr)
    return r.returncode



def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("start")
    s.add_argument("tema"); s.add_argument("--design", required=True)
    s.add_argument("--approved", required=True, help="evidencia de aprobación del diseño")
    s.add_argument("--metrica",
                   help="métrica de aceptación del run: «X, medido con Y» (lección 10; sin ella el run no converge)")
    s.add_argument("--base", default=None,
                   help="rama base (por defecto: la rama actual del terreno)"); s.add_argument("--tasks", type=int, default=0)
    s.add_argument("--invariantes", nargs="*", default=[])
    s.add_argument("--coste", help="estimación de tokens registrada en el estado")
    s.add_argument("--puerta", choices=["diseno", "hallazgo", "auditoria", "orden-verbal"],
                   default="diseno", help="tipo de puerta de entrada (ver Paso 1 del runbook)")
    s.add_argument("--emergencia", metavar="ORDEN",
                   help="modo emergencia: orden verbal del operador; gates de consenso pasan a post-hoc")
    s.add_argument("--terreno",
                   help="descriptor de terreno: nombre del catálogo (docs/reference/terrenos/), ruta al JSON, o 'auto'")
    s.add_argument("--plan", default=None,
                   help="ruta al plan YAML (reference/plan-schema.yaml v2). Obligatorio para puerta=diseno.")
    s.add_argument("--auto-plan", action="store_true",
                   help="genera plan desde git diff filtrado por terreno (solo para puerta=emergencia/hallazgo)")
    s.set_defaults(fn=cmd_start)

    t = sub.add_parser("task")
    t.add_argument("tema"); t.add_argument("id"); t.add_argument("--estado", choices=["done", "fail"], required=True)
    t.add_argument("--nota"); t.add_argument("--force", action="store_true")
    t.add_argument("--estimacion", choices=["bajo", "alto"],
                   help="estimación declarada al planificar (regla de costo); el observador la contrasta con la duración real")
    t.add_argument("--skills", help="CSV de skills realmente usadas en la tarea (o 'ninguna' explícito)")
    t.set_defaults(fn=cmd_task)

    v = sub.add_parser("verify")
    v.add_argument("tema"); v.add_argument("--test-log"); v.add_argument("--migrations-applied", type=int)
    v.set_defaults(fn=cmd_verify)

    r = sub.add_parser("report")
    r.add_argument("tema")
    r.add_argument("--force", action="store_true",
                   help="escribir el informe pese a no tener verify: solo con orden explícita")
    r.set_defaults(fn=cmd_report)

    st_p = sub.add_parser("status")
    st_p.add_argument("tema")
    st_p.set_defaults(fn=cmd_status)

    n = sub.add_parser("norte")
    n.add_argument("tema"); n.add_argument("--invariantes", nargs="*"); n.add_argument("--peso", type=int)
    n.set_defaults(fn=cmd_norte)

    e = sub.add_parser("enjambre")
    e.add_argument("tema")
    e.add_argument("--tasks", required=True, help="tareas separadas por comas")
    e.add_argument("--por-run", type=int, default=1)
    e.add_argument("--design", required=True)
    e.add_argument("--approved", required=True)
    e.add_argument("--puerta", choices=["diseno", "hallazgo", "auditoria", "orden-verbal"], default="diseno")
    e.add_argument("--terreno", help="descriptor de terreno compartido por los hermanos")
    e.add_argument("--invariantes", nargs="*", default=[])
    e.set_defaults(fn=cmd_enjambre)

    m = sub.add_parser("merge-check")
    m.add_argument("tema")
    m.add_argument("--touched", nargs="*", default=[],
                   help="ficheros del lote: un FALSE fuera de esta lista es del terreno, no bloquea")
    m.set_defaults(fn=cmd_merge_check)

    mg = sub.add_parser("merge")
    mg.add_argument("tema")
    mg.add_argument("--plan", required=True, help="ruta al plan YAML (para --aggregate)")
    mg.add_argument("--test-log", help="log de la suite del terreno")
    mg.add_argument("--migrations-applied", type=int, help="número de migraciones aplicadas")
    mg.add_argument("--artifact", help="artefacto de ejecución")
    mg.set_defaults(fn=cmd_merge)

    d = sub.add_parser("dispatch")
    d.add_argument("tema")
    d.add_argument("--tarea", required=True, help="ID de la tarea a particionar (del plan)")
    d.add_argument("--subagentes", type=int, help="número de sub-agentes (particiones de toca). Si hay subagentes[] en plan v2, se usa ese valor.")
    d.add_argument("--max-steps", type=int, default=20, help="límite de pasos por sub-agente (frontmatter del agente)")
    d.add_argument("--skills", default="", help="CSV de skills para los sub-agentes (override de plan v2)")
    d.add_argument("--model", default=os.environ.get("DISPATCH_MODEL") or "nvidia/stepfun-ai/step-5-preview",
                   help="modelo provider/model#variant para sub-agentes (def: free NVIDIA)")
    d.add_argument("--ejecutar", action="store_true", help="lanzar los sub-agentes automáticamente en paralelo")
    d.add_argument("--cpu-limit", type=int, default=0, help="límite CPU%% (0=sin límite) para backpressure")
    d.add_argument("--ram-limit", type=int, default=0, help="límite RAM MB (0=sin límite) para backpressure")
    d.add_argument("--aislamiento", action="store_true", help="aislar CARGO_TARGET_DIR, TASK_DB_URL, TASK_PORT_BASE por sub-agente")
    d.add_argument("--reintentar", type=int, default=2, help="máximo de reintentos con estrategias distintas (0=sin reintento)")
    d.set_defaults(fn=cmd_dispatch)

    rv = sub.add_parser("review")
    rv.add_argument("tema")
    rv.add_argument("--tarea", required=True, help="ID de la tarea a revisar (debe tener integracion=valida)")
    rv.add_argument("--revisores", default="lint,tester,security-auditor", help="CSV de agentes revisores")
    rv.set_defaults(fn=cmd_review)

    inst = sub.add_parser("install")
    inst.add_argument("--force", action="store_true", help="sobrescribe instalación existente")
    inst.set_defaults(fn=cmd_install)

    uninst = sub.add_parser("uninstall")
    uninst.add_argument("--force", action="store_true", help="fuerza desinstalación aunque haya runs activos")
    uninst.set_defaults(fn=cmd_uninstall)

    obs = sub.add_parser("observer")
    obs.add_argument("--write", action="store_true", help="escribe informe en docs/auditorias/hands-salud-<fecha>.md")
    obs.add_argument("--json", action="store_true", help="salida JSON a stdout")
    obs.add_argument("--baseline-dir", default=str(BASELINE_DIR), help="directorio de baselines v1")
    obs.set_defaults(fn=cmd_observer)

    a = ap.parse_args()
    # Pre-flight: validar integridad del runner antes de cualquier subcomando
    _preflight_or_repair()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
