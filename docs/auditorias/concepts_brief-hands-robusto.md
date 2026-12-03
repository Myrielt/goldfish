# Concepts Brief — Hands inteligente y autónomo

## Estado de los revisores

| Lente | Estado |
| --- | --- |
| goldfish-zoom-out | completed |
| goldfish-inventive-catalyst | completed |
| goldfish-comprehension | completed |
| goldfish-design-critic | completed |
| goldfish-structural | completed |
| goldfish-implementation-readiness | completed |
| goldfish-codebase-details | completed |
| goldfish-skeptic | completed |

## Riesgos por severidad

### 🔴 Blocker

| # | Hallazgo | Lente(s) | Fundamento irrefutable |
|---|---|---|---|
| B1 | **No hay problema raíz declarado** — el concepto describe una solución sin exponer qué dolor quita hoy, evidencia de fallo del sistema actual, ni por qué lo existente no basta. | zoom-out | `/hands` actual YA pregunta (hands.md:12,105,264,284), YA no falla en silencio (verify-hands.py emite FALSE/STALE/UNVERIFIABLE/N/A; FALSE bloquea en hands-run.py:19-20; hands-observer.py audita), YA no decide unilateralmente (hands.md:9-11,270-274), YA valida antes de ejecutar (Paso 4, 6, 7). 100% capacidades "inteligentes" ya implementadas y medidas. |
| B2 | **Reinventa la rueda** — cada capacidad propuesta ya existe con `file:line` verificable. | zoom-out, codebase-details | Tabla completa en zoom-out: auto-detección stack (hands-run.py:133-134,687-696), consulta activa (puertas de entrada), no falla en silencio (verify-hands.py + observer), no decide unilateral (escalada a Elefante), valida antes (gates deterministas), guía/colabora (voz-operador.md contractual), loop autónomo (continuous-agent-loop skill), safety guard (safety-guard skill), clarificación (intent-driven-development skill). |
| B3 | **Premisa "usuario no necesita saber tags" es falsa** — no existe sistema de tags; hay skills explícitas que el usuario DEBE declarar (`--skills` o plan YAML). Inferencia perfecta no existe; error recae en usuario sin visibilidad. | inventive-catalyst, codebase-details | `grep -r "tags" /ruta/al/goldfish/scripts` → 0 resultados para sistema de tags. `reference/plan-schema.yaml:84-105` define `subagentes[].skills[]` obligatorio. `hands-run.py:893` usa `skills or []` (vacío por defecto). No hay auto-detección de skills. |
| B4 | **"Detecta qué necesita", "consulta activamente", "no falla en silencio" son cajas negras sin definición operativa** — sin protocolo, umbrales, formato, estrategia de visibilidad, taxonomía de errores. | comprehension | Parafraseo obligatorio falla: ¿qué señales observa "detecta"? ¿qué formato tiene la consulta? ¿cómo surfacea fallos? ¿timeout? ¿default? Cada frase clave es un hueco de especificación. |
| B5 | **`escribir_evidencia()` y `escribir_progreso()` NO EXISTEN** — llamadas en `hands-run.py:932,1001,1003` → `NameError` crash en `dispatch` y `review`. El concepto promete "no falla en silencio"; el código hace lo opuesto. | codebase-details | `grep -r "def escribir_evidencia\|def escribir_progreso" /ruta/al/goldfish/scripts` → 0 definiciones. Runtime blocker confirmado. |
| B6 | **Contradicen decisiones cero de /hands** — el concepto viola: manos nunca rediseñan, puerta entrada 4 tipos tipados, métrica aceptación antes de arrancar, memoria en fichero, test falla antes de implementar, terreno declarado (no auto-detección), verificación determinista, gate revisión, gate commit con aprobación explícita, enjambre independencia. | implementation-readiness | Tabla completa en implementation-readiness con `file:line` de `commands/hands.md` para cada decisión cero violada. |
| B7 | **100% del comportamiento queda abierto** — 8 ambigüedades con dos lecturas, 0 decisiones cero resueltas en el concepto. Un ingeniero no puede construir sin preguntar. | implementation-readiness | Para cada frase del concepto falta elegir: inferencia vs catálogo, bloqueo vs asíncrono, confirmación obligatoria vs optimista, gate micro-paso vs lote, agente LLM vs motor determinista, artefacto visible vs fail-fast, extensión vs reescritura. |

### 🟡 Major

| # | Hallazgo | Lente(s) | Fundamento |
|---|---|---|---|
| M1 | **Violación YAGNI** — capa especulativa "inteligente" sobre motor determinista probado. Introduce no-determinismo, ambigüedad operativa, acoplamiento LLM, superficie de fallo nueva sin bottleneck medido que lo justifique. | zoom-out | Estándar zoom-out.md:16-18: "¿Existe solución más simple que cubra 90%? → Major". Solución simple YA existe y cubre 100%. |
| M2 | **Control de altitude violado** — describe comportamientos UX/LLM (detalle de interacción) no interfaces/contratos/arquitectura. | zoom-out | zoom-out.md:21-24 prohíbe pseudocódigo, funciones helper, variables de bucle, nombres de campo en especificación. |
| M3 | **Callejón arquitectónico** — mezcla motor determinista (hechos medidos, gates, métricas, worktrees, JSON) + observabilidad LLM-app (spans, prompts, conversación, heurísticas) sin problema raíz. Tensión documentada en concepts_brief.md:119. | zoom-out | Dos fuentes de verdad, acoplamiento a calidad de prompts, pérdida de auditoría (verify-hands.py emite verdades medibles; capa inteligente emite opiniones no falsables), costo operativo (tokens, latencia, varianza para capacidades O(1) deterministas). |
| M4 | **Objetivo describe comportamientos, no problema raíz** — sin criterio para podar scope ni medir "inteligente". | design-critic | Cualquier implementación que "pregunte al usuario" cumple la letra aunque sea wizard lineal de 20 preguntas. |
| M5 | **Cero alternativas reales evaluadas** — no se nombra wizard guiado, presets usuario, CLI flags explícitos, plantillas, protocolo declarativo (IaC/Terraform/Nix). | design-critic, inventive-catalyst | Regla de las Alternativas violada. Híbrido DSL declarativo + conversacional solo para exploración no considerado. |
| M6 | **Requisitos son adjetivos aspiracionales sin umbrales medibles (SMART)** — "inteligente", "autónomo", "consulta activamente", "ambigüedad" sin métricas. | design-critic | Sin métricas, cualquier prototipo que imprima "¿Qué tag?" pasa prueba de aceptación. Validación subjetiva. |
| M7 | **Sin límites explícitos** — no hay sección de lo que NO cubre (tareas multi-paso con dependencias, contextos sin historial, usuario control total, latencia inferencia >2s). | design-critic | Silencio = asunción de cobertura total → scope creep silencioso. |
| M8 | **`dispatch` decide unilateralmente** — particiona `toca[]` round-robin (hands-run.py:853-856), skills vacías (893), modelo hardcoded (1189), reintentos default (1195), lanza en paralelo sin confirmación (1191). Usuario no valida partición ni asignación. | codebase-details, inventive-catalyst | Contradice directamente "no decide por el usuario". Automation bias: usuario deviene validador pasivo. |
| M9 | **Flujo estrictamente lineal sin validación intermedia** — `cmd_task` marca `done` solo por declaración usuario (346-383); verify-hands.py corre SOLO al final del bloque; no_toca/type_check solo en `--aggregate` (582); freshness al final (264). | codebase-details | Exactamente "trabajo lineal sin validar". Si tarea rompe no_toca/type_check, se entera en gate agregado. |
| M10 | **Sin consulta activa ante ambigüedad** — defaults silenciosos en dispatch (partición, skills, modelo), review (revisores fijos: lint,tester,security-auditor), start (plan auto-generado 294-299). implementation-readiness agente existe separado, no integrado en bucle. | codebase-details | Ambigüedad se resuelve por defecto, no consultando. |
| M11 | **`plan.subagentes[]` v2 ignorado por `dispatch`** — schema declara `id, toca[], skills[], max_steps, terreno` (plan-schema.yaml:63-105); dispatch usa heurística propia (n_subagentes CLI o min(len(toca),4), round-robin, skills CLI, max-steps CLI). | codebase-details | Declaración del plan es fantasma para dispatch. |
| M12 | **Deuda técnica a 2 años: bola de lodo garantizada** — detección intención = keyword soup; consulta = prompt explosion; validación = validator sprawl. Rompe invariantes: determinismo, usuario operador único, fallo=excepción visible, tags=contrato explícito, ejecución atómica. | structural | Acoplamiento crítico: Command Registry (metadatos semánticos), Executor (interrumpible/reanudable), State Store (versionado intención), Audit (trazar decisiones). Fugas: detector conoce ejecutores, lógica negocio en diálogo, validación muta estado, contexto global implícito. |
| M13 | **Contratos mínimos faltantes entre capas** — Intent JSON Schema, ClarificationRequest tipado, ValidationInput inmutable, ExecutionPlan declarativo, Checkpoint event sourcing. Sin estos, acoplamiento implícito → bola de lodo. | structural | 5 preguntas de diseño sin responder: versionado intención, idempotencia clarificación, rollback semántico, observabilidad decisión, política fallback. |
| M14 | **Precondiciones de contexto no declaradas** — "detecta qué necesita" requiere fuentes de verdad (historial, filesystem, git, preferencias); si no están, alucina o pregunta en bucle. | design-critic, comprehension | Fallo silencioso en entornos frescos (repos nuevos, CI, contenedores efímeros). |

### 🟢 Nit

| # | Hallazgo | Lente(s) | Fundamento |
|---|---|---|---|
| N1 | **Nomenclatura inconsistente** — catálogo usa `goldfish-*` (draft, loop, verify, drift, brainstorm, bootstrap, resolve); "Hands inteligente y autónomo" rompe convención. | zoom-out | Debería versionarse (`hands v3`) o extenderse via subcomando (`hands-intel`). |
| N2 | **"Usuario no decide lo no importante" — frontera es política, no técnica** — varía por usuario/contexto; requiere modelo de valores que sistema no tiene. | inventive-catalyst | Política configurable; decision log con criterio ajustable. |
| N3 | **Auto-detección terreno ≠ auto-detección necesidades** — `generar_terreno_auto()` (hands-run.py:677-684) solo detecta stack (Cargo.toml, package.json, pyproject.toml, go.md); no skills, tests, partición, revisores. | codebase-details | Concepto sugiere inteligencia contextual; código solo detecta lenguaje. |
| N4 | **Gate `--partial` omite `type_check` y `no_toca`** — declare `N/A` "omitido en --partial (se valida en --aggregate)" (verify-hands.py:566-571). Falsa sensación de seguridad. | codebase-details | Usuario ve "VERIFIED" en gate parcial pero checks críticos sin validar hasta final. |
| N5 | **Contexto asumido sin declarar** — ≥3 commits previos + archivo preferencias usuario como precondición mínima no dicha. | design-critic | |

## Tensiones no resueltas

| Tensión | Lentes que tiran en direcciones distintas | Decisión no tomada |
|---------|------------------------------------------|-------------------|
| **Autonomía vs Agencia del usuario** | zoom-out/inventive-catalyst/structural: motor determinista preserva agencia; comprehension/design-critic: "autónomo" implica iniciativa del sistema | ¿El sistema propone y usuario confirma en hitos (declarativo) O sistema actúa y usuario corrige (reactivo)? |
| **Validación síncrona (gate por paso) vs Asíncrona (lotes + rollback)** | inventive-catalyst/structural: validación por hito serializa → cuello botella humano; implementation-readiness: gate micro-paso vs lote sin decidir | ¿Latencia humana aceptable O throughput con rollback automático? |
| **Inferencia automática (ML/heurística) vs Catálogo descubrible filtrado** | codebase-details: skills explícitas ya existen; zoom-out: auto-detección stack existe pero no needs; comprehension: "detecta" sin definición | ¿Sistema adivina intención O usuario elige de catálogo con autocompletado? |
| **Extensión evolutiva de /hands vs Reescritura motor nuevo** | implementation-readiness: decisión cero faltante; structural: acoplamiento crítico si capa suelta; zoom-out: YAGNI favorece extensión | ¿Hooks en Paso 3-4 de hands-run.py O nuevo motor con migración estado? |
| **Protocolo declarativo (IaC) vs Conversacional (LLM)** | inventive-catalyst: Terraform/Nix/K8s probado > asistente conversacional; structural: DSL declarativo + conversacional solo exploración | ¿Híbrido con DSL para tareas conocidas O 100% conversacional? |

## Oportunidades de reutilización (con file:line)

| Capacidad | Ubicación real | Estado |
|-----------|----------------|--------|
| Runner determinista con worktrees, estado persistente, idempotencia | `scripts/hands-run.py` (líneas 1-300) | ✅ Producción |
| Gate determinista 10 checks (conformidad, tipo, frescura, no_toca, tests, evidencia, progreso, integración, seguridad, rendimiento) | `scripts/verify-hands.py` | ✅ Producción |
| Observer 7 métricas + baseline comparison + detección anti-patrones | `scripts/hands-observer.py` | ✅ Producción |
| Terrenos agnósticos stack (Rust/Node/Python/Go) versionados JSON | `reference/terrenos/*.json` | ✅ Catálogo curado |
| Plan schema v2 YAML (tasks, subagentes, skills, deps, evidencias) | `reference/plan-schema.yaml` | ✅ Esquema validado |
| Skills inventario 46 skills mapa curado por flujo | `reference/skills-flujo.md` | ✅ Documentado |
| Loop autónomo con self-check, gate on evals, recovery | `skills-flujo.md:66,85` (`continuous-agent-loop`) | ✅ Skill disponible |
| Safety guard (Careful/Freeze/Guard modes) | `skills-flufo.md:47,112` (`safety-guard`) | ✅ Skill disponible |
| Intent-driven development (ambigüedad → acceptance criteria verificables) | `skills-flujo.md:58,102` (`intent-driven-development`) | ✅ Skill disponible |
| Voz al operador contractual (qué se hizo, qué se pide, qué pasa tras respuesta) | `goldfish/voz-operador.md` | ✅ Contrato vigente |
| Rechazo en una línea con alternativa concreta | `commands/hands.md:36-42` | ✅ Protocolo vigente |

---

## Voz al operador (3-5 líneas)

**Qué encontraron las revisiones:** El concepto "Hands inteligente y autónomo" describe un sistema que **no existe** y que **ya existe** simultáneamente. No existe: tags, auto-detección de necesidades, consulta activa, validación incremental, funciones de evidencia (crash runtime). Ya existe (100% capacidades): runner determinista, gates medidos, observer con métricas, terrenos, skills, plan v2, loop autónomo, safety guard, intent-driven development, voz operador contractual. El concepto no declara **problema raíz medido hoy**; reinventa lo construido; viola **decisiones cero** de `/hands`; introduce **bola de lodo** arquitectónica (mezcla motor determinista + LLM-app sin necesidad); y deja **100% del comportamiento abierto** (8 ambigüedades, 0 decisiones cero).

**Tensión que hay que conocer:** Autonomía vs agencia del usuario. El motor actual pone al operador al mando (puertas de entrada, gates, aprobación explícita). La capa "inteligente" propuesta invierte el control (sistema retiene iniciativa, usuario valida pasivamente → automation bias). No hay punto dulce estable sin protocolo de escalada con umbrales medibles.

---

## Decisión del operador

- [ ] **0: Quedarnos con la idea y refinarla** — Descripción: qué cambiaría para resolver los 7 Blockers y 14 Majors (declarar problema raíz medido, elegir una lectura por cada ambigüedad, alinear con decisiones cero de /hands, definir contratos entre capas, demostrar que skills existentes no resuelven el problema).
- [ ] **1: Escribir ya la especificación** — Descripción: se redacta `docs/designs/<tema>.md` sección a sección con visto bueno; `/goldfish-draft`. **Solo si** los 7 Blockers están resueltos y hay evidencia de que el runbook determinista actual falla en el problema raíz declarado.

_Genere `concepts_brief-hands-robusto.md` — Sintetizador Goldfish_
