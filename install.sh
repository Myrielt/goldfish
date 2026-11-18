#!/usr/bin/env bash
# install.sh — distribuye goldfish + hands desde este kit (fuente única).
#
#   ./install.sh                      instalar/actualizar en la config global
#   ./install.sh doctor               verificar instalado == fuente
#   ./install.sh --uninstall          quitar lo instalado
#   ./install.sh check-project DIR    avisar de copias del flujo dentro de un proyecto
#
# Modelo (medido el 2026-11-18): el flujo NO vive en los proyectos. Todo se
# instala en la configuración global de OpenCode (~/.config/opencode), y los
# proyectos solo guardan su estado (.goldfish/) y su trabajo. Un proyecto con
# copias del motor o de los agentes es deriva: `check-project` las señala.
#
# Destinos (nunca fuentes; nada de ahí se edita a mano):
#   comandos   → ~/.config/opencode/commands/
#   agentes    → ~/.config/opencode/agents/
#   motor      → ~/.config/opencode/scripts/
#   contratos  → ~/.config/opencode/goldfish/
#   catálogo   → ~/.config/opencode/reference/

set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG="${OPENCODE_CONFIG:-${HOME}/.config/opencode}"

COMMANDS=("goldfish" "goldfish-resolve" "goldfish-drift" "goldfish-draft"
          "goldfish-brainstorm" "goldfish-loop" "goldfish-bootstrap"
          "goldfish-verify" "hands")
AGENTS=("goldfish-anticorrupcion" "goldfish-zoom-out" "goldfish-comprehension"
        "goldfish-design-critic" "goldfish-structural" "goldfish-style"
        "goldfish-codebase-details" "goldfish-implementation-readiness"
        "goldfish-inventive-catalyst" "goldfish-synthesizer" "goldfish-skeptic"
        "goldfish-elephant" "lint" "tester" "security-auditor")
SCRIPTS=(hands-run.py hands-observer.py verify-hands.py skills-inventario.py)
TOOL=(verify.py test_verify.py acceptance.sh rules.universales.json)
STANDARDS=(feature-spec.md heilmeier.md implementation-readiness.md
           re-implementation.md zoom-out.md)
CONTRACTS=(plantilla-hallazgo.md voz-operador.md)

hr() { printf '  %-58s %s\n' "$1" "$2"; }
sha() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }

do_install() {
  echo
  echo "  goldfish + hands → $CFG"
  echo "  ────────────────────────────────────────────────────────────────"

  mkdir -p "$CFG/commands" "$CFG/agents" "$CFG/scripts" \
           "$CFG/goldfish/standards" "$CFG/reference/terrenos"

  for c in "${COMMANDS[@]}"; do
    cp "$SRC/commands/$c.md" "$CFG/commands/$c.md"
  done
  hr "instalado" "commands/ (${#COMMANDS[@]} comandos)"

  for a in "${AGENTS[@]}"; do
    cp "$SRC/agents/$a.md" "$CFG/agents/$a.md"
  done
  hr "instalado" "agents/ (${#AGENTS[@]} agentes)"

  for s in "${SCRIPTS[@]}"; do
    cp "$SRC/scripts/$s" "$CFG/scripts/$s"
    chmod +x "$CFG/scripts/$s" 2>/dev/null || true
  done
  hr "instalado" "scripts/ (${#SCRIPTS[@]} piezas del motor)"

  for t in "${TOOL[@]}"; do
    cp "$SRC/$t" "$CFG/goldfish/$t"
    chmod +x "$CFG/goldfish/$t" 2>/dev/null || true
  done
  for s in "${STANDARDS[@]}"; do
    cp "$SRC/standards/$s" "$CFG/goldfish/standards/$s"
  done
  for c in "${CONTRACTS[@]}"; do
    cp "$SRC/goldfish/$c" "$CFG/goldfish/$c"
  done
  hr "instalado" "goldfish/ (herramienta + estándares + contratos)"

  cp "$SRC/reference/terrenos/"* "$CFG/reference/terrenos/" 2>/dev/null || true
  cp "$SRC/reference/skills-flujo.md" "$CFG/reference/skills-flujo.md"
  hr "instalado" "reference/ (catálogo de terrenos + inventario de skills)"

  # Compuerta del harness: el sintetizador lanza las lentes como subagente.
  # Con subagent_depth=1 (el default) falla el despacho. Vive en la config GLOBAL.
  local depth=0
  if [ -f "$CFG/opencode.json" ]; then
    depth=$(python3 -c "
import json
try:
    print((json.load(open('$CFG/opencode.json')).get('experimental') or {}).get('subagent_depth') or 0)
except Exception:
    print(0)" 2>/dev/null || echo 0)
  fi
  echo
  if [ "${depth:-0}" -ge 2 ]; then
    hr "OK" "subagent_depth=$depth en $CFG/opencode.json"
  else
    hr "AVISO" "falta experimental.subagent_depth>=2 en $CFG/opencode.json"
    echo "         Sin él, el sintetizador falla al despachar las lentes."
  fi

  cat <<EOF

  ────────────────────────────────────────────────────────────────
  Instalado. Uso (en cualquier proyecto, sin instalar nada dentro):

    /hands <diseño>                  ejecutar un diseño aprobado
    /goldfish <documento>            revisión en 5 fases + verificación
    /goldfish-verify <documento>     ¿dice la verdad? (gratis, sin terminal)
    /goldfish-drift <directorio>     deriva doc ↔ código en lote
    /goldfish-draft <tema>           redactar una especificación
    /goldfish-resolve <informe>      resolver hallazgos
    /goldfish-brainstorm <idea>      atacar la idea antes de escribirla
    /goldfish-loop <informe>         iterar con rondas supervisadas

  El proyecto solo aporta su trabajo y su estado (.goldfish/). Comprueba que la
  instalación no se ha desviado de la fuente:

    $SRC/install.sh doctor

  Efecto en la PRÓXIMA sesión: el catálogo de subagentes se lee al arrancar.
EOF
}

do_uninstall() {
  echo
  echo "  goldfish + hands ✗ $CFG"
  echo "  ────────────────────────────────────────────────────────────────"
  local n=0
  for c in "${COMMANDS[@]}"; do
    f="$CFG/commands/$c.md"; [ -f "$f" ] && rm "$f" && n=$((n+1))
  done
  for a in "${AGENTS[@]}"; do
    f="$CFG/agents/$a.md"; [ -f "$f" ] && rm "$f" && n=$((n+1))
  done
  for s in "${SCRIPTS[@]}"; do
    f="$CFG/scripts/$s"; [ -f "$f" ] && rm "$f" && n=$((n+1))
  done
  for t in "${TOOL[@]}"; do
    f="$CFG/goldfish/$t"; [ -f "$f" ] && rm "$f" && n=$((n+1))
  done
  for c in "${CONTRACTS[@]}"; do
    f="$CFG/goldfish/$c"; [ -f "$f" ] && rm "$f" && n=$((n+1))
  done
  for s in "${STANDARDS[@]}"; do
    f="$CFG/goldfish/standards/$s"; [ -f "$f" ] && rm "$f" && n=$((n+1))
  done
  [ -f "$CFG/reference/skills-flujo.md" ] && rm "$CFG/reference/skills-flujo.md" && n=$((n+1))
  for f in "$CFG/reference/terrenos/"*.json; do
    [ -f "$f" ] && rm "$f" && n=$((n+1))
  done
  hr "quitadas" "$n pieza(s) de $CFG"
  echo "  El estado de los proyectos (.goldfish/) no se toca: es trabajo, no instalación."
  echo
}

do_doctor() {
  local bad=0 total=0

  check_pair() { # etiqueta, fuente, destino
    local label="$1" src="$2" dst="$3"
    total=$((total+1))
    if [ ! -f "$dst" ]; then hr "FALTA" "$label"; bad=$((bad+1)); return; fi
    if [ "$(sha "$src")" = "$(sha "$dst")" ]; then hr "OK" "$label"; else hr "DIFF" "$label"; bad=$((bad+1)); fi
  }

  echo
  echo "  goldfish doctor — instalado vs fuente ($SRC)"
  echo "  ────────────────────────────────────────────────────────────────"

  for c in "${COMMANDS[@]}"; do check_pair "comando $c" "$SRC/commands/$c.md" "$CFG/commands/$c.md"; done
  for a in "${AGENTS[@]}"; do check_pair "agente $a" "$SRC/agents/$a.md" "$CFG/agents/$a.md"; done
  for s in "${SCRIPTS[@]}"; do check_pair "motor $s" "$SRC/scripts/$s" "$CFG/scripts/$s"; done
  for t in "${TOOL[@]}"; do check_pair "herramienta $t" "$SRC/$t" "$CFG/goldfish/$t"; done
  for s in "${STANDARDS[@]}"; do check_pair "estándar $s" "$SRC/standards/$s" "$CFG/goldfish/standards/$s"; done
  for c in "${CONTRACTS[@]}"; do check_pair "contrato $c" "$SRC/goldfish/$c" "$CFG/goldfish/$c"; done
  check_pair "inventario de skills" "$SRC/reference/skills-flujo.md" "$CFG/reference/skills-flujo.md"
  for f in "$SRC/reference/terrenos/"*; do
    [ -f "$f" ] || continue
    check_pair "terreno $(basename "$f")" "$f" "$CFG/reference/terrenos/$(basename "$f")"
  done

  echo "  ────────────────────────────────────────────────────────────────"
  printf '  %d comprobados · %d con problemas\n\n' "$total" "$bad"
  if [ "$bad" -eq 0 ]; then
    echo "  Verde: todo lo instalado coincide con la fuente."
  else
    echo "  Rojo: hay deriva. Reinstala con: $SRC/install.sh"
  fi
  [ "$bad" -eq 0 ]
}

do_check_project() {
  local P; P="$(cd "$1" 2>/dev/null && pwd)" || { echo "no existe $1" >&2; exit 1; }
  local n=0
  echo
  echo "  ¿copias del flujo dentro del proyecto? $P"
  echo "  ────────────────────────────────────────────────────────────────"
  for pat in ".opencode/commands/hands.md" ".opencode/commands/goldfish*.md" \
             ".opencode/agents/goldfish-*.md" ".goldfish/verify.py" \
             "scripts/hands-run.py" "scripts/hands-observer.py" "scripts/verify-hands.py"; do
    for f in $P/$pat; do
      [ -f "$f" ] || continue
      hr "DERIVA" "${f#$P/} (vive en $CFG)"
      n=$((n+1))
    done
  done
  [ "$n" -eq 0 ] && hr "OK" "sin copias del flujo; solo estado y trabajo"
  echo
  [ "$n" -eq 0 ]
}

case "${1:-}" in
  doctor) shift; do_doctor ;;
  --uninstall|uninstall) do_uninstall ;;
  check-project)
    shift
    [ -n "${1:-}" ] || { echo "uso: $0 check-project /ruta/al/proyecto" >&2; exit 1; }
    do_check_project "$1" ;;
  "") do_install ;;
  *) echo "uso: $0 [doctor|--uninstall|check-project DIR]" >&2; exit 1 ;;
esac
