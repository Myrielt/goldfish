# Análisis: arquitectura stateless de Goldfish — mantener vs. cambiar

- **Fecha**: 2026-12-03
- **Alcance**: repo `/ruta/al/goldfish` (kit de gobernanza para agentes IA; `README.md:1`)
- **Método**: lectura de ADRs, código y comandos; glob/grep para verificar ausencias. Todas las
  afirmaciones llevan `file:line`. Donde se afirma "no existe X", se indica el patrón buscado y
  el resultado. `concepts_brief.md` se leyó solo como contexto (lo actualiza otro proceso en
  paralelo; no se tocó).
- **Naturaleza**: contraste con evidencia, no lluvia de ideas.

---

## 0. Veredicto (adelantado)

**Mantener stateless.** La arquitectura actual —estado en ficheros JSON por run/repo, sin
servidor, sin BD, sin migraciones— está fijada en decisiones explícitas (`ADR/002`, `ADR/003`,
`docs/ADR-agnostico-global.md`), verificada por gates deterministas
(`scripts/verify-hands.py:264-387`) y medida a escala pequeña (1 run real, 4 eventos de
diario). Un cambio a BD global/centralizada añade ~10 dimensiones operativas nuevas
(motor, migraciones, locking multi-agente, backup, observabilidad, auth…), modos de fallo
nuevos (corrupción, divergencia BD↔JSON, migración a medias) y rompe la propiedad que hace
auditable al sistema: **el artefacto auditado es el repo**.

**Condición medible que forzaría el cambio**: medición reproducible de que un mecanismo
existente se cae con el volumen real —p. ej. `verify-hands.py --json` o el destilado de
`learned.json` sobre >10.000 hallazgos tardando >10 s de forma sostenida, o necesidad
demostrada de consultas agregadas cross-repo que `jq`/SQLite embebido no resuelvan— **más**
un operador dedicado que no sea la misma persona que opera el kit.

---

## 1. Investigación obligatoria

### 1.1 El ADR: corrección honesta al supuesto de partida

El encargo suponía "el ADR que fijó la arquitectura stateless (probablemente ADR-001)".
Verificado: **no existe ningún ADR cuyo texto diga "stateless"**.

- `grep -i "stateless"` en todo el repo → 4 resultados, **todos en `concepts_brief.md`**
  (líneas 27, 29, 133, 162). Es la atribución del enjambre de revisores, no texto de un ADR.
- `ADR/001-baseline-first.md` es "Baseline medible antes de andamiaje"
  (`ADR/001-baseline-first.md:1`, contexto `:3-4`): decide separar Etapa 0a (medir) de 0b
  (andamiaje), no la estrategia de estado.
- El índice `ADR/README.md:5-13` lista 7 ADRs (001–007), pero en disco solo hay 3 ficheros
  (glob `**/ADR-0*.md` → `001`, `002`, `003`; los nombres 004–007 del índice no tienen
  fichero). Además el índice llama a 003 "Gate --partial" mientras el fichero real es
  `ADR/003-limites-operativos.md` ("Límites operativos"). El índice está por delante del árbol.

Los ADRs que **sí** codifican la arquitectura de estado, por contenido:

| ADR | Fija | Evidencia |
|---|---|---|
| `ADR/002-dispatch-subagents.md` | Paralelismo con aislamiento: worktree por sub-agente, partición determinista round-robin, tracking en `.goldfish/runs/<tema>.subagentes.json` | `ADR/002:7-13`; consecuencias "Aislamiento real (git worktree)" `:24` |
| `ADR/003-limites-operativos.md` | Límites duros: el agente solo escribe en el repo fuente y en `/tmp` desechable; fail-fast antes de crear worktree; no destructivo | `ADR/003:16-25` |
| `docs/ADR-agnostico-global.md` | **Estado fuera del repo auditado, por repo**: `journal.jsonl`, `learned.json`, `loop_state.json` → `~/.config/opencode/goldfish/state/<clave>/`, siendo `<clave>` derivada de la ruta absoluta del repo; precedencia local-gana | `:60-67` |

Resumen del ADR-agnostico-global (el más cercano a una "decisión de estado"):

- **Contexto** (`:8-47`): goldfish escribía dentro del repo que audita (`verify.py:676-677`,
  `loop_state.json`), lo que obligaba a un paso de instalación por proyecto y producía el
  falso hallazgo "no existe `<repo>/.goldfish/verify.py`".
- **Decisión** (`:49-75`): componente base global (`~/.config/opencode/goldfish/`), override
  local, **estado por repo fuera del árbol auditado**, "sin instalación por proyecto".
- **Consecuencias** (`:77-109`): gana portabilidad total; **pierde** versionado del estado
  con el proyecto (`:93-94`); riesgo bajo porque "es cambio de rutas… la lógica de verify.py
  no se toca" (`:105-106`).
- **Estado real**: el documento se declara "propuesto" (`:3`) y su Fase 1 **no está
  implementada en código**: `grep "state_dir\|GOLDFISH_HOME"` sobre `*.py` → 0 resultados; las
  únicas 3 apariciones de `GOLDFISH_HOME` están en el propio ADR (`:117-118`, `:142`), y
  `verify.py:676-677` sigue apuntando a `.goldfish/journal.jsonl` / `.goldfish/learned.json`.

Conclusión de esta sección: la arquitectura stateless no la fija un ADR con esa palabra; la
fijan (a) la ausencia total de código de BD o servidor en el repo, (b) ADR-002/003
(aislamiento por worktree, no-destructivo), y (c) el ADR-agnostico-global, que lleva el estado
**fuera del repo auditado pero sigue siendo local por repo** — sigue siendo stateless, solo
más limpio.

### 1.2 Mecanismos de estado actuales, clasificados

| # | Mecanismo | Qué guarda | Quién escribe | Dónde vive | Atómico | Trayectoria |
|---|---|---|---|---|---|---|
| 1 | Run state `.goldfish/runs/<tema>.json` | tema, terreno, worktree, base_commit, tareas, gates, norte, historial | `save_state()` desde cualquier subcomando | `RUNS = PROYECTO/.goldfish/runs` (`hands-run.py:139`), comentario "SOBREVIVE al worktree" | **Sí**: tmp→replace (`:266-268`) | hasta que el operador lo borra; sobrevive al worktree (`:223-224`) |
| 2 | `load_state()` | — | lector; lista runs conocidos si no existe (`:254-260`) | — | — | — |
| 3 | Marcadores `<tema>.task-<id>.<estado>` | idempotencia por tarea | CLI (`:230-231`, `:469`) | repo | no (marcador de existencia) | por tarea |
| 4 | Evidencia `<tema>.evidencia.<id>.json` | resultado de dispatch, review… | `escribir_evidencia` (`:301-304`) | repo | no | por run |
| 5 | `loop_state.json` | `ronda_actual`, `max_rondas`, `hallazgos_settled`, `fixes_aplicados`, `historial`, `fase`; también `norte.*` (`goldfish-elephant.md:64-66`) | el agente del loop, por protocolo | repo (`.goldfish/`; `goldfish-loop.md:36`) | no | por ciclo; "es la memoria del ciclo" (`:43-44`) |
| 6 | `journal.jsonl` | una línea JSON por hallazgo resuelto | el agente de `/goldfish-resolve` (`goldfish-resolve.md:156`) | repo (`verify.py:676`) | append-only | 4 eventos hoy (medido) |
| 7 | `learned.json` | destilado: asentados / promocionables / ruidosos | `verify.py --learn`, determinista (`verify.py:733-739`) | repo (`verify.py:677`) | no, **derivable** del diario | se regenera |
| 8 | `progreso.jsonl` | eventos append-only del run | runner (`hands-run.py:307`, `:1130`) | repo | append-only | por run (`OBSERVABILITY.md:1-26`) |
| 9 | `fallos.jsonl` | registro de fallos con causa raíz y prueba de regresión | protocolo documentado (`docs/designs/hands-paralelismo-interno.md:171-194`) | repo | append-only | 1 línea hoy |
| 10 | Salidas `--json` de gates | filas VERIFIED/STALE/FALSE/UNVERIFIABLE/N/A | código (`verify-hands.py:626`; `verify.py:839,854`) | ruta que se pase (típicamente `/tmp`) | no | por gate |
| 11 | Terrenos versionados | descriptor v2: fuentes, suite, migraciones, db | operador (una vez por repo) | catálogo del kit + override | no (JSON plano) | contrato largo plazo (`verify-hands.py:198-219`) |
| 12 | `baseline-*.json` | mediciones Etapa 0 | `measure-baseline.py` | `.goldfish/baseline/` | no | histórico |

Clasificación por rol: **estado de ejecución** (1–4, 8: run en curso, reanudable),
**estado de ciclo** (5: memoria entre rondas), **estado de aprendizaje** (6, 7, 9: memoria
entre ciclos), **contratos** (11: no es estado, es especificación), **observabilidad**
(10, 12).

Dos propiedades de diseño que salen de las líneas, no de la prosa:

- El estado se ancla al **repo**, no al cwd ni al worktree: `_proyecto()` busca el ancestro
  más cercano con `.goldfish/runs` y usa `git rev-parse --git-common-dir`, con el comentario
  "el estado debe ser uno, no uno por worktree" (`hands-run.py:112-119`); igual en
  `verify-hands.py:66-78`.
- El estado se guarda **fuera del worktree a propósito**: comentario medido el 2026-11-13,
  "borrar el worktree borraba el estado y con él la historia de runs"
  (`hands-run.py:223-224`), y `esta_colgado()` detecta el run que perdió su worktree
  (`:247-251`).

### 1.3 Escrituras atómicas: recuento honesto

Buscado `\.replace\(|os\.replace|os\.rename|NamedTemporary|\.tmp` en `*.py`: **1 sitio**
atómico real — `save_state` (`hands-run.py:266-268`), con el comentario "atómico: un estado a
medias no es estado". El resto de escrituras de estado son `write_text` directo:
`verify.py:738` (learned.json), `verify-hands.py:626`, `hands-observer.py:321`,
`hands-run.py:304/469/654/690/794`, `measure-baseline.py:130-134/716/725`,
`verify.py:839/854`. En `.sh` y `.md`: 0 patronos tmp→mv (grep sin resultados).

Lectura honesta: la atomicidad llega **donde importa** (el estado de run, que se reescribe
entero en cada transición). `learned.json` es derivable del diario (regenerable con
`verify.py --learn`), el diario y `progreso.jsonl` son append-only, y los informes se
regeneran. Un write parcial en esos ficheros degrada, no corrompe: el fallo real es
acotado y local. Esto es una propiedad del modelo de ficheros que una BD no regala
gratis — una BD **sí** tiene que resolver atomicidad, WAL y recuperación para todo.

### 1.4 Estado "global" ya existe, y no es una BD

`docs/ADR-agnostico-global.md:60-67` ya resolvió la queja que suele motivar una "BD global":
el estado vive fuera del árbol auditado, en `~/.config/opencode/goldfish/state/<clave>/`,
con `<clave>` derivada de la ruta del repo (`:145` muestra el `sha1sum` de `$PWD`), override
local, precedencia local-gana. Es estado **global-por-máquina, local-por-repo** — sin
servidor, sin esquema, sin locking. Y su propia verificación incluye
"`git status` del repo auditado limpio tras un ciclo" (`:166`).

El instalador refuerza el modelo: `doctor` compara fuente↔instalado por sha
(`install.sh:157-191`), `--uninstall` dice "El estado de los proyectos (.goldfish/) no se
toca: es trabajo, no instalación" (`install.sh:153`), y `check-project` detecta copias
del flujo dentro del proyecto como deriva (`install.sh:193-211`).

### 1.5 Cómo encaja stateless con la filosofía del repo

Goldfish gobierna agentes IA que corren **efímeros y en paralelo**. Las tres propiedades que
el repo exige a esos agentes son exactamente las que un estado centralizado complica:

1. **Aislamiento**. `ADR/002:9-13`: cada sub-agente nace en su propio `git worktree`
   (`git worktree add -b feat/<tema>-<tarea>-<a,b,c> <base_commit>`), partición determinista
   round-robin sobre `toca[]` (`ADR/002:8`; código `hands-run.py:976-979`), y con
   `--aislamiento` cada sub-agente lleva su propio `CARGO_TARGET_DIR`, `TASK_DB_URL`
   (¡sqlite por worktree!, `hands-run.py:1013-1015`) y `TASK_PORT_BASE` — el patrón es
   *aislar también la base*, no compartirla. Un DB global compartida sería el primer
   recurso compartido del sistema.
2. **Determinismo / no-destructivo**. `ADR/003:21-25`: el plan se valida antes de crear
   worktree o rama; `cmd_start` no borra ni reescribe; worktree sucio → se aborta. Los gates
   son deterministas y reproducibles (`verify-hands.py:264-387`; `GATES.md:22-34`), y el
   comportamiento está pinado por 36 tests (`test_verify.py`, grep `def test` → 36; 0 en
   `scripts/`). Un cambio de esquema de BD introduciría migraciones como fuente de no
   determinismo entre versiones del kit.
3. **El patrón Elefante/Pez penaliza lo distribuido**. El Elefante "tiene la memoria: el
   proyecto, los requisitos y las decisiones anteriores" (`agents/goldfish-elephant.md:2,25`)
   y convierte eso en una especificación que **un revisor sin contexto** pueda probar
   (`:26`); los revisores son la otra mitad, en contexto fresco y solo-lectura
   (`goldfish-zoom-out.md:25-26`, `goldfish-skeptic.md:2`). El Zoom Out impone "simplicidad y
   extensibilidad: ¿hay una solución más simple que cubra el 90 %?" y persigue
   "optimizaciones prematuras (caché, colas, particionado sin bottleneck medido)"
   (`goldfish-zoom-out.md:40-41,57-58`). El veredicto del propio enjambre sobre una BD
   global está en `concepts_brief.md:29` ("la feature convierte herramientas stateless en
   'elefante' distribuido — lo que goldfish-elephant detecta y penaliza") y `:171`
   ("añadir BD global es *elefante* puro"). La paradoja es literal: **el sistema que detecta
   elefantes no debe ser uno**.

Escala medida hoy (no estimada): 1 run de producción (`test-dag`), 4 eventos en
`journal.jsonl`, 1 línea en `fallos.jsonl`, 4 descriptores de terreno en el catálogo,
4.279 líneas de Python entre `scripts/*.py` y `verify.py` (wc), con dependencias externas
**cero**: el grep de imports da solo stdlib + `yaml`
(argparse, datetime, fnmatch, hashlib, json, os, platform, re, shutil, signal, statistics,
subprocess, sys, time, uuid, yaml). No hay driver de BD, ORM ni cliente HTTP en el repo
(ver §Apéndice).

---

## 2. PARTE (A) — Por qué MANTENER la arquitectura stateless

### A1. Coste operativo cero

Hoy el kit corre con `python3` y PyYAML; no hay servidor que levantar, ni puerto, ni
usuario de BD, ni proceso residente (imports: §1.5). Un cambio a BD global añadiría, cada
una con dueño, runbook y modo de fallo: motor (Postgres/Redis) o SQLite-global, ORM/driver,
migraciones de esquema, connection pooling, transacciones, índices, CLI de administración,
backup/restore automatizado, observabilidad (logs/métricas/alertas), auth, estrategia de
rollback y documentación operativa. `concepts_brief.md:29` ya tabuló esa lista como deuda
nueva y `:133` anota que el propia `implementation-readiness` cuenta 7 decisiones
bloqueantes sin resolver (motor, ORM, migraciones, pool, transacciones, índices, CLI admin)
antes de escribir una línea.

### A2. El repo como fuente de verdad; git como historia, backup y consenso

Todo lo que Goldfish produce para ser revisado ya es un fichero del repo: diseños en
`docs/designs/` (`goldfish-elephant.md:95`), informes en `docs/auditorias/`
(`goldfish-loop.md:155-160`), reglas promovidas en `goldfish.rules.json` versionado en la
raíz (`verify.py:529-542`, promoción con umbral en `goldfish-resolve.md:177`). Eso permite
`git diff`, `git log`, `git bisect` y revisión por PR del **conocimiento**, no solo del
código. Matiz honesto: el estado de ejecución **no** está versionado — `.gitignore:5-8`
excluye `.goldfish/` ("los genera un ciclo real, no son fuente")— y el ADR-agnostico-global
ya declaró esa pérdida (`:93-94`). El estado versionado es el destilado (reglas, ADR,
informes); el estado local es desechable. Mover el destilado a una BD saca la gobernanza del
repo: un hallazgo promovido a regla dejaría de ser un diff revisable.

### A3. Resumabilidad sin coordinador central

`save_state` es atómico (`hands-run.py:266-268`) y `load_state` reanuda listando tareas y
su estado (`:254-260`); `esta_colgado` detecta el run que perdió su worktree (`:247-251`) y
los marcadores por tarea dan idempotencia (`:230-231`, `:469`). Un agente que muere a mitad
de tarea deja un estado en disco que cualquier proceso posterior —otro agente, otro modelo,
otra máquina con el repo clonado— lee y continúa. No hay coordinador al que pedir permiso
ni bloqueo que liberar. Evidencia de que esto se usa: el run `test-dag` real en disco tiene
`modulo-a: done`, `modulo-b: bloqueado`, `modulo-c: pendiente` con `actualizado` al minuto.

### A4. Portabilidad y aislamiento

Un run se mueve con el repo: `git clone` / copiar el árbol se lleva el estado, los worktrees
son git nativo (`ADR/002:9`), y el paralelo no bloquea a nadie: partición round-robin sobre
`toca[]` (`hands-run.py:976-979`), un worktree por sub-agente en la raíz del terreno
(`:992-995`), backpressure CPU/RAM local (`:1000-1009`), reintentos con backoff
(`:1031-1044`), worktrees preservados como evidencia (`:1046-1047`). Con una BD compartida,
dos agentes escribiendo el mismo registro necesitan locking transaccional — un problema que
hoy no existe porque cada uno trabaja en su árbol y el acuerdo se toma por merge
(`commands/hands.md:11,287`: el hallazgo bloqueante se escala al Elefante, no se parchea).

### A5. Depurabilidad y determinismo

El estado se inspecciona con `cat` y `jq`; los gates son reproducibles línea a línea con
evidencia `file:line` (`verify-hands.py:190`, `:332`, `:363-387`) y la suite de checks está
documentada con su filtro por modo (`GATES.md:22-46`). Una BD exige cliente, consulta y
permisos para responder "¿en qué estado estaba este run el martes?". Hoy:
`python3 -c "import json;print(json.load(open('.goldfish/runs/test-dag.json'))['tareas'])"`.

### A6. Adecuación al usuario real

El operador de este repo es una persona que ya usa git y JSON: los comandos del ciclo son
markdown con `python3 … --json` (`goldfish-loop.md:115`, `goldfish-resolve.md:173`), la
instalación es `install.sh` + `doctor` (`install.sh:213-221`), y la voz al operador exige
traducir la consecuencia de cada opción (`commands/goldfish-loop.md:144-145`). No hay DBA en
el equipo (no hay ni un fichero de runbook de BD en el repo; glob/grep sin resultados). A
las 3 de la mañana, el conjunto de incidentes posibles de BD —conexión caída, migración a
medias, backup desincronizado, bloqueo muerto entre agentes— es hoy exactamente vacío.

### A7. Alineación con los principios del propio repo

ADR-003 limita al agente a escribir solo donde debe (`ADR/003:16-18`); ADR-002 aísla por
worktree; el Zoom Out persigue YAGNI y "reinventar la rueda" (`goldfish-zoom-out.md:44,51`);
el escepticismo exige problema raíz antes que solución (`goldfish-zoom-out.md:38-39`). Una
BD global para los volúmenes actuales (4 eventos de diario) es optimización prematura con
bottleneck no medido —el propio estándar del repo la rechazaría como hallazgo Blocker.

### Tabla A — stateless hoy vs. centralizado, por dimensión

| Dimensión | Stateless (hoy, con evidencia) | BD global/centralizada |
|---|---|---|
| Infraestructura | `python3` + stdlib + yaml (§1.5) | motor + ORM + pool + proceso residente |
| Esquema | JSON leído por clave (`hands-run.py:411-448`) | migraciones versionadas + compatibilidad hacia atrás |
| Consistencia | atómicidad solo donde importa (`:266-268`); append-only en el resto (§1.3) | transacciones para todo, o corrupción aceptada |
| Concurrencia | worktree por agente (`ADR/002:9`; `hands-run.py:992-995`) | locking multi-agente/multi-máquina |
| Backup | el repo es el backup; estado derivable (`verify.py:733-739`) | backup/restore automatizado + verificación |
| Observabilidad | JSONL append-only + 7 métricas (`OBSERVABILITY.md:30-63`) | logs/métricas/alertas del motor |
| Auditoría | `cat`/`jq`/`git log` sobre ficheros | CLI de admin + consultas + permisos |
| Reanudar | leer JSON y seguir (§A3) | transacción comprometida + reconcilizar |
| Portabilidad | el repo se copia y viene con el estado (§A4) | export/import de BD entre máquinas |
| Coste 2 AM | ninguno posible (§A6) | los de §B2 |
| Revisión por pares | diff/PR de reglas e informes (§A2) | verdad fuera del repo; sin diff |
| Pruebas | 36 tests pinan el comportamiento (`test_verify.py`) | tests + tests de migración de esquema |

---

## 3. PARTE (B) — Qué supondría CAMBIARLA

### B1. Dimensiones nuevas a poseer

Cada una es trabajo recurrente, no one-shot: motor (Postgres/Redis) o SQLite-global ·
ORM/driver y su cadena de versiones · migraciones de esquema (y su compatibilidad con el kit
ya instalado en `~/.config/opencode/goldfish/` — la deriva herramienta↔kit ya se mide hoy
con `doctor`, `install.sh:157-191`) · connection pooling · transacciones · índices ·
CLI de administración · locking concurrente multi-agente/multi-máquina · backup/restore
automatizado **con verificación de que restaura** · observabilidad (logs, métricas, alertas)
· seguridad/auth · versionado de esquema · estrategia de rollback · documentación operativa.
`concepts_brief.md:133` las agrupa en 7 decisiones bloqueantes; `docs/designs/telemetry-self-improvement.md:146`
cuenta 13 "Decisiones Cero" para un backend mucho más simple (Phoenix), entre ellas
"state storage".

### B2. Modos de fallo nuevos

| Modo de fallo | Qué lo trae | Evidencia de que hoy no existe |
|---|---|---|
| Corrupción por `kill -9` | WAL/checkpoint a medio aplicar | el peor caso hoy es un `learned.json` parcial, regenerable con `--learn` (`verify.py:733-739`) |
| Migración a medio aplicar | esquema cambiado entre versiones del kit | hoy no hay esquema que migrar |
| Divergencia BD↔JSON (¿quién manda?) | doble escritura durante la migración | hoy una sola escritura por mecanismo (§1.2) |
| Esquema roto tras update del kit | código nuevo contra datos viejos | `doctor` ya detecta deriva de ficheros (`install.sh:157-191`), pero no hay esquema |
| Backup desincronizado | backups sin verificar | el backup es el repo, y su integridad la mira git |
| SPOF | un proceso que todos los agentes necesitan | hoy cada agente corre en su worktree sin servicio común |
| Coste de consenso multi-máquina | agentes en máquinas distintas sobre un estado | `dispatch` lanza procesos locales `opencode run --standalone` (`hands-run.py:1025-1027`); multi-máquina no existe hoy |
| Bloqueo muerto entre agentes | locking de filas/páginas | no hay filas |

Matiz honesto: Goldfish **ya** convive con bases de datos —las del terreno auditado—, y las
trata como propiedad del terreno, no del kit: `db_colgada` consulta el postgres del terreno
con `psql` y su evidencia sugiere `pg_terminate_backend` (`verify-hands.py:363-387`), y el
propio script declara sus límites: "las migraciones aplicadas son un hecho que declara quien
corrió el comando del terreno; este script no consulta la base" (`verify-hands.py:38-40`).
Es decir: **el kit mide bases, no las opera**. Llevar una BD al kit invierte ese principio.

### B3. Impacto en la gobernanza del repo

Si la verdad vive en la BD, el artefacto auditado deja de ser el repo. Concreto: (1) un
hallazgo promovido a regla ya no es un diff de `goldfish.rules.json` revisable
(`verify.py:529-542`, `goldfish-resolve.md:177`), es una fila; (2) `verify.py --rules`
(`:790-800`) listaría desde la BD, no desde ficheros versionados; (3) el hallazgo del
ADR-agnostico-global —"auditar un árbol requiere haber plantado ficheros en él"
(`:43-47`)— cambia de naturaleza: ya no se ensucia el árbol, pero la **verdad** se va de todos
los árboles. Respecto a ese ADR, una BD global lo **invalidaría en lo operativo** (el estado
por repo en `~/.config/.../state/<clave>/` quedaría sustituido por un almacén único) y lo
**extendería en lo conceptual** (la intención "fuera del repo auditado" se cumple aún más);
la relación honesta es: reemplaza su mecanismo de estado contradiciendo su consecuencia
declarada ("Pierde: el estado de aprendizaje deja de estar versionado con el proyecto",
`:93-94`), que era un coste aceptado a cambio de simplicidad, no a cambio de una BD.

### B4. Coste de irreversibilidad

Un swap-back es posible mientras exista doble escritura o export aJSON, pero cada mes sin
usar la BD erosiona esa opción (los consumidores nuevos leen solo de la BD). Estimación
cualitativa de deuda: **6 meses** — migraciones acumuladas, un runbook que ya nadie ejercitó,
backups sin probar; **12 meses** — el equipo pequeñó operará la BD por inercia
(`concepts_brief.md:31` lo nombra: "la deuda operativa posee al equipo"); **24 meses** —
intentar volver a ficheros equivale a reescribir el kit. El coste no es escribir la BD; es
poseerla.

### B5. Contra-análisis honesto: cuándo SÍ compensaría estado centralizado

Escenarios donde la decisión se inclinaría al otro lado, con las condiciones medibles que
habría que cumplir **antes**:

1. **Volumen con latencia medida**: ≥10.000 hallazgos y el destilado o el gate tardando
   >10 s de forma sostenida (hoy: 4 eventos; el umbral de `concepts_brief.md:23` ya lo
   nombra como el caso que reabriría el concepto).
2. **Consultas agregadas frecuentes** que `jq`/SQLite embebido no resuelvan: p. ej.
   recurrencia cross-repo con slicing por lente, algo que el ADR-agnostico-global dejó como
   pregunta abierta ("Ámbito del aprendizaje: ¿por repo, por operador, o del componente?",
   `:205`; "Sin procedencia… con el estado global del ADR esto se vuelve la pregunta
   central", `:201`).
3. **Multi-máquina real**: agentes concurrentes en hosts distintos compartiendo estado
   (hoy `dispatch` es local, `hands-run.py:1025-1033`).
4. **Equipo con DBA o equivalente**: alguien cuya función incluye operar el motor. No existe
   (§A6).
5. **Cliente/servidor inevitable**: p. ej. una UI de consulta sirviendo a varios operadores
   a la vez.

Aun entonces, la alternativa más simple gana hoy por el propio estándar del repo: SQLite
embebido por repo da SQL real sin servidor ni migraciones de red
(`concepts_brief.md:33,125-127`), y el diseño de telemetría del propio kit ya defaults a
"Backend degradable (SQLite default…)" (`docs/designs/telemetry-self-improvement.md:160`).
La condición medible completa sería: **(volumen >10k con latencia >10 s medida) Y (consulta
agregada cross-repo que SQLite-por-repo no resuelva) Y (operador dedicado existente)**. Con
las tres, escribir el ADR correspondiente; con dos de tres, SQLite embebido.

---

## 4. Veredicto y condición medible

**Mantener stateless.** No porque sea nuevo, sino porque cada propiedad que una BD promete
(aislamiento, atomicidad, reanudada, backup) ya está resuelta por mecanismos más simples y
medidos: worktrees git (`ADR/002`), un write atómico (`hands-run.py:266-268`), diarios
append-only (`verify.py:676`, `OBSERVABILITY.md:3`) y gates deterministas
(`verify-hands.py:264-387`). El coste de cambiarla es posedión operativa a 12–24 meses
(§B4) a cambio de resolver un problema que hoy no está medido (§B5).

**Condición que forzaría el cambio**: medición reproducible, sobre el repo real, de que un
mecanismo existente falla por volumen —`verify-hands.py --json` o `verify.py --learn` sobre
>10.000 hallazgos con >10 s sostenidos— **o** una consulta agregada cross-repo que ni `jq`
ni SQLite embebido por repo resuelvan; **y** que exista un operador dedicado al motor.
Hasta entonces, la acción correcta es la que el propio kit prescribe: si hay un caso no
cubierto, se declara como hallazgo con `file:line` sobre el mecanismo existente, no como
feature nueva (`concepts_brief.md:168`).

---

## Apéndice — cómo se verificaron las negativas

| Afirmación | Patrón / comando | Resultado |
|---|---|---|
| Ningún ADR dice "stateless" | `grep -i stateless` | 4 resultados, todos en `concepts_brief.md` (27, 29, 133, 162) |
| No hay ADR-004..007 en disco | glob `**/ADR-0*.md` | 3 ficheros (001, 002, 003) frente a 7 en `ADR/README.md:5-13` |
| No hay código de BD/ORM en el kit | `grep -i "sqlite\|postgres\|psycopg\|sqlalchemy\|redis\|kuzu\|duckdb\|prisma\|drizzle"` en `*.py` | 6 resultados, todos sobre el **repo auditado** o nombres de skill: `verify.py:114,141,196`, `verify-hands.py:368` (db del terreno), `hands-run.py:1014` (sqlite por worktree, variable de aislamiento), `skills-inventario.py:35` (nombres de skills) |
| No hay driver/servidor entre las dependencias | grep de `^import`/`^from` en `scripts/*.py` + `verify.py` | solo stdlib + `yaml` |
| Solo 1 escritura atómica | `grep -E "\.replace\(\|os\.replace\|os\.rename\|NamedTemporary\|\.tmp"` en `*.py` | `hands-run.py:266,268`; el resto son `write_text` (§1.3) |
| Sin atómicos en `.sh`/`.md` | grep `\.tmp\|mv ` en `*.sh` y `commands/*.md` | 0 resultados |
| ADR-agnostico-global Fase 1 sin implementar | `grep "state_dir\|GOLDFISH_HOME"` en `*.py` | 0 resultados; las 3 citas están en el propio ADR (117, 118, 142) |
| Sin runbook de BD | glob `**/*.md` + grep "postgres\|migraciones operativas\|DBA" | solo terreno/auditorías; el único runbook de BD es del terreno auditado (`TERRENOS.md:33-34,52-53`) |
| Escala actual | `ls`/`wc` sobre `.goldfish/` | 1 run real, 4 eventos de diario, 1 línea de fallos, 4 terrenos, 4.279 LOC |