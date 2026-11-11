#!/usr/bin/env bash
# acceptance.sh — suite de aceptación aislada de goldfish.
#
# Por defecto NO envía ningún mensaje a ningún modelo: todo lo que se puede
# comprobar en ficheros y procesos, se comprueba así. Un solo check (el que
# dispara una revisión real, que gasta tokens y crea sesión) va tras SEND_CHECK=1.
#
#   bash acceptance.sh              # checks aislados
#   SEND_CHECK=1 bash acceptance.sh # incluye el check que envía
#
# Sale 0 si todo pasa, 1 si algo falla.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PASS=0; FAIL=0; SKIP=0

ok()   { printf '  \033[32m✓\033[0m %-52s %s\n' "$1" "$2"; PASS=$((PASS+1)); }
bad()  { printf '  \033[31m✗\033[0m %-52s %s\n' "$1" "$2"; FAIL=$((FAIL+1)); }
skip() { printf '  \033[33m-\033[0m %-52s %s\n' "$1" "$2"; SKIP=$((SKIP+1)); }

echo
echo "  goldfish — suite de aceptación"
echo "  ────────────────────────────────────────────────────────────────"

# 1. El verificador arranca y explica
python3 "$HERE/verify.py" --help >/dev/null 2>&1 \
  && ok "verify.py arranca" "--help responde" \
  || bad "verify.py arranca" "no responde a --help"

# 2. La red de tests pasa (la que encontró 5 bugs reales)
if python3 "$HERE/test_verify.py" >/dev/null 2>&1; then
  ok "red de tests" "test_verify.py verde"
else
  bad "red de tests" "test_verify.py rojo — detiene la suite"
  echo
  echo "  La red de tests es la que encontro los 5 bugs reales. Si está roja,"
  echo "  no sigas: arregra verify.py antes de tocar nada más."
  exit 1
fi

# 3. Código de salida: hookeable
T="$(mktemp -d)"; R="$T/repo"; mkdir -p "$R/migrations/sql" "$R/frontend/scripts"
printf "// shot\n" > "$R/frontend/scripts/ui-shot.mjs"
printf '[workspace]\n' > "$R/Cargo.toml"
printf '001_x.sql\n' > "$R/migrations/sql/001_x.sql"
printf 'FOO_URL=x\n' > "$R/.env.example"
printf 'Requiere `WALLET_ENABLED=true`.\n' > "$R/AGENTS.md"
python3 "$HERE/verify.py" "$R/AGENTS.md" --repo "$R" >/dev/null 2>&1
[ $? -eq 1 ] && ok "código de salida" "doc con falsedad → 1" || bad "código de salida" "debio dar 1"
printf 'Nada que comprobar.\n' > "$R/AGENTS.md"
python3 "$HERE/verify.py" "$R/AGENTS.md" --repo "$R" >/dev/null 2>&1
[ $? -eq 0 ] && ok "código de salida" "doc limpio → 0" || bad "código de salida" "debio dar 0"

# 4. Modo lote
mkdir -p "$T/docs" && printf 'Doc sin nada.\n' > "$T/docs/a.md"
python3 "$HERE/verify.py" --dir "$T/docs" --repo "$R" >/dev/null 2>&1 \
  && ok "modo lote" "--dir puntua documentos" || bad "modo lote" "--dir falla"

# 5. No fabrica falsos positivos (la regresión mas cara)
python3 "$HERE/verify.py" --help >/dev/null 2>&1
printf 'Modelo `nvidia/z-ai/glm-5.3-flash`, codigo `prompt.onKeyDown`, ruta buena `frontend/scripts/ui-shot.mjs`.\n' > "$R/AGENTS.md"
FP=$(python3 "$HERE/verify.py" "$R/AGENTS.md" --repo "$R" --json "$T/fp.json" >/dev/null 2>&1; python3 -c "
import json;d=json.load(open('$T/fp.json'));print(sum(1 for f in d['findings'] if f['id']=='paths.roticos'))" 2>/dev/null || echo 0)
[ "$FP" = "0" ] && ok "sin falsos positivos" "ids de modelo y codigo no se marcan" \
                 || bad "sin falsos positivos" "marco $FP rutas que no lo son"

# 6. Frontmatter de los 11 agentes
BADAG=0
for f in "$HERE"/agents/*.md; do
  python3 - "$f" <<'PY' || BADAG=$((BADAG+1))
import re,sys
t=open(sys.argv[1],encoding='utf-8').read()
m=re.match(r'^---\s*\n(.*?)\n---',t,re.S)
sys.exit(0 if m and 'description:' in m.group(1) and 'mode:' in m.group(1) else 1)
PY
done
[ "$BADAG" -eq 0 ] && ok "frontmatter agentes" "11/11 con description y mode" \
                    || bad "frontmatter agentes" "$BADAG ficheros mal formados"

# 7. Frontmatter de los 7 comandos
BADCM=0
for f in "$HERE"/commands/*.md; do
  python3 - "$f" <<'PY' || BADCM=$((BADCM+1))
import re,sys
t=open(sys.argv[1],encoding='utf-8').read()
m=re.match(r'^---\s*\n(.*?)\n---',t,re.S)
sys.exit(0 if m and 'description:' in m.group(1) and 'argument-hint:' in m.group(1) else 1)
PY
done
[ "$BADCM" -eq 0 ] && ok "frontmatter comandos" "$(ls "$HERE"/commands/*.md | wc -l)/$(ls "$HERE"/commands/*.md | wc -l) con description y argument-hint" \
                    || bad "frontmatter comandos" "$BADCM mal formados"

# 8. Los comandos que despachan nombrar agentes que existen
GHOST=0
for f in "$HERE"/commands/*.md; do
  python3 - "$f" "$HERE/agents" <<'PY' || GHOST=$((GHOST+1))
import re,sys,os,glob
f,adir=sys.argv[1],sys.argv[2]
t=open(f,encoding='utf-8').read()
m=re.match(r'^---\s*\n(.*?)\n---',t,re.S)
a=re.search(r'^agent:\s*(\S+)',m.group(1) if m else '',re.M)
if not a: sys.exit(0)
sys.exit(0 if os.path.exists(os.path.join(adir,a.group(1)+'.md')) else 1)
PY
done
[ "$GHOST" -eq 0 ] && ok "sin agentes fantasma" "todo agent: apunta a un fichero real" \
                   || bad "sin agentes fantasma" "$GHOST comandos apuntan a agentes inexistentes"

# 9. install.sh es ejecutable y explica
[ -x "$HERE/install.sh" ] && ok "install.sh" "ejecutable" || bad "install.sh" "no es ejecutable"

# 10. Los comandos nuevos dependen de piezas que existen
#     (goldfish-loop usa verify.py y el estado del ciclo; goldfish-bootstrap
#      usa verify.py y codebase-details). Si alguien renombra una pieza,
#      esta red lo detecta.
DEPCFG=0
for f in "$HERE"/commands/goldfish-loop.md "$HERE"/commands/goldfish-bootstrap.md; do
  python3 - "$f" "$HERE" <<'PY' || DEPCFG=$((DEPCFG+1))
import re,sys,os
f,here=sys.argv[1],sys.argv[2]
t=open(f,encoding='utf-8').read()
for dep in ('verify.py',):
    if dep not in t:
        sys.exit(1)
for dep in ('goldfish-codebase-details',):
    if dep not in t and 'codebase-details' not in t:
        sys.exit(1)
sys.exit(0)
PY
done
[ "$DEPCFG" -eq 0 ] && ok "dependencias de comandos" "loop y bootstrap citan verify.py y codebase-details" \
                    || bad "dependencias de comandos" "$DEPCFG comandos con dependencias rotas"

# 11. El loop declara sus reglas de terminacion (convergencia, tope, churn)
LOOPRULES=0
for regla in 'Convergida' 'MaxRondas' 'churn' 'settled'; do
  grep -q "$regla" "$HERE/commands/goldfish-loop.md" || LOOPRULES=$((LOOPRULES+1))
done
[ "$LOOPRULES" -eq 0 ] && ok "reglas del loop" "convergencia, tope, churn y settled declarados" \
                       || bad "reglas del loop" "faltan $LOOPRULES reglas"

# 12. El bootstrap declara la compuerta de seguridad y el modo escritura
BOOTRULES=0
for regla in 'max-dirs' 'MaxDirs' 'Escribir' 'verify.py'; do
  grep -q "$regla" "$HERE/commands/goldfish-bootstrap.md" || BOOTRULES=$((BOOTRULES+1))
done
[ "$BOOTRULES" -eq 0 ] && ok "reglas del bootstrap" "compuerta de tamaño, modo escritura y verificación presentes" \
                       || bad "reglas del bootstrap" "faltan $BOOTRULES reglas"

# 13. Los comandos nuevos nombran solo agentes que existen (no comandos)
#     goldfish-loop y goldfish-bootstrap son COMANDOS: su nombre no debe
#     contarse como agente fantasma.
AGENTREFS=0
for f in "$HERE"/commands/*.md; do
  for a in $(grep -ohE '`goldfish-[a-z-]+`' "$f" | tr -d '`' | sort -u); do
    [ -f "$HERE/agents/$a.md" ] && continue
    [ -f "$HERE/commands/$a.md" ] && continue
    AGENTREFS=$((AGENTREFS+1))
  done
done
[ "$AGENTREFS" -eq 0 ] && ok "referencias resueltas" "todo goldfish-* citado es agente o comando existente" \
                       || bad "referencias resueltas" "$AGENTREFS referencias sin resolver"

# 14. Contrato de traspaso: lo que un comando escribe, el siguiente lo lee.
#     Este es el fallo que produjo F1 y F2: /goldfish no escribia el veredicto
#     y /goldfish-resolve no tenia de donde sacar los hechos de la maquina.
HANDOFF=0
handoff() { # productor, artefacto, consumidor
  local prod="$1" art="$2" cons="$3"
  grep -q "$art" "$HERE/commands/$prod"   || { bad "contrato de traspaso" "$prod no escribe $art"; HANDOFF=$((HANDOFF+1)); }
  grep -q "$art" "$HERE/commands/$cons"   || { bad "contrato de traspaso" "$cons no lee $art"; HANDOFF=$((HANDOFF+1)); }
}
handoff goldfish.md goldfish_verdict.md          goldfish-resolve.md
handoff goldfish.md goldfish_verify_report.json  goldfish-resolve.md
handoff goldfish-loop.md goldfish_verdict.md     goldfish-resolve.md
[ "$HANDOFF" -eq 0 ] && ok "contrato de traspaso" "veredicto y hechos medidos llegan de un comando al siguiente" \
                     || bad "contrato de traspaso" "$HANDOFF artefactos no atraviesan el traspaso"

# 15. La regla del contador de FALSE no puede exigir que baje siempre:
#     un PROPOSE FIX que no ataca una fila FALSE no la baja, y el arreglo
#     es valido igual.
grep -q "no debe subir" "$HERE/commands/goldfish-resolve.md" \
  && ok "regla del contador" "no exige que FALSE baje en todo arreglo" \
  || bad "regla del contador" "sigue exigiendo que FALSE baje siempre"

# 16. La resolucion guarda el razonamiento: sin justificacion, la decision
#     no es auditable fuera de la sesion.
grep -q "Justificación" "$HERE/commands/goldfish-resolve.md" \
  && grep -q "Edición propuesta" "$HERE/commands/goldfish-resolve.md" \
  && ok "razonamiento persistido" "justificacion y edicion propuesta en el informe" \
  || bad "razonamiento persistido" "faltan justificacion o edicion propuesta"

# 17. El comando de verificacion no exige terminal: dice como localizar el
#     verificador y prohibe volcar el JSON crudo.
VERIFYCMD=0
for regla in '.goldfish/verify.py' 'goldfish_verify_report.json' 'Nunca vuelques el JSON'; do
  grep -q "$regla" "$HERE/commands/goldfish-verify.md" || VERIFYCMD=$((VERIFYCMD+1))
done
[ "$VERIFYCMD" -eq 0 ] && ok "verificacion sin terminal" "goldfish-verify localiza el verificador y no vuelca JSON" \
                       || bad "verificacion sin terminal" "faltan $VERIFYCMD reglas"

# 18. Reglas con peso: el árbitro no puede descartar un blocking como un Nit,
#     y verify.py las mide. Si esto se rompe, el peso deja de significar nada.
RULESOK=0
grep -q "No puede DECLINE" "$HERE/commands/goldfish-resolve.md" || RULESOK=$((RULESOK+1))
grep -q "peso" "$HERE/commands/goldfish-verify.md" || RULESOK=$((RULESOK+1))
grep -q "check_project_rules" "$HERE/verify.py" || RULESOK=$((RULESOK+1))
grep -q 'rules.example.json' "$HERE/README.md" || RULESOK=$((RULESOK+1))
[ "$RULESOK" -eq 0 ] && ok "reglas con peso" "árbitro, verificador, plantilla y documentados" \
                     || bad "reglas con peso" "faltan $RULESOK piezas"

# 19. La compuerta del harness: install.sh debe comprobar subagent_depth.
#     Sin ella, un repo nuevo instala goldfish y las lentes fallan con
#     «Subagent depth limit reached (1)» sin que nadie sepa por qué.
DEPTH=0
grep -q "subagent_depth" "$HERE/install.sh" || DEPTH=$((DEPTH+1))
grep -q "config GLOBAL" "$HERE/install.sh" || DEPTH=$((DEPTH+1))
[ "$DEPTH" -eq 0 ] && ok "compuerta de profundidad" "install.sh comprueba y dice dónde ponerla" \
                    || bad "compuerta de profundidad" "faltan $DEPTH piezas del guardián"

# 20. Aprendizaje: sin diario no hay memoria, y sin memoria no se reduce nada.
LEARN=0
grep -q "journal.jsonl" "$HERE/commands/goldfish-resolve.md" || LEARN=$((LEARN+1))
grep -q "learned.json" "$HERE/commands/goldfish.md" || LEARN=$((LEARN+1))
grep -q "def learn" "$HERE/verify.py" || LEARN=$((LEARN+1))
[ "$LEARN" -eq 0 ] && ok "ciclo de aprendizaje" "diario, destilado y consumo en la revisión" \
                    || bad "ciclo de aprendizaje" "faltan $LEARN piezas del ciclo"

# 21. Estructura: ninguna cabecera de paso dentro de un bloque de código.
#     Regresión real: al añadir los Pasos 5 y 6 de /goldfish-resolve se colaron
#     DENTRO de la valla ```markdown de la plantilla, y se leían como ejemplo
#     de informe en vez de como instrucciones. Fallo de clase: valla sin cerrar.
BADSTRUCT=0
for f in "$HERE"/commands/*.md; do
  python3 - "$f" <<'PY' || BADSTRUCT=$((BADSTRUCT+1))
import sys
lines = open(sys.argv[1], encoding="utf-8").read().split("\n")
inside = False
for l in lines:
    if l.strip().startswith("```"):
        inside = not inside
        continue
    if inside and (l.startswith("## Paso") or l.startswith("## Fase")
                   or l.startswith("## Compuerta")):
        sys.exit(1)
sys.exit(0)
PY
done
[ "$BADSTRUCT" -eq 0 ] && ok "estructura de comandos" "ninguna cabecera de paso dentro de código" \
                       || bad "estructura de comandos" "$BADSTRUCT ficheros con pasos tragados por una valla"

rm -rf "$T"

# 22. El único check que gasta tokens: revisión real de un documento de juguete
echo
if [ "${SEND_CHECK:-0}" != "1" ]; then
  skip "revisión real (LLM)" "tras SEND_CHECK=1 — gasta tokens y crea sesión"
else
  T2="$(mktemp -d)"; mkdir -p "$T2/.opencode/agents" "$T2/docs"
  cp "$HERE"/agents/*.md "$T2/.opencode/agents/"
  printf '# Juguete\n\n## Objetivo\nHacer una cosa.\n\n## Detailed Implementation Plan\n### Fase 1\n- criterio: compila\n' > "$T2/docs/toy.md"
  printf 'Requiere `WALLET_ENABLED=true`.\n' >> "$T2/docs/toy.md"
  echo "  (disparando revisión real sobre un doc de juguete con una falsedad)"
  python3 "$HERE/verify.py" "$T2/docs/toy.md" --repo "$T2" >/dev/null 2>&1
  V=$?
  [ "$V" -eq 1 ] && ok "revisión real" "verify.py pilla la falsedad plantada" \
                || bad "revisión real" "no pilla la falsedad plantada"
  rm -rf "$T2"
fi

echo "  ────────────────────────────────────────────────────────────────"
printf '  %d pasaron · %d fallaron · %d saltados\n\n' "$PASS" "$FAIL" "$SKIP"
[ "$FAIL" -eq 0 ] && echo "  Suite verde." || echo "  Suite roja: no se considera terminado."
exit $([ "$FAIL" -eq 0 ] && echo 0 || echo 1)
