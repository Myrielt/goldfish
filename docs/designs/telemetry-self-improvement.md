# Especificación: Telemetría de Automejora Continua para Goldfish

---

## 1. Problema

**Goldfish no detecta deriva semántica spec↔code en tiempo real porque carece de observabilidad de sus propios bucles internos (verify.py, drift, loop, hands).**

El sistema ya posee un bucle de aprendizaje determinista en `verify.py:683-739` (`learn()` → `learned.json` + `journal.jsonl`) que captura patrones asentados (≥2 contestados), promocionables (≥3 aplicados) y ruidosos (≥3 declinados). También tiene `goldfish-drift` (`commands/goldfish-drift.md`) que detecta doc↔code drift, `goldfish-brainstorm` (7 lentes) que explora antes de escribir, `goldfish-verify` (`verify.py`) como comprobación determinista, y `goldfish-loop` (`commands/goldfish-loop.md`, `loop_state.json`) que itera hasta convergencia.

**Ninguno de estos componentes emite telemetría observable.** El operador no ve:
- Qué hallazgos `FALSE`/`STALE` produce `verify.py` en cada pasada
- Qué deriva semántica/estructural detecta `goldfish-drift` antes de que se dispare brainstorm
- Qué lentes de `goldfish-brainstorm` generan qué propuestas
- Qué fixes aplica `goldfish-loop` y si `FALSE` baja (verificación post-fix en `goldfish-loop.md:114-119`)
- Qué sondas ejecuta `hands-run.py` y su resultado (`scripts/hands-run.py`, `verify-hands.py`)

Sin spans que conecten estas piezas, el operador no puede auditar el bucle, medir su eficacia, ni decidir cuándo promover un patrón a `learned.json`. La causa raíz no es "falta de backend" —es **ausencia de instrumentación interna** en los puntos de decisión del port.


---

## 2. Objetivos

### 2.1 Objetivo principal (Fase 1 — Entregable mínimo viable)

**Exportar spans desde los bucles internos de Goldfish y visualizarlos en Phoenix local (`uvx arize-phoenix serve`) para validar que la telemetría aporta valor observable antes de invertir en pipeline completo.**

| Criterio de aceptación | Verificación |
|------------------------|--------------|
| Phoenix arranca con `uvx arize-phoenix serve` en ≤30 s y expone UI en `http://localhost:6006` | `timeout 30 uvx arize-phoenix serve &` → `curl -s http://localhost:6006` devuelve HTML |
| `verify.py` emite spans `goldfish.verify.run` con atributos `goldfish.false_count`, `goldfish.stale_count`, `goldfish.duration_ms` | Ejecutar `python3 verify.py <doc> --json /tmp/out.json` → spans aparecen en Phoenix bajo servicio `goldfish-verify` |
| `goldfish-drift` emite spans `goldfish.drift.scan` con `goldfish.drift.semantic`, `goldfish.drift.structural`, `goldfish.drift.cosmetic` | `/goldfish-drift <dir>` → spans en Phoenix servicio `goldfish-drift` |
| `goldfish-loop` emite spans `goldfish.loop.round` con `goldfish.round`, `goldfish.false_delta`, `goldfish.fixes_applied` | `/goldfish-loop <doc> --max-rondas 1` → spans en Phoenix servicio `goldfish-loop` |
| `hands-run.py` emite spans `goldfish.hands.task` con `goldfish.task_id`, `goldfish.status`, `goldfish.verify_false` | `hands-run.py start ... && hands-run.py verify ...` → spans en Phoenix servicio `goldfish-hands` |
| Spans llegan vía **sidecar OTel Collector** (filelog receiver → OTLP HTTP `localhost:4318/v1/traces`) — NO plugin OpenCode nativo | Collector config `otel-collector-config.yaml` cargado; `docker compose up -d otel-collector` → spans en Phoenix |
| Convención de spans: **custom `goldfish.session.*`** para hooks internos; **`gen_ai.*` solo donde haya LLM real** (p. ej. spans de inferencia en brainstorm si se usa LLM) | Inspección en Phoenix: spans `goldfish.verify.run` tienen `goldfish.session.*`; ningún span interno tiene `gen_ai.model`/`gen_ai.tokens` vacíos |
| **Sanitizer** redacts API keys, rutas absolutas, JWT, secrets antes de exportar | Span attribute `goldfish.prompt` no contiene `sk-`, `/home/`, `eyJ`; test unitario `test_sanitizer.py` pasa |
| **Backend degradable**: default = SQLite local via `ctx.storage` (`~/.config/opencode/goldfish/telemetry/events.db`); OTLP export feature-flagged (`GOLDFISH_TELEMETRY_OTLP=1`) | Sin `GOLDFISH_TELEMETRY_OTLP=1` → eventos en SQLite, cero tráfico de red; con flag → OTLP export habilitado |

### 2.2 Objetivos Fase 2+ (Gateados — no se inician hasta validar Fase 1)

| Objetivo | Gate de entrada | Criterio de aceptación (resumen) |
|----------|-----------------|----------------------------------|
| **Drift→Brainstorm automático**: solo deriva semántica/estructural (`goldfish.drift.semantic>0` \| `goldfish.drift.structural>0`) dispara `/goldfish-brainstorm` | Fase 1 validada + operador aprueba via `voz-operador.md` | 0 brainstorms disparados por deriva cosmética; 100% semántica/estructural disparan brainstorm |
| **Validation gate medible**: `verify.py FALSE=0`, `STALE < threshold`, `latency < threshold`, `coverage > threshold` | Fase 2 validada | Gate evalúa JSON de `verify.py --json` y emite span `goldfish.gate.result` con `pass=true/false` |
| **Promote loop**: artefacto = patch + ADR si arquitectura; operador aprueba via `voz-operador.md` | Fase 3 validada | Patch aplica, `verify.py FALSE` baja, ADR escrito si toca arquitectura, operador confirma en `voz-operador.md` |
| **Almacén dual**: Event store inmutable (OTLP/JSONL append-only) + Experiment store mutable (promote loop) | Fase 1 validada | Event store solo crece; experiment store permite update/delete; ambos consultables por `trace_id` |

### 2.3 Priorización y fuera de alcance (explícito)

| Dentro de Fase 1 | Fuera de Fase 1 (explícito) |
|------------------|-----------------------------|
| Instrumentación interna (verify.py, drift, loop, hands) | Plugin OpenCode nativo (`session.hook`, `event.subscribe`) |
| Sidecar OTel Collector + filelog receiver | OpenInference adapter para Phoenix/Langfuse evals automáticos |
| Convención `goldfish.session.*` + sanitizer | Multi-tenancy, RBAC, quotas por proyecto |
| Backend Phoenix local 1-comando | Langfuse, Phoenix Cloud, Docker Compose multi-servicio |
| SQLite local default, OTLP feature-flagged | Sampling/rate limiting configurado (100% en Fase 1) |
| Event store (append-only) + Experiment store (mutable) | Rollback automático, canary deploy, approval UI |

**Regla**: si Fase 1 no demuestra valor (operador no usa los spans para decidir), el proyecto se detiene. No hay Fase 2 sin validación expresa.


---

## 3. Alternativas

### 3.1 Backend de observabilidad

| Criterio | **Phoenix local** (`uvx arize-phoenix serve`) | Langfuse (self-host) | Langfuse Cloud | OpenTelemetry Collector solo (Parquet + DuckDB) |
|----------|-----------------------------------------------|----------------------|----------------|------------------------------------------------|
| **Comando de arranque** | `uvx arize-phoenix serve` (1 binario, 0 config) | Docker Compose (Postgres + ClickHouse + Redis + 3 contenedores) | Cuenta + API key | `otelcol-contrib --config=collector.yaml` (1 binario) |
| **Licencia** | Apache 2.0 | MIT (core) + Enterprise | Propietario | Apache 2.0 |
| **MCP incluido** | Sí (PXI agent) | No | No | No |
| **Evals/datasets** | Básico (spans + métricas) | Completo (datasets, prompt mgmt, evals) | Completo | Ninguno (solo almacenamiento) |
| **Recursos mínimos** | ~200 MB RAM | ~2 GB RAM (3 servicios) | N/A (cloud) | ~50 MB RAM |
| **Persistencia** | SQLite local | Postgres + ClickHouse | Cloud | Parquet local (append-only) |
| **Dependencia externa** | `uvx` (ya en PATH del port) | Docker + 3 imágenes | Internet + cuenta | Ninguna |
| **Tiempo a primer span** | <30 s | 5-10 min (compose up + migraciones) | Inmediato (tras signup) | <10 s |

**Decisión**: **Phoenix local**.

**Por qué se descartan las alternativas**:
- **Langfuse self-host**: Over-provisioning 3-5x para Fase 1 (3 contenedores, 2 GB RAM, Postgres/ClickHouse/Redis) solo para ver spans. El concepto no usa datasets ni prompt management todavía. Se reevalúa en Fase 2 si el operador pide evals automáticos.
- **Langfuse Cloud**: Introduce dependencia de red, cuenta, API key, y límites de tier gratis. Violenta "local-first zero-deps" y "backend opcional/degradable".
- **OTel Collector + Parquet + DuckDB**: Alternativa válida para almacenamiento analítico zero-infra (spike 2 días propuesto en brainstorm). Se descarta para Fase 1 porque **Phoenix da UI de trazas gratis sin escribir código de visualización**. Collector+Parquet se mantiene como *fallback* si Phoenix no aporta valor.

---

### 3.2 Arquitectura de instrumentación

| Criterio | **Instrumentación interna + OTel Collector sidecar (filelog→OTLP)** | Plugin OpenCode nativo (TypeScript/JS, `session.hook`, `event.subscribe`) | Instrumentación directa OTLP desde Python (sin collector) |
|----------|---------------------------------------------------------------------|----------------------------------------------------------------------------|-----------------------------------------------------------|
| **Acoplamiento a OpenCode** | Cero (lee JSONL que Goldfish escribe) | Alto (hooks internos no versionados; 6 fallos previos en `ADR-agnostico-global.md:10-17`) | Cero |
| **Ciclo de vida** | Independiente (collector arranca/para solo) | Ligado a sesión OpenCode (plugin load/unload) | Ligado a proceso Python |
| **Fiabilidad export** | Collector buffer persistente + retry + batching | SDK OTel en proceso → buffer en memoria (OOM si backend caído) | Igual que plugin |
| **Lenguaje** | Python (verify.py, hands-run.py) + YAML (collector) | TypeScript/JS (ecosistema OpenCode) | Python puro |
| **Acceso a hooks Goldfish** | Directo (instrumentamos `verify.py:683`, `goldfish-loop`, `drift`, `hands-run.py`) | Solo hooks sesión OpenCode (prompt, compaction, fork) — **no ve fases Goldfish** | Directo |
| **Sanitizer** | En Python antes de escribir JSONL | En plugin antes de emitir span | En Python antes de emitir OTLP |
| **Mantenimiento** | Collector es binario estable (upstream); Python es nuestro código | ~0.5 FTE/semana por release OpenCode (histórico) | Nuestro código OTLP frágil |
| **Reutiliza `tracing::` crate** | Sí (`tracing-opentelemetry` + `opentelemetry-otlp` en subscriber Rust si se usa) | No (plugin JS no toca crate Rust) | Sí |

**Decisión**: **Instrumentación interna del port + sidecar OTel Collector (filelog receiver → OTLP)**.

**Por qué se descartan las alternativas**:
- **Plugin OpenCode nativo**: 
  1. Los hooks `session.hook`/`event.subscribe`/`ctx.api` **no existen en este repo** (codebase-details: `grep -r` → 0 resultados). El repo es un port de comandos/agentes que se instala *en* OpenCode, no una integración con SDK.
  2. Hooks internos OpenCode **no son API versionada**; cada release rompe el plugin (6 fallos documentados en `ADR-agnostico-global.md:10-17`).
  3. Plugin solo ve hooks de *sesión* (prompt, compaction, fork) — **no ve fases Goldfish** (verify.py, drift, loop, hands, brainstorm lentes). La telemetría sería ciega al bucle determinista que importa.
  4. Requiere TypeScript/JS, distribución via `~/.config/opencode/plugins/`, ciclo de vida atado a OpenCode.
- **Instrumentación directa OTLP desde Python**: El SDK OTel en proceso usa buffer en memoria por defecto. Si Phoenix/Collector caído, buffer crece → OOM. Collector sidecar da buffer persistente en disco, retry exponencial, batching, y desacopla ciclo de vida. Es el patrón OTel recomendado para producción.

---

### 3.3 Convención de spans

| Criterio | **Custom `goldfish.session.*` + GenAI `gen_ai.*` solo con LLM real** | Solo GenAI `gen_ai.*` para todo (forzar attrs) | Solo custom `goldfish.*` (ningún estándar) |
|----------|-----------------------------------------------------------------------|------------------------------------------------|--------------------------------------------|
| **Interoperabilidad Phoenix/Langfuse** | Parcial (spans GenAI reales funcionan en evals; custom se ven como custom) | Completa (pero attrs vacíos/falsos rompen dashboards/evals) | Ninguna (spans opacos) |
| **Veracidad semántica** | Alta: `gen_ai.model`/`tokens`/`provider` solo donde hay LLM real | Baja: 80% spans internos (verify, drift, loop, hands) no tienen LLM → attrs vacíos | Media: convención propia documentada |
| **Esfuerzo implementación** | Medio: mapeo selectivo + sanitizer | Bajo (un mapeo) pero deuda técnica alta | Bajo |
| **Cumple OTel SemConv** | Sí donde aplica; no fuerza donde no aplica | No (viola convención: attrs requeridos ausentes) | N/A |
| **Valor para operador** | Spans limpios: "esto es inferencia LLM", "esto es verify.py" | Spans ruidosos: inferencias fantasmas contaminan evals | Spans propios: requiere doc custom |

**Decisión**: **Custom `goldfish.session.*` para hooks internos; `gen_ai.*` solo donde haya LLM real**.

**Por qué se descartan las alternativas**:
- **Solo GenAI para todo**: El brainstorm de `inventive-catalyst` (#15, #27) lo demuestra: 80% de spans (verify.py, drift, loop, hands, compaction, fork) no tienen LLM. Forzar `gen_ai.model`/`tokens`/`provider` produce spans vacíos que **rompen dashboards y evals** de Phoenix/Langfuse (exigen attrs requeridos). Es mentira semántica.
- **Solo custom**: Pierde interoperabilidad donde *sí* hay LLM real (p. ej. si brainstorm usa LLM para generar propuestas, esos spans *deben* ser `gen_ai.inference` para que Phoenix evals funcionen). La convención híbrida da lo mejor de ambos mundos.

---

### 3.4 Alcance de Fase 1

| Criterio | **Fase 1 = Exportar spans → ver en Phoenix (stop, validate)** | Fase 1 = Pipeline completo (drift→brainstorm→gate→promote) | Fase 1 = Solo verify.py + drift (sin loop/hands) |
|----------|---------------------------------------------------------------|------------------------------------------------------------|--------------------------------------------------|
| **Tiempo a valor** | Días (instrumentar 4 componentes + collector + Phoenix) | Semanas (triggers, colas, idempotencia, gate, promote loop, ADR) | Días (pero ciego a loop/hands) |
| **Riesgo técnico** | Bajo (spans + collector + UI conocidos) | Alto (13 Decisiones Cero sin resolver, orquestación compleja) | Bajo |
| **Aprendizaje** | Valida: "¿los spans sirven para decidir?" antes de invertir | Asume valor sin validar | Parcial (falta loop/hands que son donde se aplican fixes) |
| **YAGNI** | Cumple: solo lo medible hoy | Viola: construye pipeline sin bottleneck medido | Cumple pero incompleto |
| **Gate natural** | Operador ve spans → decide si sigue | No hay gate (todo o nada) | Operador ve spans parciales → decisión sesgada |

**Decisión**: **Fase 1 = Exportar spans → ver en Phoenix (stop there, validate value)**.

**Por qué se descartan las alternativas**:
- **Pipeline completo en Fase 1**: El brainstorm documenta **13 Blockers de Decisión Cero** (backend, plugin arch, span mapping, drift→brainstorm connection, validation gate, promote loop, OTLP config, sampling/PII, integración comandos, state storage, OpenCode API stability, backend feature parity). Cada uno bifurca la arquitectura. Construir sin resolverlos = reescritura garantizada.
- **Solo verify.py + drift**: El bucle de mejora real ocurre en `goldfish-loop` (aplica fixes, verifica que `FALSE` baja) y `hands-run.py` (ejecuta en producción). Sin telemetría ahí, el operador no ve si los fixes *funcionan*. Fase 1 debe cubrir el bucle completo observable.

---

### 3.5 Resumen de decisiones y ADRs requeridos

| Decisión | ADR sugerido | Estado |
|----------|--------------|--------|
| Backend: Phoenix local | `ADR-001-backend-phoenix.md` | Pendiente (Fase 1) |
| Arquitectura: Instrumentación interna + OTel Collector sidecar | `ADR-002-arch-internal-sidecar.md` | Pendiente (Fase 1) |
| Span convention: `goldfish.session.*` + GenAI selectivo | `ADR-003-span-convention.md` | Pendiente (Fase 1) |
| Faseo: Fase 1 solo export+view | `ADR-004-phasing.md` | Pendiente (Fase 1) |
| Sanitizer obligatorio | `ADR-005-sanitizer.md` | Pendiente (Fase 1) |
| Backend degradable (SQLite default, OTLP flag) | `ADR-006-degradable-backend.md` | Pendiente (Fase 1) |
| Almacén dual (event store + experiment store) | `ADR-007-dual-store.md` | Pendiente (Fase 2+) |

Cada ADR se escribe **cuando la decisión se implementa**, no antes. El operador aprueba via `voz-operador.md` antes de promover a ADR.

