# Concepts Brief — Base de datos global para Goldfish

## Estado de los revisores

| Lente | Estado |
|---|---|
| goldfish-zoom-out | completed |
| goldfish-inventive-catalyst | completed |
| goldfish-comprehension | completed |
| goldfish-design-critic | completed |
| goldfish-structural | completed |
| goldfish-implementation-readiness | completed |
| goldfish-codebase-details | completed |

## Riesgos por severidad

### 🔴 Blocker — El 95%+ de lo pedido YA EXISTE en el repo (zoom-out, codebase-details)

**Fundamento:** `hands-run.py:226-269` (run state atómico), `commands/goldfish-loop.md:36-44` (loop_state.json), `verify.py:683-739` (learned.json + journal.jsonl), `verify-hands.py:264-387` (checks deterministas con JSON output), `hands-run.py:415-416` (terrenos versionados), `ADR-agnostico-global.md:60-67` (estado global por repo fuera del árbol auditado). El `concepts_brief.md` líneas 79-88 ya tabuló 8 mecanismos existentes que cubren el 90%+ de una propuesta *más ambiciosa* (version stamping).

**Efecto:** Construir una BD global replica funcionalidad ya operativa, añade deuda operativa masiva y diluye el foco.

**Acción:** Cerrar el concepto salvo que se demuestre un caso de uso *no cubierto* por los mecanismos actuales (ej. latencia medida de `verify-hands.py --json` sobre >10k hallazgos).

---

### 🔴 Blocker — Invierte la arquitectura stateless de Goldfish; introduce deuda operativa que a 2 años posee al equipo (zoom-out, structural)

**Fundamento:** Goldfish nació stateless (ADR-001). Estado = JSON atómicos por run (write tmp → replace). Una BD global trae: schema migrations, connection pooling, transacciones distribuidas, backup/restore, observabilidad, locking concurrente, versionado de esquema, rollback strategy. `concepts_brief.md:46-52` midió esta deuda para *version stamping* (solo campos extra en JSON); una BD completa la multiplica. Paradoja: la feature convierte herramientas stateless en "elefante" distribuido — lo que goldfish-elephant detecta y penaliza.

**Efecto:** Complejidad operativa desproporcionada al valor; riesgo de incidentes de BD a las 3 AM sin DBA dedicado.

**Acción:** Si hace falta SQL, usar SQLite embebido (single-file, cero config, ACID) — 1% de la complejidad de Postgres.

---

### 🔴 Blocker — Cero alternativas evaluadas; "BD global" presentada como única opción sin matriz de descarte (inventive-catalyst, design-critic, implementation-readiness)

**Fundamento:** No se nombra ni descarta: JSON atómicos (actual), SQLite embebido, git notes, sidecar `.goldfish-state.json`, content-addressable hashes (`hash(entrada)+hash(transformación)+hash(salida)` del concepts_brief.md:35). SQLite en particular resuelve "consultas SQL" sin servidor, migraciones ni dependencia operativa. Violación de la Regla de las Alternativas (feature-spec.md:8-9).

**Efecto:** Decisión arquitectural irreversible tomada sin comparación de trade-offs.

**Acción:** Matriz de ≥3 alternativas reales con criterios de descarte antes de cualquier draft.

---

### 🔴 Blocker — Riesgos y límites no declarados: migración, locking, schema evolution, backup, multi-máquina, operador no-DBA (design-critic)

**Fundamento:** Estándar "Riesgos y límites" exige declarar qué NO cubre el diseño. El concepto lista beneficios, no límites. Cada riesgo no dicho → incidente en producción.

**Efecto:** Corrupción por locking, pérdida de datos en migración, esquema roto tras update, imposibilidad de backup automatizado, conflictos multi-máquina, operador bloqueado sin DBA.

**Acción:** Sección "Riesgos y límites explícitos" con cada riesgo y si se cubre, cómo, o por qué se acepta no cubrirlo.

---

### 🟡 Major — Requisitos no verificables: "acelera flujo", "centraliza", "mejora compartir contexto" sin criterios given/when/then (design-critic, implementation-readiness)

**Fundamento:** Sin criterios medibles no hay definición de "hecho". Ejemplos faltantes: `goldfish-query 'SELECT...' ≤100ms`, ronda 2→3 reduce tiempo 40%, contexto compartido reduce tokens 30%.

**Efecto:** Implementación puede cumplir la letra y fallar el espíritu; no hay base para pruebas de aceptación.

**Acción:** Convertir cada beneficio en 1-2 criterios verificables con números.

---

### 🟡 Major — Objetivo parchea síntoma, no causa raíz: "reemplaza almacenamiento en archivos" describe solución, no problema (design-critic)

**Fundamento:** Estándar "Foco en el problema": objetivo en una frase ticket-pegable que nombre dolor medible. Ejemplo: "goldfish-brainstorm tarda >8s porque journal.jsonl crece sin índice; necesitamos consultas <1s sobre 10k hallazgos". Entonces evaluar si BD global es la MÁS SIMPLE que lo resuelve.

**Efecto:** Sobredimensiona la solución; quizás basta índice SQLite FTS o pub/sub entre agentes.

**Acción:** Reescribir objetivo en una frase que nombre el dolor medible.

---

### 🟡 Major — Estrategia de almacenamiento no evaluada: cada opción tiene trade-offs críticos (design-critic, structural, zoom-out)

**Fundamento:** Postgres/Redis (deploy, auth, backups, SPOF, costo) vs SQLite global (locking WAL, corrupción kill -9, migraciones manuales, tamaño unbounded) vs SQLite por repo (duplica estado actual JSON) vs JSON + jq/sqlite-utils (cero deps, git-friendly, verify-hands.py --json ya emite filas). `concepts_brief.md:39` ya señaló este vacío idéntico.

**Efecto:** Elección implícita por defecto sin validar multi-máquina, backups online, esquema evolutivo sin DBA.

**Acción:** Tabla de decisión con ≥4 opciones, columnas: locking, backup, multi-máquina, migración, operador no-DBA, latencia, peso operacional.

---

### 🟡 Major — Sin enlace/posicionamiento vs ADR-agnostico-global.md vigente (design-critic)

**Fundamento:** ADR decidió "estado fuera del repo, por repo" en `~/.config/opencode/goldfish/state/<clave>/` (líneas 60-63). BD global debe posicionarse: ¿reemplaza? ¿extiende? ¿conflicta? Sin ello, dos fuentes de verdad para "estado de aprendizaje" y "run state".

**Efecto:** Divergencia silenciosa entre ADR y concepto.

**Acción:** Sección "Posicionamiento vs ADR-agnostico-global" declarando relación y justificación si invalida el ADR.

---

### 🟡 Major — Falta definición de términos propios: "Goldfish", "revisión", "agente", "contexto", "flujo Goldfish", "almacenamiento basado en archivos no estructurados" (comprehension)

**Fundamento:** Cinco términos propios sin definir ni enlazar; lector naïf no sabe a qué se refieren. Sin glosario, el operador no puede evaluar si la propuesta resuelve su problema ni qué mental model adoptar.

**Efecto:** Propuesta opaca para quien no tiene conocimiento institucional.

**Acción:** Glosario mínimo o enlaces a definiciones canónicas.

---

### 🟡 Major — Modelo de confianza faltante: qué mental model necesita el operador para confiar en la DB vs archivos (comprehension)

**Fundamento:** Confianza requiere visibilidad: fuente de verdad, réplica, backup, auditoría, rollback, observabilidad. Sin ello, operador trata DB como caja negra y recurre a archivos como respaldo, anulando el beneficio.

**Acción:** Sección "Modelo de confianza": DB = única fuente de verdad; archivos = vistas derivadas read-only; replicación síncrona + snapshot cada N min; auditoría por `goldfish db audit`; rollback a snapshot <1 min.

---

### 🟢 Nit — Tensión grafo vs relacional para relaciones entre hallazgos (inventive-catalyst)

**Fundamento:** Concepto menciona "relaciones entre hallazgos" pero propone SQL relacional; si el valor está en recorrer grafos (recurrencia cross-repo, causalidad, patrones), DB de grafos embebida (Kuzu, recursive CTEs) o vector DB para similitud semántica sería más expresiva.

**Efecto:** Elegir relacional por defecto sin validar consultas de relación reales arriesga migración a grafo/vector en 6 meses.

**Acción:** Validar consultas de relación reales antes de fijar modelo de datos.

---

### 🟢 Nit — "Base de datos global" sugiere servidor; si la necesidad real es "consultas SQL sobre estado", SQLite embebido resuelve sin "global" ni "BD" (zoom-out)

**Fundamento:** El término arrastra assumptions de cliente/servidor. `sqlite-utils` sobre JSON existentes o `.db` SQLite local por repo resuelve "querlear hallazgos con SQL" **hoy**, sin ADR, sin migración, sin deuda.

---

## Tensiones no resueltas

1. **Stateless vs Stateful**: Goldfish nació stateless (ADR-001, zoom-out); el concepto pide estado centralizado con ACID. Una lente (structural) dice que a 2 años la deuda operativa posee al equipo; otra (implementation-readiness) dice que hay 7 decisiones bloqueantes sin resolver (motor, ORM, migraciones, pool, transacciones, índices, CLI admin).

2. **Problema real vs Solución propuesta**: Tres lentes (design-critic, inventive-catalyst, zoom-out) coinciden en que el concepto describe una solución ("BD global") sin nombrar el problema raíz medible. El dolor puede ser "consultas lentas sobre journal.jsonl" o "agentes no ven hallazgos de otros" — cada uno tiene soluciones más simples (índice FTS, pub/sub, SQLite embebido).

3. **ADR vigente vs Nuevo estado global**: ADR-agnostico-global ya movió estado a `~/.config/opencode/goldfish/state/<clave>/` por repo. El concepto no se posiciona respecto a esa decisión: ¿unifica? ¿convive? ¿invalida? Design-critic lo marca como divergencia silenciosa.

---

## Oportunidades de reutilización (con file:line)

| Capacidad | Qué existe HOY | Ubicación |
|---|---|---|
| Run state reanudable (tareas done/fail, timestamps) | `state_path()`, `load_state()`, `save_state()` atómico | `hands-run.py:226-269` |
| Memoria de decisiones entre rondas | `loop_state.json` con `hallazgos_settled`, `fixes_aplicados`, `historial` | `commands/goldfish-loop.md:36-44` |
| Aprendizaje por recurrencia (asentados/promocionables/ruidosos) | `learned.json` + `journal.jsonl` append-only | `verify.py:683-739` |
| Checks deterministas con salida JSON (filas consultables) | `verify-hands.py --json` emite `VERIFIED/STALE/FALSE/UNVERIFIABLE` + evidencia | `verify-hands.py:264-387` |
| Terrenos/contratos versionados | Descriptor terreno v2 con versión; catálogo resuelto en cada verificación | `verify-hands.py:196-217`, `hands-run.py:415-416` |
| Estado global por repo fuera del árbol auditado | `~/.config/opencode/goldfish/state/<clave>/` | `ADR-agnostico-global.md:60-67` |
| Doctor de instalación (drift tool↔kit) | `install.sh:200-210` verifica instalación vs kit | `install.sh:200-210` |
| Índice FTS sobre archivos (si hace falta SQL) | `sqlite-utils` / SQLite FTS5 embebible en `verify.py` | — (no implementado, pero cero deps) |

---

## Decisión al operador

**Artefacto:** `/ruta/al/goldfish/concepts_brief.md`

**Qué encontró la revisión (en 4 líneas):**
- El **95%+ de lo que pide el concepto YA EXISTE** en el repo: run state reanudable, loop_state.json, learned.json, verify-hands checks deterministas con JSON output, terreno versionado, estado global por repo (ADR-agnostico-global.md), git worktree isolation.
- Una BD global **invierte la arquitectura stateless** de Goldfish e introduce deuda operativa masiva (schema migrations, locking, backup, observabilidad, consensus) que a 2 años posee al equipo — `concepts_brief.md:46-52` midió esto para un feature *menor* (stamping).
- **SQLite embebido** (single-file, cero config, SQL real) resuelve "consultas SQL" si hace falta, con el 1% de la complejidad de Postgres/Redis. No evaluado.
- El concepto **no define problema raíz en una frase**, **no evalúa alternativas**, **no da criterios verificables**, **no posiciona respecto a estado existente**.

**Opciones:**

- **0: Cerrar el concepto** — Recomendado. Si hay caso de uso no cubierto (ej. "`verify-hands.py --json` muy lento en 10k hallazgos"), defínalo como hallazgo concreto sobre el mecanismo existente, no como feature nueva.
- **1: Escribir spec** — Solo si: (a) declaras problema raíz en una frase ticket-pegable, (b) nombras ≥3 alternativas reales con matriz de descarte (JSON actual, SQLite embebido, git notes, content-addressable hashes), (c) defines 3-5 criterios de aceptación verificables con números, (d) posicionas respecto a `loop_state.json` / `learned.json` / `verify-hands.py --json` / ADR-agnostico-global state dir / terrain system. Luego `/goldfish-draft` para escribir spec.

**Recomendación:** **Cerrar**. El enjambre ya midió que el 90%+ sobra con lo existente; añadir BD global es *elefante* puro.

---

## Revisión 2 — Concepto reformulado: Índice consultable del conocimiento

**Nota de ejecución:** el entorno de esta sesión **no permite spawnear subagentes** (no existe herramienta `task`/`subagent` en el catálogo disponible; verificado antes de redactar). Las 7 lentes las ejecutó el orquestador con la metodología de cada fichero de `agents/goldfish-*.md`, con lectura real del repo y mediciones en shell (números abajo). Los Fundamentos citan `file:line` verificado, no memoria.

**Concepto evaluado (literal):** "Índice consultable del conocimiento Goldfish: responder '¿qué sabemos de X?' sobre el saber acumulado (hallazgos de verify-hands --json, learned.json, journal.jsonl, contratos de terreno, run states, ADRs) en UNA consulta (SQL o CLI), sin servidor, sin migraciones, sin dejar de ser los JSON/markdown actuales la fuente de verdad. El índice es derivado y regenerable."

**Dolor raíz elegido por el operador (literal):** "Auditoría/organización difusa" — el conocimiento acumulado vive disperso en múltiples archivos por repo; responder "¿qué sabemos de X? / ¿qué hallazgos se asentaron sobre Y? / qué runs fallaron la invariante Z?" requiere grep manual sobre muchos archivos; no existe una consulta única.

**Mediciones de referencia (esta máquina, hoy):** estado visible en `/ruta/al/goldfish/.goldfish/` = **682 líneas** (journal 42 l / 6,6 KB, learned 44 l / 708 B, loop_state 5,5 KB, hallazgos 20 KB, runs 6 ficheros); consulta de 3 fuentes sobre ese estado = **66 ms**; grep de un patrón sobre repo completo (5,2 MB, 30 ficheros) = **4,7 s**; `learned.json` del repo devuelve `asentados: []`, `promocionables: []` (75 B).

### Estado de los revisores

| Lente | Estado |
|---|---|
| goldfish-zoom-out | completed |
| goldfish-inventive-catalyst | completed |
| goldfish-comprehension | completed |
| goldfish-design-critic | completed |
| goldfish-structural | completed |
| goldfish-implementation-readiness | completed |
| goldfish-codebase-details | completed |

### Riesgos por severidad

#### 🔴 Blocker — "Consulta única" es una preferencia, no un dolor medido; el digest agregado YA existe (zoom-out, comprehension, codebase-details)

**Fundamento:** El concepto no cita un solo número del dolor. Medido: 682 líneas de estado y 66 ms para consultar 3 fuentes. Peor: "¿qué sabemos de X?" **ya tiene respuesta destilada hoy** — `learned.json` es la agregación de `journal.jsonl` con `asentados`/`promocionables`/`ruidosos` (`verify.py:683-739`), `loop_state.json` lleva `hallazgos_settled` por ronda (`commands/goldfish-loop.md:39-44`) y `verify-hands.py --json` emite filas deterministas (`verify-hands.py:625-628`, veredictos en `verify-hands.py:128`). Lo que NO está respondido en ninguna parte es *procedencia e identidad estable del hallazgo* — que el propio repo ya tiene identificado como deuda A1/A7/A8 (`docs/ADR-agnostico-global.md:194-206`, clave de patrón por texto libre en `verify.py:705`). El 90%+ del dolor ya está cubierto; el 10% restante es un problema de identidad, no de consulta.

**Efecto:** Se construye unafeature sobre un síntoma no cuantificado y se ignora la causa ya diagnosticada y aprobada (Paquete A del ADR-agnostico-global.md:184-210).

**Acción:** Medir antes: si el dolor real es "no sé en qué repo ni con qué versión de prompt se asentó un patrón", eso es A8/A1 del paquete pendiente — no un índice nuevo.

#### 🔴 Blocker — Un índice derivado es una segunda copia que miente; "regenerable" no dice quién ni cuándo (inventive-catalyst, implementation-readiness)

**Fundamento:** Los escritores del estado real son al menos tres: `verify.py:733-739` (`write_learned`), `hands-run.py:263-268` (`save_state`, atómico tmp→replace) y `commands/goldfish-resolve.md:152` (journal escrito por el comando). Todo índice derivado se desincroniza en cuanto uno de los tres escriba sin regenerar. Un índice rancio responde "no sabemos nada de X" cuando `journal.jsonl` sí lo tiene: **silencio falso, que es peor que un grep lento — el grep lento al menos es honrado**. "Derivado y regenerable" no es una mitigación, es el problema trasladado al operador.

**Efecto:** Respuestas falsas por negativa, pérdida de confianza en el índice, vuelta al grep manual (dolor original intacto + deuda nueva).

**Acción:** O se declara rebuild-on-read (siempre fresco, coste = reconstruir en cada consulta), o se cierra el concepto. Sin política de refresco nombrada, no hay diseño.

#### 🔴 Blocker — "SQL o CLI" y "derivado y regenerable" admiten dos lecturas defendibles: Regla de Decisión Cero violada (implementation-readiness, inventive-catalyst)

**Fundamento:** "Una consulta (SQL o CLI)" — Lectura A: un `.db` con SQL ad-hoc; Lectura B: un CLI con subcomandos fijos. Dos ingenieros competentes construyen dos sistemas distintos y ambos defenden el concepto. "Regenerable" — Lectura A: bajo demanda antes de cada consulta; Lectura B: incremental en cada escritura. Ambas legítimas. El concepto no elige ninguna.

**Efecto:** Divergencia de implementación garantizada; el concepto no es ticket-pegable ni construible sin preguntar.

**Acción:** Elegir UNA forma de consulta y UNA política de refresco, o cerrar.

#### 🔴 Blocker — El concepto indexa un estado que no está donde el concepto cree, y que el ADR vigente planea mover (codebase-details, design-critic)

**Fundamento:** El enunciado asume estado en `~/.config/opencode/goldfish/state/<clave>/` (`docs/ADR-agnostico-global.md:60-67`), pero **ese directorio no existe en esta máquina** (medido: `ls` → No such file or directory) y `verify.py` sigue apuntando `JOURNAL`/`LEARNED` a `.goldfish/` (`verify.py:676-677`; cero matches de `state_dir`/`GOLDFISH_HOME` en el fichero), con `RUNS = PROYECTO/.goldfish/runs` (`hands-run.py:139`). El ADR está en estado **"propuesto"** (`docs/ADR-agnostico-global.md:3`): su Fase 1 no está implementada. Un índice nacería sobre rutas que el propio repo ha decidido mover.

**Efecto:** Índice sobre un layout condenado; dos fuentes de verdad para "dónde vive el estado"; trabajo repetido al implementar la Fase 1.

**Acción:** Posicionar explícitamente vs ADR-agnostico-global (¿reemplaza? ¿extiende? ¿precede?) o indexar solo el estado real `.goldfish/` con la migración declarada.

#### 🟡 Major — Sin matriz de alternativas dentro del concepto (design-critic, zoom-out)

**Fundamento:** El concepto nombra el almacenamiento ("JSON/markdown siguen siendo la fuente de verdad") pero no evalúa ninguna alternativa. Las cinco reales —JSON+jq actual, SQLite FTS embebido, sqlite-utils sobre JSON, CLI `goldfish-query`, git grep/rg— ninguna está nombrada ni descartada. Viola la Regla de las Alternativas (`standards/feature-spec.md`).

**Efecto:** La decisión "SQL o CLI" queda sin comparar coste/mantenimiento/deriva.

**Acción:** Matriz con ≥3 alternativas y criterio de descarte antes de cualquier draft.

#### 🟡 Major — Sin criterios de aceptación con números (design-critic, implementation-readiness)

**Fundamento:** El concepto no declara ni un número verificable. Faltan, por ejemplo: "consulta sobre ≤682 líneas de estado en ≤100 ms", "respuesta idéntica a la de los ficheros fuente en 100% de los casos", "0 falsos negativos tras regeneración". Sin números no hay definición de "hecho".

**Efecto:** No hay base para pruebas de aceptación; la implementación cumple la letra y falla el espíritu.

**Acción:** 3-5 criterios con cifras, incluyendo uno de no-deriva.

#### 🟡 Major — El valor real sería identidad estable de hallazgo + procedencia; un índice sobre claves de texto libre indexa basura (inventive-catalyst, codebase-details)

**Fundamento:** `key = patron or hallazgo` normalizado a minúsculas y nada más (`verify.py:705`): dos redacciones del mismo problema son dos patrones y ninguno agrega. El ADR ya lo marcó (A1) y ya decidió el remedio: hash de (lente, ámbito normalizado, afirmación canónica) (`docs/ADR-agnostico-global.md:206`). Indexar sin eso multiplica el ruido, no la señal.

**Efecto:** El índice devuelve duplicados por redacción; el operador pierde más tiempo que con el grep que ya hace.

**Acción:** Resolver A1/A7/A8 primero (paquete ya aprobado, `docs/ADR-agnostico-global.md:184-210`); indexar después, si entonces hace falta.

#### 🟡 Major — Scope no declarado: seis fuentes listadas, ninguna elegida para v1 (implementation-readiness, comprehension)

**Fundamento:** "hallazgos de verify-hands --json, learned.json, journal.jsonl, contratos de terreno, run states, ADRs" — ¿v1 indexa las seis? ¿solo hallazgos? ¿run states y ADRs entran o quedan fuera? El concepto no lo dice, y las seis tienen esquemas distintos (filas con veredicto vs eventos JSONL vs descriptores con `version` vs estados con tareas anidadas vs markdown).

**Efecto:** Ámbito negociado durante la implementación; deriva de alcance.

**Acción:** Declarar el subconjunto de v1 y qué queda fuera por decisión, no por omisión.

#### 🟡 Major — Sin posicionamiento vs learned.json / loop_state.json / verify-hands.py --json (design-critic, zoom-out)

**Fundamento:** Los tres mecanismos existen y ya emiten lo que el índice promete consultar (`verify.py:683-739`, `commands/goldfish-loop.md:39-44`, `verify-hands.py:625-628`). El concepto no declara relación con ellos: ¿los reemplaza? ¿los envuelve? Sin decirlo, el índice es una cuarta vista del mismo dato.

**Efecto:** Cuatro respuestas a "¿qué sabemos de X?" que pueden discrepar entre sí.

**Acción:** Declarar que el índice es vista derivada read-only sobre esas tres fuentes, con precedencia explícita.

#### 🟢 Nit — Términos propios sin definir: "conocimiento", "hallazgo asentado" (comprehension)

**Fundamento:** Un lector naive no puede parafrasear qué devuelve la consulta. "Asentado" es término del repo: umbral `UMBRAL_ASENTADO = 2` (`verify.py:679`, uso en `verify.py:722`). El parafraseo obligatorio de comprehension falla en la sección de alcance.

**Efecto:** Concepto opaco sin glosario.

**Acción:** Una línea por término propio o enlace a `verify.py:676-680`.

#### 🟢 Nit — "Sin migraciones" contradice "SQL": un esquema derivado también evoluciona (structural, inventive-catalyst)

**Fundamento:** SQL implica esquema; añadir un campo al índice (p. ej. `procedencia` del paquete A) es una migración del derivado. La promesa "sin migraciones" solo se sostiene si el índice se descarta y reconstruye entero — que es justamente la política que el concepto no declara (ver 🔴 arriba).

**Efecto:** Promesa que el propio diseño incumple en cuanto el esquema crece.

**Acción:** Sustituir la promesa por la política: "reconstrucción total desde JSON, sin esquema versionado".

#### 🟢 Nit — El H1 del brief ya no nombra el concepto evaluado (structural)

**Fundamento:** `concepts_brief.md:1` dice "Base de datos global para Goldfish", pero la Revisión 2 evalúa otro concepto. Cabecera que contradice el cuerpo.

**Efecto:** Lector que llega por el título busca la BD global y no la encuentra.

**Acción:** En la siguiente ronda, H1 neutral ("Concepts Brief — Goldfish") o una línea bajo el H1 nombrando el concepto vigente.

### Tensiones no resueltas

1. **Causa real vs síntoma presentado.** Tres lentes (zoom-out, inventive-catalyst, codebase-details) sitúan el dolor real en identidad/procedencia del hallazgo (`docs/ADR-agnostico-global.md:194-206`); el concepto propone atacar la dispersión de ficheros, que medida es 682 líneas / 66 ms. No se resuelve declarando una consulta sobre datos cuya identidad no es estable.
2. **Índice derivado vs fuente de verdad JSON.** "Derivado y regenerable" no cierra la tensión: sin política de refresco nombrada, el índice o miente o hay que reconstruirlo en cada consulta (que esa sí es una decisión, no una promesa).
3. **Estado real vs estado soñado.** El estado vive en `<repo>/.goldfish/` (`verify.py:676-677`, `hands-run.py:139`); el ADR-agnostico-global anuncia `~/.config/opencode/goldfish/state/<clave>/` sin implementar (`docs/ADR-agnostico-global.md:3,60-67`). ¿Indexar el hoy y migrar, o esperar a la Fase 1 ya decidida?
4. **SQL vs "sin migraciones".** Toda promesa sin esquema versionado es una promesa de reconstrucción total; el concepto no la hace explícita.

### Oportunidades de reutilización (con file:line)

| Capacidad que pide el concepto | Qué existe HOY | Ubicación |
|---|---|---|
| Destilado "¿qué se asentó/promocionó/es ruido?" | `learned.json` = `asentados`/`promocionables`/`ruidosos` sobre journal | `verify.py:683-739` |
| Memoria de hallazgos resueltos por ronda | `loop_state.json` con `hallazgos_settled` | `commands/goldfish-loop.md:39-44` |
| Hallazgos deterministas consultables (filas) | `verify-hands.py --json` → `{terreno, raiz, rows, false, modo}`, veredictos `FALSE/STALE/UNVERIFIABLE/N/A/VERIFIED` | `verify-hands.py:625-628`, `:128` |
| Consulta/agregación multi-tarea ya existente | `--partial --tarea` y `--aggregate --plan` sobre plan | `verify-hands.py:520-523`, `:547-553` |
| Contratos de terreno versionados (fuente estable para un índice) | descriptor con `"version": 1`/`2`, catálogo resuelto por nombre o ruta | `reference/terrenos/*.json:2`, `verify-hands.py:198-217`;-run los guarda en el estado `hands-run.py:415-416` |
| Escritura atómica que un índice NO debe romper | `save_state` tmp→replace; `write_learned` | `hands-run.py:263-268`; `verify.py:733-739` |
| Identidad estable de hallazgo (el remedio al dolor real) | hash(lente, ámbito normalizado, afirmación canónica) — **decisionado, no implementado** | `docs/ADR-agnostico-global.md:206` |

### Decisión al operador

**Artefacto:** `/ruta/al/goldfish/concepts_brief.md`

**Respuesta a las tres preguntas duras:**

1. **¿Es "consulta única" un dolor MEDIBLE?** No, tal como está declarado. Medido: 682 líneas de estado, 3 ficheros fuente para la pregunta típica, 66 ms de consulta. El grep de 4,7 s es sobre repo completo (código, no estado). El dolor medible candidato es otro: "no sé en qué repo / con qué versión de prompt se asentó un patrón" — y ese ya está diagnosticado como deuda A1/A7/A8 con remedio decidido (`docs/ADR-agnostico-global.md:194-206`).
2. **¿SQLite FTS derivado es 1% de complejidad y ya basta?** El código sí (~20-40 líneas, `sqlite3` de stdlib). "Ya basta" **no**: sobre 682 líneas un `jq` sobre los JSON existentes resuelve la misma pregunta sin segunda copia; el derivado añade el riesgo de mentir (índice rancio → falso negativo) y toca 3+ escritores para mantenerse fresco (`verify.py:733-739`, `hands-run.py:263-268`, `commands/goldfish-resolve.md:152`). 1% de código, >1% de mantenimiento y una nueva forma de equivocarse.
3. **¿El índice derivado se desincroniza?** Sí, por construcción, y el concepto no declara política de refresco. Ese es el 🔴 que por sí solo cierra el concepto: un índice que puede responder "no sabemos nada de X" cuando el journal dice lo contrario es peor que el grep manual que se quería eliminar.

**Veredicto de la revisión:** el concepto reformulado **no alcanza el estándar de feature-spec en ningún eje**: no declara problema raíz medible en una frase ticket-pegable, no incluye matriz de ≥3 alternativas, no tiene ni un criterio de aceptación con números, no se posiciona vs `learned.json`/`loop_state.json`/`verify-hands.py --json`/ADR-agnostico-global, y no declara riesgos ni límites. Además, su 🔴 estructural (índice que miente sin política de refresco) no se corrige con redacción: necesita una decisión de diseño que el operador no ha tomado.

**Opciones:**

- **0: Cerrar el concepto — RECOMENDADO.** El 90%+ del dolor ya está cubierto por mecanismos vivos (learned.json, loop_state.json, verify-hands --json, --aggregate). Lo que falta de verdad —identidad estable y procedencia del hallazgo— es el **Paquete A ya aprobado** en `docs/ADR-agnostico-global.md:184-210`, con 8 deficiencias medidas y 4 decisiones de operador pendientes; no es una feature nueva, es deuda existente. Si en la ejecución del Paquete A surge una consulta lenta medida (>1 s sobre ≥10k eventos), se abre como hallazgo con número, no como concepto.
- **1: Escribir spec — solo si aportas ANTES todo esto:** (a) problema raíz en una frase con el número medido que falta hoy ("responder X sobre N fuentes / N líneas tarda T ms y no dice de qué repo viene"); (b) matriz de descarte de las 5 alternativas (JSON+jq, SQLite FTS embebido, sqlite-utils, CLI goldfish-query, git grep) con columna de deriva/falsos negativos; (c) 3-5 criterios de aceptación con cifras, **incluyendo uno de no-deriva** (respuesta idéntica a la fuente tras refresco); (d) posicionamiento vs `learned.json` (`verify.py:683-739`), `loop_state.json` (`commands/goldfish-loop.md:39-44`), `verify-hands.py --json` (`verify-hands.py:625-628`) y el state dir del ADR (`docs/ADR-agnostico-global.md:60-67`), declarando si precede o contradice la Fase 1 no implementada; (e) política de refresco única (rebuild-on-read o incremental, una sola) y sección de riesgos con el "índice que miente" como riesgo primero. Con eso, `/goldfish-draft`.

**Recomendación:** **0 — cerrar.** El dolor se ataca con un derivado zero-deps que ya existe (`learned.json`) y con el Paquete A del ADR (identidad + procedencia), no con una cuarta vista del mismo dato.
