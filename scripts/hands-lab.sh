#!/usr/bin/env bash
# hands-lab.sh — campo de pruebas desechable para hands/goldfish.
#
# REGLA (rules.universales.json · campo-de-pruebas-aislado):
# hands y goldfish NUNCA se prueban en proyectos del operador. Toda prueba
# nace aquí, en un directorio nuevo bajo /tmp, y se borra al terminar.
#
# Uso:
#   scripts/hands-lab.sh node   # sandbox Node
#   scripts/hands-lab.sh rust   # sandbox Rust
#   scripts/hands-lab.sh py     # sandbox Python
#
# Sale 0 si el flujo completo (install → start → task → status) pasa.

set -euo pipefail

STACK="${1:-node}"
LAB_ROOT="${HANDS_LAB_ROOT:-/tmp/hands-lab}"
KIT_SCRIPTS="${HANDS_KIT_SCRIPTS:-$HOME/.config/opencode/scripts}"
RUN="$KIT_SCRIPTS/hands-run.py"
LAB="$LAB_ROOT/$STACK-$(date +%Y%m%d-%H%M%S)"

die() { echo "FALLO: $*" >&2; exit 1; }

[[ -x "$RUN" ]] || die "no existe $RUN (ejecuta: hands-run.py install)"

mkdir -p "$LAB"
cd "$LAB"
git init -q
git config user.email lab@hands
git config user.name lab

case "$STACK" in
  node)
    echo 'console.log("lab")' > index.js
    printf '{"name":"lab","scripts":{"test":"echo ok"}}\n' > package.json
    ;;
  rust)
    mkdir -p crates/domain/src
    echo 'fn main() {}' > crates/domain/src/main.rs
    printf '[package]\nname="lab"\nversion="0.1.0"\nedition="2021"\n' > Cargo.toml
    ;;
  py)
    mkdir -p app
    echo 'print("lab")' > app/main.py
    printf '[project]\nname="lab"\nversion="0.1.0"\n' > pyproject.toml
    ;;
  *) die "stack desconocido: $STACK (node|rust|py)" ;;
esac

git add -A
git commit -qm init
printf '# D\n\n## Norte\nLab %s.\n\n## Detailed Implementation Plan\n\n### t1 — x\nHacer x.\n' "$STACK" > design.md

echo "== lab: $LAB ($STACK) =="

# 1. install se auto-valida: si el runner instalado no arranca, esto falla.
"$RUN" install --force >/dev/null

# 2. start con auto-plan; el worktree debe nacer DENTRO del lab.
"$RUN" start lab --design design.md --approved "campo de pruebas" --terreno auto --auto-plan \
  | grep -q "$LAB/.goldfish/worktrees/lab" || die "worktree fuera del campo de pruebas"
[[ -d "$LAB/.goldfish/worktrees/lab" ]] || die "worktree no creado"

# 3. tarea y estado.
"$RUN" task lab tarea-1 --estado done --nota ok --estimacion bajo | grep -q "done" \
  || die "task no marcó done"
"$RUN" status lab | grep -q "estado=en-curso" || die "status inesperado"

# 4. no debe haber tocado ninguna rama preexistente.
git rev-parse --verify feat/lab >/dev/null || die "rama del run ausente"

echo "OK: flujo completo en $LAB"
echo "borra con: rm -rf $LAB"
