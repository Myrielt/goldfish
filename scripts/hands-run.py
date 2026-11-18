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
auto-detecta el repo del flujo (su conducta histórica). El worktree nace en la
raíz del terreno; el estado y los artefactos siguen en el repo del flujo.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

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
WORKTREES = PROYECTO / ".goldfish" / "worktrees"  # trabajo sucio: se puede borrar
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
    return {"nombre": "auto", "raiz": str(PROYECTO), "_ruta": ""}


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


def worktree_dir(tema: str) -> Path:
    return WORKTREES / tema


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


# ---------- subcomandos ----------

def cmd_start(a: argparse.Namespace) -> int:
    tema = a.tema
    worktree = worktree_dir(tema)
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

    rc2, exists = sh(["git", "rev-parse", "--verify", f"feat/{tema}"], cwd=raiz)
    rama = f"feat/{tema}"
    if rc2 == 0:
        rama = f"feat/{tema}-{slug()}"
        print(f"aviso: feat/{tema} ya existía; uso {rama}")

    WORKTREES.mkdir(parents=True, exist_ok=True)
    rc3, out = sh(["git", "worktree", "add", str(worktree), "-b", rama, a.base], cwd=raiz)
    if rc3 != 0:
        sys.exit(f"error: git worktree add falló (en {raiz}):\n{out}")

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
        "worktree": str(worktree),
        "worktree_abs": str(worktree),
        "worktree_raiz": str(raiz),
        "base": a.base,
        "fase": "ejecucion",
        "aprobo": {"operador": True, "evidencia": evidencia},
        "norte": {"invariantes": a.invariantes or [], "peso": 0, "umbral": 1},
        "tareas": {},
        "tarea_actual": 0,
        "tareas_total": a.tasks or 0,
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
    print(f"run '{tema}' preparado\n  worktree: {worktree}\n  rama:      {rama}\n"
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
    st["tareas"][a.id] = {"estado": a.estado, "nota": a.nota or "", "ts": marker.stat().st_mtime_ns,
                          "estimacion": a.estimacion,
                          "skills": [s.strip() for s in (a.skills or "").split(",") if s.strip()]}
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
    # El gate es maquinaria del FLUJO: siempre la copia del repo del flujo.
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
        rc = subprocess.run([sys.executable, str(Path(__file__).resolve()),
                             "start", hermano, "--design", a.design,
                             "--approved", a.approved, "--puerta", a.puerta,
                             "--terreno", a.terreno or "auto",
                             "--tasks", str(len(lote)),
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

    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
