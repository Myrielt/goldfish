# Análisis arquitectónico — Parte D

## Triggers de activación automática y seguimiento con modelos deficientes

> **Claim evaluado (literal del operador):** «el uso de triggers de activación
> automática permitiéndonos dar un mejor seguimiento a las tareas incluso con
> modelos deficientes que por x o y motivo no funcione de manera adecuada».
>
> **Método:** lectura directa de `/ruta/al/goldfish` con `read`/`grep`/`glob` y
> mediciones en shell (2026-12-03). Se leyó `concepts_brief.md` (Revisión 2) y
> `stateless_architecture_analysis_partC.md` como contexto; **no se modificó
> ninguno**. Donde algo no existe, se dice y se documenta cómo se buscó
> (Anexo).
>
> **Límite:** `stateless_architecture_analysis.md` no existía al escribir esto
> (`ls` → No such file or directory).

---

## 0. Adelanto del veredicto

El claim acierta en el **objetivo** (que un modelo flojo no pueda fingir
progreso) y falla en el **mecanismo**: hoy Goldfish no tiene base de datos ni
trigger, y los momentos que se quieren seguir son llamadas a herramientas y
escrituras de fichero, no escrituras SQL. Lo que ya contiene a un modelo débil
es el **control determinista** (`verify-hands.py` + gates + estado atómico), no
la activación automática. Un trigger de BD solo sería superior si varias rutas
de escritura independientes compartieran datos con integridad referencial o
fan-out; ese no es el caso medido hoy. El cierre obligatorio está al final.

---

## 1. Inventario de lo que ya hay

### 1.1 No hay base de datos de estado, ni hooks de git, ni CI, ni watcher

| Pieza | ¿Existe? | Evidencia / búsqueda |
|---|---|---|
| Base de datos para el estado de Goldfish | **No** | El estado son JSON/JSONL: `.goldfish/runs/<tema>.json` (`hands-run.py:139`, `:226-227`), `.goldfish/journal.jsonl` (`verify.py:676`), `.goldfish/learned.json` (`verify.py:677`), `loop_state.json` (`commands/goldfish-loop.md:36`). `grep -rn "sqlite"` en el kit → solo `hands-run.py:1014` (`TASK_DB_URL` para un subagente), no estado. `grep -rn "postgres"` → solo sondas del terreno (`verify-hands.py:363-386`) y el repo destino. |
| Hooks de git instalados | **No** | `ls .git/hooks` → solo `*.sample`; no existe `.git/hooks/pre-commit` ni `post-commit`. `install.sh` no copia nada a `.git/hooks` (`install.sh:26-38` lista lo que instala; `:43-100` lo copia). |
| CI | **No** | `ls .github` → No such file or directory en la raíz del kit. El único `.github` está dentro del repo de prueba `.goldfish/worktrees/test-dag/.github/`, que es el producto auditado, no Goldfish. |
| File watcher (`inotify`, `fswatch`, `watchdog`) | **No** | `grep -rniE 'inotify|fswatch|watchdog|file ?watch|polling'` sobre `*.py`, `*.sh`, `*.md` → 0 resultados. |
| Plugin/hook propio de OpenCode | **No en el kit** | `grep -rn "tool.execute\|session.idle\|session.created\|file.edited"` dentro del repo → 0 resultados. El kit instala comandos, agentes, scripts, estándares y contratos (`install.sh:26-38`), no plugins. |

**Matiz importante:** el harness sí expone hooks. En la config global de esta
máquina hay plugins que los usan: `~/.config/opencode/plugins/ecc-hooks.ts:9-13`
mapea `PreToolUse → tool.execute.before`, `PostToolUse → tool.execute.after`,
`Stop → session.idle`; los hooks concretos están en `ecc-hooks.ts:318`
(`file.edited`), `:358` (`tool.execute.after`), `:433` (`tool.execute.before`),
`:510` (`session.created`) y `:528` (`session.idle`).
`~/.config/opencode/plugins/session-ledger.ts:73` usa `tool.execute.after` y
`:90` `session.idle` para contar herramientas y escribir un ledger. Pero:
(a) no los instala Goldfish; (b) `~/.config/opencode/opencode.json` solo declara
el plugin `opencode-search`; (c) el fichero que produciría el ledger,
`~/.local/state/opencode/session-ledger.jsonl`, **no existe** en esta máquina.
Conclusión honesta: la capacidad existe en el harness, pero **no hay evidencia
de que esté activa** para Goldfish.

### 1.2 Lo automático que sí existe es interno al CLI, no un trigger de estado

| Mecanismo | Cuándo se dispara | Qué hace | Evidencia |
|---|---|---|---|
| Auto-reparación del runner | Al invocar `hands-run.py` | Si faltan funciones requeridas, copia el runner desde el kit y sale con código 2 | `hands-run.py:52-65` |
| Observador implícito | Al cerrar `report` o `merge` | Ejecuta `hands-observer.py --json` y guarda el resultado en el estado; si falla, lo ignora (observabilidad, no gate) | `hands-run.py:82-96`, llamado en `:612` y `:954` |
| `verify` al invocar el subcomando | Cuando el agente ejecuta `hands-run.py verify` | Lanza `verify-hands.py`, persiste filas/FALSE y devuelve 1 si hay FALSE | `hands-run.py:495-531` |
| Plan automático | Al invocar `start --auto-plan` | Genera tareas desde `git diff HEAD~5` filtrado por el glob del terreno | `hands-run.py:799-859` |
| Lanzamiento automático de agentes | Al invocar `dispatch` o `review` | `opencode run --standalone --agent … --auto`, con reintentos y timeout | `hands-run.py:1026-1027` y `:1031-1044`; `:1104-1105` |
| Gate de informe | Al invocar `report` | Rechaza escribir el informe si no hay corrida previa de `verify`; con `--force` lo permite pero lo registra como pendiente | `hands-run.py:538-546` |
| Gate de merge | Al invocar `merge-check` / `merge` | Bloquea si hay FALSE del lote, tareas fallidas o pendientes; en `merge`, si el gate agregado da FALSE, revierte la rama del run | `hands-run.py:660-692`, `:873-881`, `:931-945` |
| Destilado de aprendizaje | Solo con `verify.py --learn` | Recalcula `learned.json` desde el journal | `verify.py:785`, `:803`; `write_learned` en `:733-739` |

**Conclusión del inventario:** hoy no hay ningún disparador que observe una
escritura de estado y reaccione. Lo que hay son **comandos que el agente debe
invocar** y que, cuando se invocan, ejecutan controles deterministas. La
activación automática que existe es de dos clases: (a) efectos internos del CLI
(observer, verify, plan), y (b) lanzamiento de agentes en `dispatch`/`review`,
que es justamente la clase peligrosa para un modelo débil.

---

## 2. Qué es un «trigger» aquí y en qué momento ocurren las tareas

### 2.1 Cuatro clases, con alcances distintos

| Clase | Se dispara con | Ve… | ¿Existe hoy? |
|---|---|---|---|
| (a) Trigger de BD | `INSERT`/`UPDATE`/`DELETE` en la misma base | Solo mutaciones que pasan por esa base | No hay base de estado; por tanto, no |
| (b) Hook de fichero/git | `pre-commit`, `post-commit`, `post-checkout` | Commits, checkouts, a veces ficheros staged | No instalado |
| (c) Hook/plugin del harness | `tool.execute.before/after`, `file.edited`, `session.idle`, `session.created` | Llamadas a herramientas, ediciones de fichero, ciclo de sesión | Capacidad en el harness; el kit no instala ninguno |
| (d) Job de CI | Push/PR en el remoto | Lo que llega al remoto, después del push | No hay CI en el kit |

### 2.2 ¿En qué momento ocurren las tareas que se quieren seguir?

Ocurren en la sesión, mientras el agente trabaja:

- llamadas a herramientas (`edit`, `write`, `bash`) — las ve (c) y no las ve (a);
- escrituras de estado (`task`, `verify`, journal, informe) — las ve (c) y las
  vería (a) solo si todas pasaran por la BD;
- cambios de fase del loop (`review|resolve|espera`) — los escribe el modelo en
  `loop_state.json` (`commands/goldfish-loop.md:39-44`); los ve (c), no (a);
- commits — los ve (b) y (c), no (a) salvo que el commit escriba en la BD.

Un trigger de BD **no llega a ver nada de esto hoy** porque no hay BD. Aunque se
añadiera una, seguiría sin verlo mientras los escritores sigan escribiendo
ficheros.

### 2.3 Los escritores actuales son varios y escriben ficheros, no SQL

| Escritor | Qué escribe | Evidencia |
|---|---|---|
| `verify.py` | `learned.json` (destilado del journal) | `verify.py:733-739` (`dest.write_text` en `:738`) |
| `verify.py` | informes JSON de verificación | `verify.py:839`, `:854` |
| `hands-run.py` | estado del run, atómico tmp→replace | `hands-run.py:263-268` |
| `hands-run.py` | evidencia JSON del run | `hands-run.py:300-304` |
| `hands-run.py` | marcadores de tarea | `hands-run.py:457-470` |
| `hands-run.py` | informe Markdown | `hands-run.py:604` |
| `hands-run.py` | meta del enjambre | `hands-run.py:654`, `:686-690` |
| `hands-run.py` | terreno auto-detectado | `hands-run.py:792-794` |
| El modelo, siguiendo `/goldfish-resolve` | una línea JSON en `.goldfish/journal.jsonl` | `commands/goldfish-resolve.md:156-161` |
| El modelo, siguiendo `/goldfish-loop` | `loop_state.json` | `commands/goldfish-loop.md:33-44` |

Son **10 rutas de escritura de código** (siete en `hands-run.py`, tres en
`verify.py`) más dos que escribe el modelo (`journal.jsonl` y `loop_state.json`),
en tres ejecutores distintos (dos herramientas Python, el agente vía shell y el
comando de loop). Un trigger de BD solo vería las que se reescribieran para usar
la BD.

### 2.4 Coste de forzar un único camino de escritura

Para que un trigger de BD viera **todas** las mutaciones habría que:

1. Definir esquema para runs, tareas, filas de verify, evidencia, journal,
   `learned`, `loop_state` y meta de enjambre.
2. Reescribir las rutas de la tabla anterior para que escriban en la BD
   (incluido `verify.py:738` y `hands-run.py:263-268`).
3. Reescribir las instrucciones del modelo que hoy dicen «append una línea
   JSON» (`commands/goldfish-resolve.md:156-161`) y «reescribe
   `loop_state.json`» (`commands/goldfish-loop.md:33-44`) para que usen un
   cliente/CLI de BD. Un modelo débil tiene **más** formas de fallar aquí que
   con `echo >> fichero`.
4. Añadir migraciones, backup/restore, locking, observabilidad y un operador que
   no es DBA. El propio `concepts_brief.md:29` ya enumera esa deuda para un
   cambio menor (stamping); una BD completa la multiplica.
5. Mantener el journal como fuente de verdad o convertirlo en tabla; si se
   convierte, `learn()` (`verify.py:683-731`) y `write_learned` se reescriben.

Coste estimado: no es «un trigger»; es un cambio de almacén y de contrato de
escritura en todo el flujo. La alternativa de un **único CLI de escritura**
mantiene el mismo objetivo (una sola puerta con validación) sin esquema, sin
migraciones y sin servidor.

---

## 3. Activación vs control: dos claims distintos

El enunciado mezcla dos cosas que tienen efectos opuestos sobre un modelo débil.

### 3.1 Activación automática: que algo **empiece** trabajo solo

Es lo que hoy hace `dispatch`/`review`: lanza un agente con `--auto` y reintentos
(`hands-run.py:1026-1027`, `:1031-1044`, `:1104-1105`). También sería activación
un trigger que, al detectar «tarea pendiente», arrancara otro agente o
continuara el loop sin intervención.

Por qué **empeora** a un modelo débil:

- **Bucles y cascadas:** un modelo que falla y se relanza solo consume tiempo y
  tokens sin una señal nueva; el reintento ya existe y está acotado
  (`max_retries`, timeout de 600 s en `hands-run.py:1033`), pero un trigger de
  activación añadiría otra capa de reintento.
- **Acciones sin supervisión:** el repo ya tiene un incidente medido: un agente
  «se salió de su marco» y borró una rama/worktree del operador
  (`ADR/003-limites-operativos.md:5-13`). La respuesta del repo fue **limitar**
  el alcance y prohibir lo destructivo (`ADR/003-limites-operativos.md:16-26`),
  no darle más autonomía.
- **Contradice una decisión de diseño:** `/goldfish-loop` prohíbe auto-continuar:
  «al terminar una ronda, **para**. No empieces la siguiente sin que el operador
  lo pida» (`commands/goldfish-loop.md:147-151`). Un trigger de activación
  automática iría en contra de esa regla.
- **El coste de un falso positivo es asimétrico:** activar de más cuesta
  acciones no supervisadas; activar de menos cuesta una pregunta. El repo elige
  la pregunta (`commands/goldfish-loop.md:147-151`).

### 3.2 Control automático: que algo **impida** un estado inválido

Es lo que sí contiene a un modelo débil, y ya existe:

- `report` no se escribe sin `verify` previo (`hands-run.py:538-546`).
- `merge-check` bloquea si hay FALSE del lote, tareas fallidas o pendientes
  (`hands-run.py:660-692`); `merge` revierte si el gate agregado da FALSE
  (`hands-run.py:931-945`).
- `verify-hands.py` devuelve exit 1 si hay cualquier FALSE
  (`verify-hands.py:629`).
- En modo emergencia se apagan los gates de consenso pero **nunca** el gate
  determinista del terreno (`commands/hands.md:47-52`).
- En el loop, si un arreglo no baja el contador de FALSE, se revierte
  (`commands/goldfish-loop.md:111-119`).
- Un fallo real quedó registrado y cerrado con un control: «report escrito antes
  de verify; gate determinista no corrió» → control «report exige verify previo»
  (`.goldfish/fallos.jsonl`, F-001).

**Evaluación separada:**

| Claim | Efecto en modelo débil | ¿Lo resuelve un trigger? |
|---|---|---|
| «Activación automática da mejor seguimiento» | Negativo o neutro: más acciones sin supervisión, cascadas, coste | No; un trigger de activación **agrava** el fallo |
| «Seguimiento/control automático da mejor seguimiento» | Positivo: impide marcar done/mergear sin evidencia | Sí, pero el control ya es determinista; un trigger solo asegura que **se ejecute** |

La parte defendible del claim es la segunda. La primera no se sostiene con la
evidencia del repo.

---

## 4. Seguimiento con modelos débiles: qué impide mentir hoy

### 4.1 El mecanismo determinista que ya existe

| Control | Qué impide | Evidencia |
|---|---|---|
| Veredictos con evidencia | Que una afirmación sin prueba pase por hecho: cada fila es `FALSE`, `STALE`, `UNVERIFIABLE`, `N/A` o `VERIFIED`, con resultado y evidencia | `verify-hands.py:128`, `:189-194`; filas de ejemplo en `.goldfish/runs/test-dag.verify.json` (p. ej. `impresion_prohibida: FALSE`, evidencia `crates/api/src/logging.rs:85`) |
| Checks del terreno | Mentir sobre tests, migraciones, rama, árbol sucio, impresiones, frescura del artefacto, ficheros prohibidos | `verify-hands.py:264-306` (frescura), `:341-361` (git), `:363-386` (DB), `:390-403` (migraciones), `:407-443` (suite), `:466-488` (`no_toca`) |
| Exit code | Que un FALSE se ignore en un gate | `verify-hands.py:629` (`return 1 if n_false else 0`) |
| Estado atómico | Que un estado a medias se lea como válido | `hands-run.py:263-268` (tmp→replace) |
| Idempotencia de tareas | Que repetir una marca la duplique o la reescriba sin querer | `hands-run.py:463-467` |
| Informe sin verify | Que el artefacto de cierre adorne hechos vacíos | `hands-run.py:538-546` |
| Convergencia | Que un run se declare `convergido` con FALSE o pendientes | `hands-run.py:607-608` |
| Merge | Que se mergee un lote con FALSE, tareas fail o integración no válida | `hands-run.py:660-692`, `:873-881` |
| Memoria del loop | Que se reabran hallazgos ya settled o se repita churn | `commands/goldfish-loop.md:92-101` |

### 4.2 El hueco real no es falta de trigger, es falta de **invocación**

Un modelo débil puede:

1. no llamar a `hands-run.py task` y decir en el chat que terminó;
2. llamar a `task --estado done` sin evidencia: el comando solo escribe un
   marcador y actualiza el estado (`hands-run.py:457-492`), no exige prueba;
3. no llamar a `verify` ni a `report`, y saltarse el gate;
4. escribir una línea falsa en `journal.jsonl` (el journal lo escribe el modelo,
   `commands/goldfish-resolve.md:156-161`);
5. usar `report --force` para cerrar sin verify (queda registrado como pendiente,
   pero cierra; `hands-run.py:538-546`).

Los checks deterministas solo actúan **si se ejecutan**. El gate de `report`
obliga a un verify previo, y el de `merge` obliga a un gate agregado, pero nada
obliga a llamar a `report` o `merge` antes de commitear. El commit lo hace el
agente/operador (`commands/hands.md:305-309`), y no hay hook que lo ate al gate.

**Qué añadiría un trigger de BD:** nada que no exista ya, salvo que se
restrinjan las escrituras a la BD. Un trigger podría rechazar un `UPDATE` de
tarea a `done` sin fila de verify, o registrar cada transición. Pero:

- la verdad no está en la transición, está en `verify-hands.py` (tests, git,
  migraciones, ficheros); el trigger tendría que **llamar** al mismo gate;
- para ver la transición, la escritura debe pasar por la BD; hoy no pasa;
- la misma regla se implementa como `CHECK`/validación en un CLI de escritura o
  como hook `pre-commit`, sin esquema ni servidor.

**Conclusión:** el problema del modelo débil se resuelve con **verificación
determinista + un punto de enforcement** (hook o CLI único), no con triggers de
BD. El trigger es un mecanismo de transporte; la verdad la siguen poniendo los
checks.

### 4.3 Coste de ejecutar el gate en cada escritura

Medido en esta máquina: `python3 scripts/verify-hands.py --terreno
reference/terrenos/rust-demo.json` tardó **8,2 s** (sondas del terreno
sobre `/ruta/al/proyecto`; sin `--test-log` ni
`--migrations-applied`, por lo que varias filas salen UNVERIFIABLE). Ejecutar
ese gate en cada escritura de estado sería desproporcionado; la cadencia
correcta es cierre de bloque o `pre-commit`, no «cada write».

---

## 5. Alternativas sin BD

| Alternativa | Qué cubre | Coste | Límite | ¿Requiere BD? |
|---|---|---|---|---|
| **Hook `pre-commit`** que ejecute `verify-hands.py` y/o compruebe que el run tiene verify | Impide commitear con FALSE o sin gate; es el punto donde el trabajo sale del worktree | ~10-20 líneas de shell + copiarlo en `install.sh`; sin dependencias | Solo ve commits, no llamadas a herramientas | **No** |
| **Plugin/hook del harness** (`tool.execute.after`, `file.edited`, `session.idle`) | Ve cada llamada/edición; puede ejecutar el gate o registrar progreso al cerrar | ~50-100 líneas TS; API de hooks no versionada (`docs/designs/telemetry-self-improvement.md:107-109`) | Riesgo de romperse con updates del harness; no debe lanzar agentes | **No** |
| **CLI único de escritura** (`goldfish-state`) con validación de transiciones | Una sola puerta para task/verify/report; rechaza `done` sin evidencia y estados inválidos | ~100-150 líneas Python; reescribe las rutas de escritura | Solo funciona si los agentes lo usan; se refuerza con hook | **No** |
| **File watcher** (`inotify`/`fswatch`) | Reacciona a cambios de fichero | ~20 líneas, pero gate de 8,2 s por evento; ruido y plataforma | Coste alto, falsos positivos, no portable | **No** |
| **Job de CI** | Verifica lo pusheado | Config de CI + remoto | Llega tarde: después del push; no sigue la sesión | **No** |
| **SQLite local** (no central) | ACID, triggers, consultas; un fichero | ~200+ líneas + migración de escritores + backup | Sigue exigiendo rutar todas las escrituras; resuelve concurrencia, no la verdad | **No** (pero es el paso previo si algún día hay volumen) |
| **BD central con triggers** | Multi-escritor, integridad, fan-out, auditoría transaccional | Esquema, migraciones, pool, backup, locking, SPOF, operador no-DBA | Solo paga si hay varios escritores/consumidores reales | **Sí** |

### 5.1 La más simple que cubre el caso real

El caso real es: «un modelo débil dice que terminó y no hay evidencia». El punto
donde eso se convierte en daño es el **commit** (el trabajo sale del worktree) y
el **cierre del run** (se declara convergido). La alternativa mínima:

1. **`pre-commit`** que ejecute `verify-hands.py` sobre el terreno y falle con
   FALSE; y que compruebe que el run tiene `verify.rows` no vacío. ~15 líneas,
   sin BD.
2. **CLI único** para las transiciones de estado (`task done` exige una fila de
   verify o un `--evidence`), ~100 líneas, sin BD.
3. Si se quiere aviso **durante** la sesión, un plugin `tool.execute.after`
   **debounced** que ejecute el gate cada N ediciones o al `session.idle`; nunca
   que lance un agente.

Eso cubre el 100% del caso declarado con dos piezas locales. Un trigger de BD
añade esquema, migración y servidor para el mismo resultado, y encima no ve las
escrituras actuales.

---

## 6. Contra-análisis honesto: cuándo los triggers de BD sí son superiores

### 6.1 El escenario donde ganan

Los triggers de BD son superiores cuando se cumplen **a la vez**:

1. **varias rutas de escritura independientes** (varios servicios, SQL directo,
   migraciones, un segundo consumidor) que no pasan por la capa de aplicación;
2. **integridad referencial entre entidades** (una venta toca stock, saldo,
   cupo, puntos, caja y auditoría en la misma transacción);
3. **fan-out transaccional** a varios consumidores (outbox, auditoría,
   proyecciones) que debe ser atómico con la escritura;
4. **concurrencia real** y volumen donde un lock de fichero o un append no
   bastan.

El propio repo tiene un ejemplo aceptado de esto, pero **en el producto
auditado, no en Goldfish**: `.goldfish/worktrees/test-dag/docs/adr/0001-invariantes-en-triggers-postgres.md`
decide que las invariantes de negocio vivan en triggers de PostgreSQL porque
«Rust solo orquesta» y una transacción abierta desde Rust «protege solo a quien
escribe por Rust; SQL directo, otra migración o un segundo servicio podrían
romper la invariante» (`:18-29`). Los triggers están en
`migrations/sql/001_initial_schema.sql:591-682`. Ese es exactamente el escenario
de la tabla: múltiples rutas de escritura sobre las mismas tablas.

Pero incluso allí el ADR asume un límite: la lógica es invisible para
`cargo test -p domain` y solo se verifica con tests de integración sobre
PostgreSQL real (`0001-...:34-36`). Es decir, **el trigger no sustituye a la
verificación**; la complementa.

### 6.2 ¿Es el escenario de Goldfish hoy?

No, con los números medidos:

| Dimensión | Estado medido | ¿Justifica trigger de BD? |
|---|---|---|
| Escritores del mismo estado | 10 rutas de código + 2 del modelo, pero **secuenciales** y sobre ficheros; el estado de un run lo escribe un proceso a la vez | No |
| Concurrencia | `dispatch` lanza subagentes con `subprocess.run` bloqueante en un `for` (`hands-run.py:1031-1033`; confirmado en Part C §3.3); worktrees aislados; estado del run escrito por el padre | No |
| Consumidores | 1: el CLI/agente que lee los JSON; no hay dashboard, ni segundo servicio, ni outbox | No |
| Volumen | 142 líneas de estado en este repo: 4 eventos de journal, 5 líneas de `learned`, 132 líneas de `loop_state`, 1 línea de `fallos` (`wc -l`); 1 run y 6 ficheros en `.goldfish/runs/` | No |
| Integridad referencial | No hay relaciones entre tablas; cada run es un JSON autocontenido; el journal es append-only | No |
| Máquinas/operadores | 1 máquina, 1 operador (Part C §3.3 y C.5) | No |
| Frecuencia de escritura | ~1 escritura por tarea/bloque (minutos), no escrituras/s | No |

### 6.3 Condición medible que lo justificaría

Para **triggers de BD** (no solo una BD) haría falta, en una ventana de 30 días:

- **(a)** ≥2 procesos **independientes** escribiendo el **mismo** estado de forma
  concurrente (no secuencial), y ≥1 pérdida de actualización o lectura corrupta
  medida por cada 100 runs; **y**
- **(b)** ≥3 consumidores independientes (no el mismo CLI) que necesiten
  fan-out transaccional o integridad entre ≥3 tipos de entidad; **o** ≥2 rutas
  de escritura que no puedan pasar por el CLI (SQL directo, segundo servicio).

Para una **BD central** (en vez de SQLite local con triggers) habría que añadir:

- **(c)** ≥100.000 eventos o ≥10 MB de estado y p95 de consulta >1 s (Part C
  midió 100k → 1,23 s y 11,4 MB; hoy hay 4 eventos); **o**
- **(d)** ≥2 máquinas u operadores escribiendo el mismo estado; **o**
- **(e)** ≥10 escrituras/s sostenidas.

Estado actual: **0 de (a)-(e)**. La regla de decisión es: mientras no se mida
(a) junto con (b), la respuesta correcta es no introducir BD; y mientras no se
mida (c) o (d) o (e), ni siquiera una BD central. Si algún día se cumple (c),
empezar por SQLite local, no por Postgres/Redis.

---

# CIERRE OBLIGATORIO — PARTE D

## D.1 Veredicto en 3 líneas

1. El claim acierta en el objetivo —que un modelo flojo no pueda fingir progreso—
   pero no en el mecanismo: hoy no hay BD ni trigger, y los momentos a seguir son
   llamadas a herramientas y escrituras de fichero, no escrituras SQL.
2. Lo que ya contiene modelos débiles es el control determinista
   (`verify-hands.py:128, :629`, gates de `report`/`merge`, estado atómico), no
   la activación; la activación automática de agentes ya causó un incidente
   (`ADR/003-limites-operativos.md:5-13`) y el loop prohíbe auto-continuar
   (`commands/goldfish-loop.md:147-151`).
3. Un trigger de BD solo sería superior si varias rutas de escritura
   independientes compartieran datos con integridad referencial o fan-out; hoy
   hay 10 rutas de escritura de código secuenciales sobre ficheros, 142 líneas
   de estado y 0 concurrencia. La alternativa mínima es `pre-commit` + CLI
   único; no requiere BD.

## D.2 Tabla claim → realidad → mecanismo → alternativa → ¿BD?

| Claim | ¿Real hoy? | Mecanismo actual | Alternativa mínima | ¿Requiere BD? |
|---|---|---|---|---|
| «Triggers automáticos dan seguimiento hoy» | **No** | Comandos que el agente invoca (`hands-run.py:495-531`, `:534-617`) | Hook `pre-commit` o plugin del harness | **No** |
| «Un modelo débil no puede mentir del progreso» | **Parcial** | `verify-hands.py` (veredictos + exit 1), gates de `report`/`merge`, estado atómico (`hands-run.py:263-268`, `:538-546`, `:660-692`) | CLI único con transiciones validadas + hook | **No** |
| «La activación automática mejora a un modelo débil» | **No; riesgo** | `dispatch`/`review` lanzan `--auto` con reintentos (`hands-run.py:1026-1027`, `:1104-1105`); incidente en `ADR/003:5-13`; loop con turn-taking (`goldfish-loop.md:147-151`) | Automatizar solo checks deterministas, no agentes | **No** |
| «Un trigger de BD vería todas las mutaciones» | **No** | 10 rutas de código + 2 del modelo escriben ficheros (`verify.py:738`, `hands-run.py:263-268`, `:304`, `:469`, `:604`, `:654`, `:690`, `:794`; journal en `goldfish-resolve.md:156-161`) | Un solo CLI de escritura | **No (hoy)** |
| «Auditoría transaccional / fan-out multi-consumidor» | **No** | Journal append-only + filas JSON de verify; 1 consumidor | SQLite local o log append + índice | **Solo si se mide (a)+(b)** |
| «Integridad referencial entre entidades» | **No** | JSON autocontenido por run; sin relaciones | Validación de esquema en el CLI | **Solo si ≥3 entidades y ≥3 consumidores** |

## D.3 Condición medible que forzaría el cambio

Introducir **triggers de BD** solo si, medido en 30 días, se cumple **(a)** ≥2
procesos independientes escribiendo el mismo estado concurrentemente y ≥1
pérdida/corrupción por cada 100 runs, **y (b)** ≥3 consumidores independientes
con necesidad de fan-out transaccional o ≥2 rutas de escritura que no puedan
pasar por el CLI. Introducir además una **BD central** solo si se cumple **(c)**
≥100k eventos o ≥10 MB con p95 de consulta >1 s, **o (d)** ≥2 máquinas/operadores,
**o (e)** ≥10 escrituras/s sostenidas. Hoy: 4 eventos, 142 líneas, 1 run, 1
máquina, 1 operador, 0 concurrencia, 1 consumidor → **0 de las cinco**. La
respuesta correcta hoy es un hook `pre-commit` y un CLI único de escritura, no
un trigger de BD.

---

## Anexo — Cómo se buscó lo que no aparece

- **Sin hooks de git:** `ls .git/hooks` → solo `*.sample`; no hay `pre-commit`,
  `post-commit` ni `post-checkout` reales. `install.sh:26-38` no los menciona.
- **Sin CI:** `ls .github` en la raíz → No such file or directory. El único
  `.github` vive en `.goldfish/worktrees/test-dag/`, repo de prueba del producto.
- **Sin watcher:** `grep -rniE 'inotify|fswatch|watchdog|file ?watch|polling'`
  sobre `*.py`, `*.sh`, `*.md` → 0 resultados.
- **Sin plugin propio:** `grep -rn "tool.execute\|session.idle\|session.created\|file.edited"`
  en el repo → 0 resultados. Los plugins existen en
  `~/.config/opencode/plugins/` (`ecc-hooks.ts`, `session-ledger.ts`), pero no
  los instala el kit; `opencode.json` solo declara `opencode-search`; el ledger
  `~/.local/state/opencode/session-ledger.jsonl` no existe → no hay evidencia de
  que corran.
- **Sin BD de estado:** `grep -rn "sqlite"` → solo `hands-run.py:1014`
  (`TASK_DB_URL` de un subagente) y menciones en `concepts_brief.md`;
  `grep -rn "postgres"` → solo sondas del terreno (`verify-hands.py:363-386`),
  descriptores (`reference/terrenos/*.json`) y el repo destino. No hay
  `psycopg`/`sqlite3` para el estado de Goldfish.
- **Sin estado global del ADR:** `ls ~/.config/opencode/goldfish/state` → No such
  file or directory; `verify.py:676-677` sigue apuntando a `.goldfish/`. El ADR
  lo declara propuesto (`docs/ADR-agnostico-global.md:60-67`).
- **Escritores:** `grep -n "write_text\|\.write("` sobre `scripts/hands-run.py`
  y `verify.py` → 10 rutas de código reales (tabla §2.3), más el journal y
  `loop_state.json` que escribe el modelo.
- **Gate medido:** `time python3 scripts/verify-hands.py --terreno
  reference/terrenos/rust-demo.json` → 8,2 s (sondas del terreno; sin
  `--test-log` ni `--migrations-applied`).
