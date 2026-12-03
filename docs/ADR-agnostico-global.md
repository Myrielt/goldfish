# ADR — goldfish pasa a ser global y agnóstico al repositorio

- **Estado**: propuesto, con dos paquetes de trabajo adicionales pendientes (§ Pendiente)
- **Fecha**: 2026-11-12
- **Alcance**: `install.sh`, `agents/`, `commands/`, `verify.py`, `README.md`
- **Decisor**: operador

## Contexto

`/goldfish-brainstorm` falla en `/ruta/al/proyecto` con:

```
level=ERROR message="command execution failed" command=goldfish-brainstorm
error="Error: Agent not found: goldfish-synthesizer"
```

Seis veces hoy (10:49:21 → 10:50:40) y el mismo error con `command=goldfish-drift`
el 11-Nov a las 09:59, en `~/.local/share/opencode/log/opencode.log`.

La causa no es el comando. `install.sh` reparte goldfish en dos categorías de
destino (README:18-31):

| pieza | destino actual |
|---|---|
| comandos (8) | `~/.config/opencode/commands/` — global |
| agentes (11), `verify.py`, `acceptance.sh`, estándares (5) | `<repo>/.opencode/agents/`, `<repo>/.goldfish/` — por proyecto |

Los 8 comandos se copiaron al directorio global el 11-Nov a las 20:33. Los agentes
nunca se copiaron a este proyecto: no existe `.opencode/` ni `.goldfish/` aquí, y
`~/.config/opencode/goldfish.projects` solo lista `/ruta/al/proyecto`,
que es el único proyecto donde las tres piezas coinciden.

Síntomas, que son los que reportó el operador:

- funcionan `/goldfish-bootstrap`, `/goldfish-verify`, `/goldfish-draft`, `/goldfish-loop`,
  `/goldfish-resolve` — no llevan `agent:`, corren en la sesión actual;
- fallan `/goldfish-brainstorm`, `/goldfish-drift`, `/goldfish` — los tres llevan
  `agent: goldfish-synthesizer` y `subtask: true`;
- y aunque los agentes existieran, seguiría roto: el Paso 0 de todos los comandos
  invoca `<repo>/.goldfish/verify.py`, que aquí no existe. Eso es exactamente el
  hallazgo 🟡 Major que emitió el bootstrap de este árbol sin poder explicarlo.

Hay un defecto de fondo, no solo una copia que falta: **goldfish escribe dentro del
repositorio que audita**. `verify.py:676-677` apunta `JOURNAL` y `LEARNED` a
`.goldfish/`, y `goldfish-loop` mantiene allí su `loop_state.json`. Para auditar un
árbol hay que haber plantado antes ficheros en él. Eso es lo contrario de agnóstico, y
es la razón de que exista un paso de instalación por proyecto.

## Decisión

**El componente base vive global; el proyecto solo overridea.**

1. **Agentes globales.** Los 11 pasan a `~/.config/opencode/agents/<nombre>.md`.
   OpenCode V2 los descubre para todos los proyectos (docs/agents, *Locations*).
   Desaparece la instalación de agentes por proyecto.
2. **Componente base global.** `verify.py`, `test_verify.py`, `acceptance.sh`,
   `rules.universales.json` y `standards/` pasan a `~/.config/opencode/goldfish/`.
   `load_universal_rules()` ya resuelve junto al script (`verify.py:545`), así que la
   base de reglas viaja con la herramienta sin cambio de código.
3. **Estado fuera del repo auditado, por repo.** `journal.jsonl`, `learned.json` y
   `loop_state.json` pasan a `~/.config/opencode/goldfish/state/<clave>/`, donde
   `<clave>` deriva de la ruta absoluta del repo. Goldfish no escribe nada en el
   árbol que audita.
4. **Override, no instalación.** Un repo que quiera estado versionado, reglas propias
   o un agente ajustado lo declara él: `.goldfish/` o `.opencode/agents/`. La
   precedencia es **local gana**, global por defecto, igual que las reglas de
   `effective_rules()` (`verify.py:568-602`).
5. **El flujo normal prepara las bases.** Paso 0 determinista en cada comando:
   resuelve `$GF`, y si la base está incompleta la repara desde la fuente
   (`$GOLDFISH_SRC`, por defecto el repo del componente). Sin instalación, sin
   registro de proyectos.
6. **Sin instalación por proyecto.** `install.sh` conserva una sola modalidad,
   `--global` (la de por defecto), que escribe los tres destinos globales.
   La modalidad por proyecto y el registro `goldfish.projects` se eliminan: son la
   máquina que produjo el fallo.

## Consecuencias

**Gana**

- `/goldfish-brainstorm`, `/goldfish-drift` y `/goldfish` funcionan en cualquier repo
  desde el primer uso, sin paso previo.
- Auditar un árbol deja de requerir escribir en él. El hallazgo «no existe
  `<repo>/.goldfish/verify.py`» deja de ser un hallazgo: era un artefacto de la
  instalación, no del árbol.
- El override existente (reglas de proyecto en `goldfish.rules.json`) no cambia; se le
  suman el de agentes y el de estado.
- `doctor` comparando fuente === global sigue siendo la red de seguridad: ahora hay un
  solo destino que verificar, no N proyectos.

**Pierde**

- El estado de aprendizaje deja de estar versionado con el proyecto. Para los repos que
  lo quieran comiteado, el override del punto 4 lo devuelve.
- La temperatura de los agentes (`temperature: 0.1` en los 11 ficheros) **no tiene
  efecto en V2**: los campos V1 de agente se ignoran con aviso. Hay que decidir entre
  olvidarla o declarar una variante de modelo (`model: <id>#cold`) en la config global.
- Mover los agentes a global los expone a todos los proyectos. Es la intención, pero
  conviene saberlo.
- La precedencia local-sobre-global de agentes hay que verificarla en el arranque real:
  la docs describe el merge, no un caso probado aquí.

**Riesgo**

- Bajo. Es cambio de rutas y de formato de frontmatter; la lógica de `verify.py`
  (`CHECKS`, pesos, aprendizaje) no se toca salvo la resolución de estado.
- El riesgo real es el frontmatter: un fichero que use `permissions` se lee como V2 y
  sus campos V1 se ignoran en silencio con aviso. La conversión se valida mirando el
  log, no leyendo el fichero.

## Implementación

Fase 1 — rutas (mecánica, sin cambio de comportamiento)

| fichero | cambio |
|---|---|
| `verify.py:676-677` | `JOURNAL`/`LEARNED` → `state_dir(repo)/…`; `state_dir` = `<repo>/.goldfish` si existe, si no `$GOLDFISH_HOME/state/<clave>` |
| `verify.py:737`, `main()` | `write_learned` y los mensajes usan `state_dir(repo)`; `GOLDFISH_HOME` (default `~/.config/opencode/goldfish`) |
| `commands/goldfish-*.md` (9 citas) | `<repo>/.goldfish/verify.py` → resolución documentada: `.goldfish/verify.py` del repo si existe, si no `$GF/verify.py` |
| `commands/goldfish-loop.md:36,92` | `loop_state.json` → `$GF/state/<clave>/loop_state.json` |
| `commands/goldfish-resolve.md:152,168` | journal y `learned.json` → `$GF/state/<clave>/` |
| `commands/goldfish-verify.md:21-22` | los dos pasos de búsqueda pasan a ser la precedencia local→global |
| `README.md:18-31` | tabla de destinos reescrita: agentes y herramienta → global; override → local |

Fase 2 — frontmatter de agentes, V1 → V2, los 11 de golpe

| V1 (hoy) | V2 |
|---|---|
| `mode: subagent` | se queda |
| `model: <provider>/<id>` | se queda |
| `temperature: 0.1` | se elimina (inefectivo en V2) o variante de modelo |
| `permission: {read: allow, edit: deny, …}` | `permissions:` lista ordenada de `{action, resource, effect}` |
| `steps: 30` | se queda |

Mapeo de acciones: `bash` → `shell`, `task` → `subagent`, `edit` sigue cubriendo
`write` y `patch`. `external_directory` debe mantenerse explícito en `ask`: en V2 el
default es permitido y los revisores saldrían del proyecto sin preguntar.

Fase 3 — Paso 0 de auto-preparación, en los comandos (markdown, sin código)

```bash
GF="${GOLDFISH_HOME:-$HOME/.config/opencode/goldfish}"
SRC="${GOLDFISH_SRC:-/ruta/al/goldfish}"
[ -x "$GF/verify.py" ] || { mkdir -p "$GF"; cp "$SRC/verify.py" "$SRC"/test_verify.py "$SRC"/acceptance.sh "$SRC"/rules.universales.json "$GF/"; cp -r "$SRC/standards" "$GF/"; }
mkdir -p "$GF/state/$(printf %s "$PWD" | sha1sum | cut -c1-12)"
```

Idempotente, sin red, y si la fuente no está el comando lo dice en una línea en lugar
de inventar una verificación.

Fase 4 — `install.sh`

- sin argumentos o `--global`: instala los destinos globales y nada más;
- `--uninstall`: los quita;
- `doctor [ruta…]`: compara fuente === global (la ruta es opcional y solo informativa);
- se borran `do_install` por proyecto, `registry_add/remove` y `goldfish.projects`.

## Verificación

1. `OPENCODE_LOG_LEVEL=DEBUG opencode` y arrancar `/goldfish-brainstorm` sobre este
   mismo árbol: debe despachar los 7 revisores y escribir `concepts_brief.md`. Cero
   `Agent not found`.
2. Log sin avisos de campo ignorado en los 11 agentes.
3. `python3 "$GF/verify.py" --rules` sobre un repo cualquiera: el registro efectivo sale
   entero, con `origen: universal`.
4. `git status` del repo auditado **limpio** tras un ciclo: goldfish no escribe en él.
5. `bash /ruta/al/goldfish/install.sh doctor` en verde.

## Lo que no cambia

- El ciclo (`/goldfish` → `/goldfish-resolve` → `/goldfish-loop`), los pesos de regla,
  el aprendizaje por recurrencia y el contrato de artefactos.
- `experimental.subagent_depth: 2`, que ya vive en la config global.
- Las reglas de proyecto en `goldfish.rules.json` y los estándares de `standards/`.

---

# Pendiente aprobado por el operador

Dos paquetes, decididos el 2026-11-12 tras leer las pérdidas del ADR. No son máquina de
las fases 1-4: son trabajo de fondo sobre el propio componente, y los dos tocan algo
que el componente ya hace y lo hace mal.

## PAQUETE A — Aprendizaje: hay que mejorarlo, en todo su alcance

Alcance: todo el subsistema de aprendizaje del componente —`verify.py:674-739`,
`.goldfish/journal.jsonl`, `.goldfish/learned.json`, `commands/goldfish-resolve.md`,
`commands/goldfish.md`—, no un parche sobre un síntoma.

**Estado actual, medido.**

| # | Deficiencia | Evidencia |
|---|---|---|
| A1 | El patrón se identifica por **texto libre**. `key = patron or hallazgo`, normalizado a minúsculas y sin más. Dos redacciones distintas del mismo problema son dos patrones, y ninguno llega al umbral. | `verify.py:705` |
| A2 | El diario lo escribe el **modelo**, no el código: "una línea JSON por hallazgo" en `goldfish-resolve.md:152`. Una línea mal formada se descarta en silencio. | `verify.py:698-704` |
| A3 | **Sin decaimiento.** Un patrón aplicado 3 veces hace un año sigue siendo promocionable para siempre. No hay ventana temporal. | `verify.py:722-725` |
| A4 | El destilado es **advisory**: el umbral de ruido existe pero nada lo aplica. `verify.py` no filtra por él y los comandos solo lo mencionan. | `verify.py:723-725`, `goldfish.md:85` |
| A5 | **Sin señal de calidad por lente.** Los datos para saber si `zoom-out` dispara falsos hay están (`contestado` por patrón), pero no se agregan por revisor. | `verify.py:708-721` |
| A6 | **Sin cierre del bucle de arreglo.** `/goldfish-resolve` re-verifica y exige que el contador `FALSE` baje, pero el resultado ("bajó" / "no bajó") no vuelve al diario. No se distingue un arreglo real de uno cosmético. | `goldfish-resolve.md:111-121` |
| A7 | **Sin versión de prompt.** El diario guarda `doc` y `ts`, no qué versión del comando produjo el hallazgo. Aprender con una versión y aplicar sobre la siguiente es basura. | `verify.py:712` |
| A8 | **Sin procedencia.** No se distingue lo aprendido en un repo de lo aprendido en el componente. Con el estado global del ADR esto se vuelve la pregunta central. | `verify.py:529-542` (reglas) vs `676-677` (estado) |

**Decisiones que necesita el operador antes de implementar.**

1. **Ámbito del aprendizaje**: ¿por repo, por operador, o del componente con contribución por repo? La pérdida 1 del ADR es exactamente esta pregunta. Si es por repo, el estado debe versionarse; si es del componente, hace falta un mecanismo de promoción controlado (una regla solo sube al universal cuando se demuestra en N repos, y alguien la firma).
2. **Identidad estable de hallazgo**: hash del (lente, ámbito normalizado, afirmación canónica) en lugar del texto. Es la base de A1, A5 y A7.
3. **Quién escribe el diario**: código, no modelo. A2 no se arregla pidiendo al modelo que lo haga mejor.
4. **Enforcement**: ¿`verify.py` filtra de verdad los patrones ruidosos, o el aprendizaje sigue siendo un aviso en un prompt? Sin enforcement, A4 no se cierra.

**Verificación**: un ciclo real sobre un repo con hallazgos repetidos, y comprobar que el mismo patrón redactado de dos formas agrega a uno, que un arreglo cosmético no cuenta como aplicado, y que un patrón antiguo deja de despacharse.

## PAQUETE B — Temperatura: un sistema, no un campo muerto

Alcance: los 11 agentes de `agents/` y la config global. Sustituye el `temperature: 0.1`
que hoy ignoran en V2.

**Diagnóstico.** Los 11 ficheros pinean `model: nvidia/stepfun-ai/step-5-preview`
(activo, con variantes propias de esfuerzo de razonamiento: `none`, `minimal`, `low`,
`medium`, `high`, `xhigh`, `max`) y llevan `temperature: 0.1`, campo V1 que V2 ignora
con aviso. No hay variantes declaradas en la config global (`~/.config/opencode/opencode.json`
solo tiene `mcp` y `experimental`).

**Diseño propuesto: cubos por intención, no un número por agente.**

| Cubo | Variante | Temperatura | Lentes |
|---|---|---|---|
| frío | `gf-cold` | 0.0 | `codebase-details` (verifica, no puede inventar), `synthesizer` (deduplica), `style` |
| templado | `gf-firm` | 0.2 | `comprehension`, `structural`, `implementation-readiness`, `elephant` (redacta) |
| cálido | `gf-warm` | 0.4 | `zoom-out`, `design-critic` |
| ardiente | `gf-hot` | 0.7 | `inventive-catalyst` (su valor es el pensamiento divergente), `skeptic` (contraataque) |

Cuatro cubos y no once números porque el nombre documenta la intención: `gf-hot` dice
por qué esa lente necesita margen. Los ids no colisionan con las variantes propias del
modelo.

**Riesgo, que hay que medir y no asumir.** No consta que el endpoint de NVIDIA respete
`body.temperature` en la petición. La variante se declara en
`providers.<provider>.models.<model>.variants[]` con su `body`, y en V2 los valores de
`request` a nivel de agente se Conservan pero **no se envían**: el único camino es la
variante. Medida: lanzar la misma lente dos veces con el mismo cubo y diffear la salida.
Si el proveedor ignora la temperatura, este paquete queda como no-op documentado con la
varianza medida, y la determinismo se recupera por prompt (instrucciones explícitas) y
por la deduplicación del sintetizador.

**Interacción**: las variantes de esfuerzo de razonamiento y la temperatura interactúan
en algunos proveedores. Combinar `gf-hot` con una variante de esfuerzo alto puede anular
el efecto buscado. Se mide cubo a cubo, no en bloque.

**Verificación**: por cubo, dos ejecuciones de la misma lente sobre el mismo documento;
varianza de hallazgos por debajo de un umbral que el operador fije. Y log sin avisos de
campo ignorado.
