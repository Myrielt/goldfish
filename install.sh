#!/usr/bin/env bash
# install.sh — distribuye goldfish desde este repo (fuente única).
#
#   ./install.sh /ruta/al/proyecto              instalar
#   ./install.sh /ruta/al/proyecto --uninstall  desinstalar
#   ./install.sh doctor [proyecto...]           verificar instalado == fuente
#
# Agnóstico: funciona sobre cualquier repo. No asume lenguaje ni framework.
# No toca el opencode.json del proyecto.
#
# Destinos (nunca fuentes; nada de ahí se edita a mano):
#   agentes     → <proyecto>/.opencode/agents/
#   comandos    → ~/.config/opencode/commands/          (global, todos los proyectos)
#   herramienta → <proyecto>/.goldfish/
# El registro de proyectos con goldfish vive en ~/.config/opencode/goldfish.projects
# para que `doctor` sepa a quién comprobar sin que se lo tengas que decir.

set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REG="${HOME}/.config/opencode/goldfish.projects"

AGENTS=("goldfish-zoom-out" "goldfish-comprehension" "goldfish-design-critic"
        "goldfish-structural" "goldfish-style" "goldfish-codebase-details"
        "goldfish-implementation-readiness" "goldfish-inventive-catalyst"
        "goldfish-synthesizer" "goldfish-skeptic" "goldfish-elephant")
COMMANDS=("goldfish" "goldfish-resolve" "goldfish-drift" "goldfish-draft" "goldfish-brainstorm" "goldfish-loop" "goldfish-bootstrap" "goldfish-verify")
TOOL=(verify.py test_verify.py acceptance.sh)
STANDARDS=(feature-spec.md heilmeier.md implementation-readiness.md re-implementation.md zoom-out.md)

hr() { printf '  %-58s %s\n' "$1" "$2"; }
sha() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }

# proyecto canónico (ruta absoluta y normalizada)
norm() { cd "$1" 2>/dev/null && pwd; }

registry_add()    { touch "$REG"; grep -qxF "$1" "$REG" || printf '%s\n' "$1" >> "$REG"; }
registry_remove() { [ -f "$REG" ] && grep -vxF "$1" "$REG" > "$REG.tmp" 2>/dev/null || true; [ -f "$REG.tmp" ] && mv "$REG.tmp" "$REG" || true; }

do_install() {
  local DEST="$1"
  # La fuente no se instala dentro de sí misma: crearía .goldfish/ y .opencode/
  # copias de sí mismo, y doctor las detectaría como deriva para siempre.
  if [ "$DEST" = "$SRC" ]; then
    echo "  uso: $0 <otro-proyecto>   — este repo ES la fuente; no se instala en sí mismo." >&2
    exit 1
  fi
  echo
  echo "  goldfish → $DEST"
  echo "  ────────────────────────────────────────────────────────────────"

  mkdir -p "$DEST/.opencode/agents"
  for a in "${AGENTS[@]}"; do
    cp "$SRC/agents/$a.md" "$DEST/.opencode/agents/$a.md"
    hr "instalado" ".opencode/agents/$a.md"
  done

  mkdir -p "${HOME}/.config/opencode/commands"
  for c in "${COMMANDS[@]}"; do
    cp "$SRC/commands/$c.md" "${HOME}/.config/opencode/commands/$c.md"
    hr "instalado" "~/.config/opencode/commands/$c.md"
  done

  mkdir -p "$DEST/.goldfish/standards"
  for t in "${TOOL[@]}"; do
    cp "$SRC/$t" "$DEST/.goldfish/$t"
    chmod +x "$DEST/.goldfish/$t" 2>/dev/null || true
    hr "instalado" ".goldfish/$t"
  done
  for s in "${STANDARDS[@]}"; do
    cp "$SRC/standards/$s" "$DEST/.goldfish/standards/$s"
  done
  hr "instalado" ".goldfish/standards/ (5)"
  registry_add "$DEST"

  echo
  echo "  verificando que verify.py funciona en este repo…"
  if python3 "$DEST/.goldfish/test_verify.py" >/dev/null 2>&1; then
    hr "OK" "test_verify.py verde aquí"
  else
    hr "AVISO" "test_verify.py no pasa aquí; revisa con: python3 $DEST/.goldfish/test_verify.py"
  fi

  # 4b. Compuerta del harness: el sintetizador lanza las lentes como subagente.
  #     Con subagent_depth=1 (el default) falla el despacho con «Subagent depth
  #     limit reached (1)». Se comprueba la config global primero y el proyecto
  #     después: el proyecto solo necesita declararla si quiere un valor distinto.
  local depth=0 where=""
  for cfg in "${HOME}/.config/opencode/opencode.json" "$DEST/opencode.json" "$DEST/.opencode/opencode.json"; do
    if [ -f "$cfg" ]; then
      d=$(python3 -c "
import json,sys
try:
    print((json.load(open('$cfg')).get('experimental') or {}).get('subagent_depth') or 0)
except Exception:
    print(0)" 2>/dev/null || echo 0)
      if [ "${d:-0}" -gt 0 ]; then depth="$d"; where="$cfg"; fi
    fi
  done
  echo
  if [ "${depth:-0}" -ge 2 ]; then
    hr "OK" "subagent_depth=$depth en $where"
  else
    hr "AVISO" "falta experimental.subagent_depth>=2"
    echo "         El sintetizador lanza las lentes como subagente; con el default"
    echo "         (1) el despacho falla y las siete lentes quedan 'not run'."
    echo "         Ponlo en la config GLOBAL, no en cada proyecto:"
    echo "           ~/.config/opencode/opencode.json → \"experimental\": {\"subagent_depth\": 2}"
    echo "         Un proyecto solo lo declara si quiere otro valor."
    echo "         'experimental' no se recarga al guardar: hace falta"
    echo "         'opencode service restart' para que surta efecto."
  fi

  cat <<EOF

  ────────────────────────────────────────────────────────────────
  Instalado. Uso:

    /goldfish <documento>            revisión en 5 fases + verificación
    /goldfish-verify <documento>     ¿dice la verdad? (gratis, sin terminal)
    /goldfish-drift <directorio>     deriva doc ↔ código en lote
    /goldfish-draft <tema>           redactar una especificación
    /goldfish-resolve <informe>      resolver hallazgos
    /goldfish-brainstorm <idea>      atacar la idea antes de escribirla

  Comprueba en cualquier momento que nada se ha desviado de la fuente:

    $(cd "$SRC" && pwd)/install.sh doctor

  Efecto en la PRÓXIMA sesión: el catálogo de subagentes se lee al arrancar.
EOF
}

do_uninstall() {
  local DEST="$1"
  echo
  echo "  goldfish ✗ $DEST"
  echo "  ────────────────────────────────────────────────────────────────"
  local n=0
  for a in "${AGENTS[@]}"; do
    f="$DEST/.opencode/agents/$a.md"
    if [ -f "$f" ]; then rm "$f"; hr "quitado" ".opencode/agents/$a.md"; n=$((n+1)); fi
  done
  for c in "${COMMANDS[@]}"; do
    f="${HOME}/.config/opencode/commands/$c.md"
    if [ -f "$f" ]; then rm "$f"; hr "quitado" "~/.config/opencode/commands/$c.md"; n=$((n+1)); fi
  done
  if [ -d "$DEST/.goldfish" ]; then rm -rf "$DEST/.goldfish"; hr "quitado" ".goldfish/"; n=$((n+1)); fi
  registry_remove "$DEST"

  # Los comandos son GLOBALES: los comparten todos los proyectos instalados.
  # Si queda alguno en el registro, se restauran (y se avisa); si era el último
  # registrado, se quedan quitados.
  local quedan=0
  if [ -f "$REG" ]; then quedan=$(grep -c . "$REG" 2>/dev/null || true); quedan=${quedan:-0}; fi
  if [ "${quedan:-0}" -gt 0 ]; then
    echo
    echo "  AVISO: los comandos globales se acaban de quitar, pero todavía hay"
    echo "         $quedan proyecto(s) registrado(s) que los usan. Restaurando…"
    for c in "${COMMANDS[@]}"; do
      cp "$SRC/commands/$c.md" "${HOME}/.config/opencode/commands/$c.md"
    done
    hr "restaurados" "comandos globales ($quedan proyectos siguen usándolos)"
  else
    hr "sin proyectos" "no queda ninguno registrado: los comandos globales se van"
  fi
  [ "$n" -eq 0 ] && hr "nada que quitar" "goldfish no estaba instalado aquí"
  echo
  echo "  goldfish desinstalado de $DEST"
}

do_doctor() {
  local projects=("$@") bad=0 total=0
  if [ "${#projects[@]}" -eq 0 ]; then
    if [ -f "$REG" ]; then mapfile -t projects < "$REG"; fi
  fi
  echo
  echo "  goldfish doctor — instalado vs fuente ($SRC)"
  echo "  ────────────────────────────────────────────────────────────────"

  check_pair() { # etiqueta, fichero fuente, fichero destino
    local label="$1" src="$2" dst="$3" a b
    total=$((total+1))
    if [ ! -f "$dst" ]; then hr "FALTA" "$label"; bad=$((bad+1)); return; fi
    a="$(sha "$src")"; b="$(sha "$dst")"
    if [ "$a" = "$b" ]; then hr "OK" "$label"; else hr "DIFF" "$label"; bad=$((bad+1)); fi
  }

  # comandos globales: siempre se comprueban
  for c in "${COMMANDS[@]}"; do
    check_pair "comando global $c" "$SRC/commands/$c.md" "${HOME}/.config/opencode/commands/$c.md"
  done

  if [ "${#projects[@]}" -eq 0 ]; then
    hr "aviso" "ningún proyecto en el registro; pasa uno: ./install.sh doctor /ruta"
  fi

  for p in "${projects[@]}"; do
    [ -d "$p" ] || { hr "FALTA" "proyecto $p no existe"; bad=$((bad+1)); continue; }
    for a in "${AGENTS[@]}"; do
      check_pair "$p .opencode/agents/$a.md" "$SRC/agents/$a.md" "$p/.opencode/agents/$a.md"
    done
    for t in "${TOOL[@]}"; do
      check_pair "$p .goldfish/$t" "$SRC/$t" "$p/.goldfish/$t"
    done
    for s in "${STANDARDS[@]}"; do
      check_pair "$p .goldfish/standards/$s" "$SRC/standards/$s" "$p/.goldfish/standards/$s"
    done
    # archivos extra: copias de versiones anteriores que la fuente ya no tiene.
    # En .opencode/agents/ el proyecto puede tener agentes propios: solo cuenta
    # como extra lo que empieza por goldfish (basura nuestra, no del anfitrión).
    # En .goldfish/ el loop escribe loop_state.json en tiempo de ejecución:
    # eso es estado, no deriva.
    RUNTIME=("loop_state.json")
    for d in "$p/.opencode/agents" "$p/.goldfish" "$p/.goldfish/standards"; do
      [ -d "$d" ] || continue
      for f in "$d"/*; do
        [ -f "$f" ] || continue
        b="$(basename "$f")"
        case "$d" in
          */agents)
            case "$b" in goldfish*) ;; *) continue ;; esac
            src="$SRC/agents/$b" ;;
          */standards) src="$SRC/standards/$b" ;;
          *) src="$SRC/$b" ;;
        esac
        [ -f "$src" ] && continue
        case " ${RUNTIME[*]} " in *" $b "*) hr "runtime" "${f#$p/} (estado de ejecución, no deriva)"; continue ;; esac
        hr "EXTRA" "${f#$p/} (no está en la fuente)"; bad=$((bad+1))
      done
    done
  done

  echo "  ────────────────────────────────────────────────────────────────"
  printf '  %d comprobados · %d con problemas\n\n' "$total" "$bad"
  [ "$bad" -eq 0 ] && echo "  Verde: todo lo instalado coincide con la fuente." \
                  || echo "  Rojo: hay deriva. Reinstala con: $SRC/install.sh <proyecto>"
  [ "$bad" -eq 0 ]
}

case "${1:-}" in
  doctor)
    shift; do_doctor "$@" ;;
  --uninstall|uninstall)
    shift
    [ -n "${1:-}" ] || { echo "uso: $0 --uninstall /ruta/al/proyecto" >&2; exit 1; }
    DEST="$(norm "$1")" || { echo "no existe $1" >&2; exit 1; }
    do_uninstall "$DEST" ;;
  "")
    echo "uso: $0 </ruta/al/proyecto [--uninstall]> | doctor [proyecto...]" >&2; exit 1 ;;
  *)
    DEST="$(norm "$1")" || { echo "no existe $1" >&2; exit 1; }
    if [ "${2:-}" = "--uninstall" ]; then do_uninstall "$DEST"; else do_install "$DEST"; fi ;;
esac
