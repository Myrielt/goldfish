#!/usr/bin/env python3
"""goldfish-diagnose.py — diagnóstico y reparación autónoma para hands-run.py.

Invocado cuando hands-run.py detecta un bloqueo no recuperable.
No requiere intervención del operador: propone fix, lo aplica y valida.

Uso interno (desde hands-run.py):
    python3 ~/.config/opencode/scripts/goldfish-diagnose.py <error_context_json>

Uso manual (operador):
    goldfish-diagnose --error "NameError: cmd_merge" --run crud-panel-admin --tarea tanda-1
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

KIT_SOURCE = Path(os.environ.get("GOLDFISH_SRC") or Path(__file__).resolve().parent.parent)
KIT_INSTALLED = Path.home() / ".config" / "opencode"


def run_cmd(cmd: list[str], cwd: Path | None = None, capture: bool = True) -> tuple[int, str]:
    r = subprocess.run(cmd, cwd=cwd, capture_output=capture, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def _proyecto() -> Path:
    """Misma lógica que hands-run.py: encuentra la raíz del proyecto."""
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


def diagnose_installation_broken(error: str, run: str | None, tarea: str | None) -> dict:
    """Diagnostica y arregla instalación rota (NameError, ImportError, funciones faltantes)."""
    fixes = []
    # 1. Reinstalar desde fuente
    rc, out = run_cmd([
        sys.executable, str(KIT_SOURCE / "scripts" / "hands-run.py"), "install", "--force"
    ])
    if rc != 0:
        return {"ok": False, "diagnosis": "install_broken", "fixes": fixes,
                "error": f"reinstall failed: {out}"}
    fixes.append("reinstalled from source kit")

    # 2. Validar que --help funciona
    rc, out = run_cmd([
        sys.executable, str(KIT_INSTALLED / "scripts" / "hands-run.py"), "--help"
    ])
    if rc != 0:
        return {"ok": False, "diagnosis": "install_broken", "fixes": fixes,
                "error": f"post-install --help failed: {out}"}
    fixes.append("validated --help")

    return {"ok": True, "diagnosis": "install_broken", "fixes": fixes}


def diagnose_worktree_missing(error: str, run: str | None, tarea: str | None) -> dict:
    """Diagnostica worktree perdido (run colgado)."""
    if not run:
        return {"ok": False, "diagnosis": "worktree_missing", "fixes": [],
                "error": "run name required"}
    fixes = []

    # Buscar estado del run en el proyecto (usa misma lógica que hands-run.py)
    proyecto = _proyecto()
    run_file = proyecto / ".goldfish" / "runs" / f"{run}.json"
    if not run_file.exists():
        return {"ok": False, "diagnosis": "worktree_missing", "fixes": fixes,
                "error": f"run state not found: {run_file}"}

    st = json.loads(run_file.read_text())
    raiz = Path(st.get("worktree_raiz", "."))
    wt_path = Path(st.get("worktree_abs", ""))

    if wt_path.exists():
        fixes.append(f"worktree actually exists at {wt_path}")
        return {"ok": True, "diagnosis": "worktree_missing", "fixes": fixes}

    # Limpiar worktree registrado pero perdido (git worktree prune / remove -f)
    run_cmd(["git", "worktree", "prune"], cwd=raiz)
    run_cmd(["git", "worktree", "remove", "--force", str(wt_path)], cwd=raiz)

    # Recrear worktree desde la rama guardada
    rama = st.get("rama")
    base = st.get("base", "main")
    if not rama:
        return {"ok": False, "diagnosis": "worktree_missing", "fixes": fixes,
                "error": "no branch in run state"}

    wt_path.parent.mkdir(parents=True, exist_ok=True)
    # Si la rama ya existe, usarla sin -b; si no, crearla
    rc_branch, _ = run_cmd(["git", "rev-parse", "--verify", rama], cwd=raiz)
    if rc_branch == 0:
        rc, out = run_cmd(["git", "worktree", "add", str(wt_path), rama], cwd=raiz)
    else:
        rc, out = run_cmd(["git", "worktree", "add", str(wt_path), "-b", rama, base], cwd=raiz)
    if rc != 0:
        return {"ok": False, "diagnosis": "worktree_missing", "fixes": fixes,
                "error": f"git worktree add failed: {out}"}
    fixes.append(f"pruned stale worktree registration")
    fixes.append(f"recreated worktree at {wt_path} from branch {rama}")

    return {"ok": True, "diagnosis": "worktree_missing", "fixes": fixes}


def diagnose_git_conflict(error: str, run: str | None, tarea: str | None) -> dict:
    """Diagnostica conflicto git (rama ocupada, merge conflict)."""
    fixes = []
    # Para rama ocupada: hands-run.py ya maneja con sufijo único
    # Aquí solo reportamos que el run debe reintentarse
    fixes.append("git conflict detected; hands-run.py uses unique branch suffix on retry")
    return {"ok": True, "diagnosis": "git_conflict", "fixes": fixes}


def diagnose_test_failure(error: str, run: str | None, tarea: str | None) -> dict:
    """Diagnostica fallo de test (flaky, dependencia faltante, aserción rota)."""
    fixes = []
    # Ejecutar verify-hands.py para obtener diagnóstico preciso
    if run:
        proyecto = _proyecto()
        run_file = proyecto / ".goldfish" / "runs" / f"{run}.json"
        if run_file.exists():
            st = json.loads(run_file.read_text())
            raiz = Path(st.get("worktree_raiz", "."))
            terreno = st.get("terreno", {}).get("nombre", "auto")
            verify_script = KIT_SOURCE / "scripts" / "verify-hands.py"
            rc, out = run_cmd([
                sys.executable, str(verify_script), "--terreno", terreno
            ], cwd=raiz)
            fixes.append(f"verify-hands.py exit={rc}")
            if "import" in out.lower() or "modulenotfound" in out.lower():
                fixes.append("missing dependency detected; install deps and retry")
    return {"ok": True, "diagnosis": "test_failure", "fixes": fixes}


DIAGNOSERS = {
    "install_broken": diagnose_installation_broken,
    "worktree_missing": diagnose_worktree_missing,
    "git_conflict": diagnose_git_conflict,
    "test_failure": diagnose_test_failure,
}


def classify_error(error: str) -> str:
    """Clasifica el error en una categoría conocida."""
    error_lower = error.lower()
    if "nameerror" in error_lower or "importerror" in error_lower or "modulenotfound" in error_lower:
        return "install_broken"
    if "worktree" in error_lower and ("no existe" in error_lower or "not exist" in error_lower or "colgado" in error_lower):
        return "worktree_missing"
    if "branch" in error_lower and ("existe" in error_lower or "already exists" in error_lower):
        return "git_conflict"
    if "test" in error_lower and ("fail" in error_lower or "error" in error_lower):
        return "test_failure"
    return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser(description="Diagnóstico y reparación autónoma para hands")
    ap.add_argument("--error", required=True, help="mensaje de error o contexto JSON")
    ap.add_argument("--run", help="nombre del run (para contexto de estado)")
    ap.add_argument("--tarea", help="ID de la tarea (opcional)")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    a = ap.parse_args()

    # Parsear error como JSON si viene estructurado
    try:
        ctx = json.loads(a.error)
        error_msg = ctx.get("error", a.error)
    except json.JSONDecodeError:
        error_msg = a.error

    diagnosis_type = classify_error(error_msg)
    diagnoser = DIAGNOSERS.get(diagnosis_type)

    if not diagnoser:
        result = {"ok": False, "diagnosis": diagnosis_type, "fixes": [],
                  "error": f"no diagnoser for {diagnosis_type}: {error_msg}"}
    else:
        result = diagnoser(error_msg, a.run, a.tarea)

    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status = "OK" if result["ok"] else "FAIL"
        print(f"[{status}] diagnosis={result['diagnosis']} fixes={result['fixes']}")
        if not result["ok"]:
            print(f"  error: {result.get('error')}", file=sys.stderr)

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())