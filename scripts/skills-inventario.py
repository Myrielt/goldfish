#!/usr/bin/env python3
"""skills-inventario.py — inventario de las skills del entorno para el flujo.

El runbook /hands nombraba 5 skills de memoria; el entorno tiene 46. Este
script las lee de disco (fuente real: ~/.config/opencode/skills/*/SKILL.md),
las agrupa por uso en el flujo y escribe docs/reference/skills-flujo.md.

Uso:
    python3 scripts/skills-inventario.py            # escribe el inventario
    python3 scripts/skills-inventario.py --check    # sale 1 si está desactualizado

Medido el 2026-11-14: 46 skills activas. Las archivadas viven aparte, en
~/.config/opencode/skills-library/ (índice en su INDEX.md).
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

SKILLS_DIR = Path.home() / ".config/opencode/skills"
DESTINO = Path(__file__).resolve().parent.parent / "docs/reference/skills-flujo.md"

# Mapa curado: grupo del flujo → skills que le sirven. El generador avisa si
# alguna skill del entorno queda fuera (el hueco se ve, no se esconde).
MAPA: dict[str, list[str]] = {
    "Ejecutar código Rust (crates/)": [
        "tdd-workflow", "rust-patterns", "rust-testing", "hexagonal-architecture",
        "error-handling", "api-design", "backend-patterns", "coding-standards",
    ],
    "Base de datos y migraciones": [
        "database-migrations", "database-master", "postgres-patterns",
    ],
    "Frontend (frontend/)": [
        "react-patterns", "react-testing", "typescript-patterns", "vite-patterns",
        "frontend-a11y", "accessibility", "ui-ux-motion",
        "make-interfaces-feel-better", "frontend-design-direction", "i18n-sync",
    ],
    "Verificación y seguridad": [
        "verification-loop", "change-impact", "benchmark", "e2e-testing",
        "test-collaboration", "production-audit", "security-review", "safety-guard",
    ],
    "Git, releases y operación": [
        "git-workflow", "github-ops", "conventional-commit-review",
        "deployment-patterns", "docker-patterns", "issue-review",
    ],
    "Cerebro: diseño y decisión": [
        "intent-driven-development", "architecture-decision-records",
        "context-and-decisions", "software-architect", "deep-research",
        "documentation-lookup",
    ],
    "Meta-harness (flujo y sus loops)": [
        "continuous-agent-loop", "loop-design-check", "agent-self-evaluation",
        "cost-tracking", "skill-library",
    ],
}


def leer_skills() -> list[tuple[str, str]]:
    """[(id, descripción)] de cada SKILL.md, en orden alfabético."""
    out: list[tuple[str, str]] = []
    for d in sorted(SKILLS_DIR.iterdir()):
        f = d / "SKILL.md"
        if not f.is_file():
            continue
        txt = f.read_text(errors="replace")[:2000]
        m = re.search(r"^description:\s*(.+)$", txt, re.MULTILINE)
        desc = (m.group(1).strip() if m else "(sin descripción)").strip('"').strip("'").rstrip(".")
        out.append((d.name, desc))
    return out


def generar(fecha: str, skills: list[tuple[str, str]]) -> str:
    por_id = dict(skills)
    usadas = {i for v in MAPA.values() for i in v}
    fuera = [i for i, _ in skills if i not in usadas]

    lineas = [
        "# Inventario de skills del flujo",
        "",
        f"**Generado:** {fecha} con `python3 scripts/skills-inventario.py` "
        f"(fuente: `~/.config/opencode/skills/`, {len(skills)} activas).",
        "Las archivadas viven aparte: `~/.config/opencode/skills-library/INDEX.md`.",
        "",
        "Uso en `/hands`: cada tarea declara su skill candidata de esta tabla y la",
        "registra al cerrar (`--skills`, o `ninguna` explícito). El observador audita",
        "la cobertura: un run con tareas y ninguna skill registrada emite hallazgo.",
        "",
        "## Mapa del flujo",
        "",
    ]
    for grupo, ids in MAPA.items():
        lineas.append(f"### {grupo}")
        for i in ids:
            if i in por_id:
                lineas.append(f"- `{i}` — {por_id[i]}")
        lineas.append("")
    if fuera:
        lineas.append("### Sin asignar (revisar si alguna sirve al flujo)")
        for i in fuera:
            lineas.append(f"- `{i}` — {por_id[i]}")
        lineas.append("")
    lineas.append("## Tabla completa")
    lineas.append("")
    lineas.append("| skill | descripción |")
    lineas.append("|---|---|")
    for i, d in skills:
        lineas.append(f"| `{i}` | {d} |")
    lineas.append("")
    return "\n".join(lineas)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="sale 1 si el inventario en disco no coincide")
    a = ap.parse_args()

    skills = leer_skills()
    if not skills:
        print(f"error: no hay skills en {SKILLS_DIR}", file=sys.stderr)
        return 2

    contenido = generar(time.strftime("%Y-%m-%d"), skills)
    if a.check:
        actual = DESTINO.read_text(errors="replace") if DESTINO.exists() else ""
        # compara ignorando la fecha (se regenera cada día): el cuerpo es lo estable
        cuerpo = lambda t: "\n".join(l for l in t.splitlines() if not l.startswith("**Generado:**"))
        if cuerpo(actual) != cuerpo(contenido):
            print("inventario desactualizado: regenera con scripts/skills-inventario.py")
            return 1
        print(f"inventario al día ({len(skills)} skills)")
        return 0

    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(contenido, encoding="utf-8")
    print(f"escrito {DESTINO} ({len(skills)} skills)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
