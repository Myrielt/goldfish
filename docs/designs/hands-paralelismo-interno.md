---
estado: "plan de implementación — v7: baseline medible antes del andamiaje"
fuente: "docs/auditorias/concepts_brief-hands-paralelo.md (brief consolidado con corrección de contexto)"
fecha: "2026-11-18"
version: 7
---

# Plan: Paralelismo interno de /hands (medir antes de construir)

## Norte

**Problema:** `/hands` ejecuta tareas en serie y, además, no puede demostrar cuándo una ejecución es correcta. El enjambre actual (`scripts/hands-run.py enjambre`) paraleliza *entre* tareas independientes con worktrees aislados y verificación de merge (`merge-check`, que comprueba y no fusiona), pero no paraleliza *dentro* de una tarea, no tiene contrato de superficie validado por el sistema y no produce evidencia verificable de lo que cada agente hizo. El resultado es un estado único de éxito que mezcla cuatro cosas distintas: que el agente terminara, que respetara el contrato, que se validara lo que dice haber validado y que la integración siguiera siendo correcta.

**Objetivo:** Añadir paralelismo intra-tarea **sobre un sistema que primero sepa distinguir corrección de confianza en la validación**. Antes de despachar sub-agentes, el flujo debe emitir un contrato de evidencia por tarea, medir su coste real contra un baseline reproducible y convertir cada fallo relevante en un control ejecutable con prueba de regresión.

**Métrica primaria:** coste por cambio aceptado, no coste por tarea completada. Un agente barato que necesita cuatro revisiones es más caro que uno que entrega un cambio válido a la primera.

---

## Base real (lo que existe hoy, medido 2026-11-18)

| Componente | Archivo | Capacidad actual | Gap vs objetivo |
|---|---|---|---|
| **Runner** | `scripts/hands-run.py` | `start`, `task`, `verify`, `report`, `status`, `norte`, `enjambre` (runs hermanos), `merge-check` (verifica y reporta; no fusiona) | No despacha sub-agentes intra-tarea; no emite evidencia estructurada; un solo estado de resultado por tarea |
| **Gate** | `scripts/verify-hands.py` | 8 checks (6 efectivos + 2 condicionales por terreno): `runtime_freshness`, `impresion_prohibida`, `git_branch`, `git_dirty`, `db_colgada`, `migraciones_aplicadas`, `suite_corrida`, `artefacto_ejecucion` | No `--partial`/`--aggregate`/`--plan`; no valida `no_toca`; 1 `--terreno` por invocación |
| **Observador** | `scripts/hands-observer.py` | Salud del flujo: runs colgados, convergidos con pendientes, report sin verify, gate en FALSE, tareas sin nota, revertidos, subestimación, skills sin registrar | No mide coste de coordinación ni tasa de regresión; no consume evidencia por tarea |
| **Terrenos** | `reference/terrenos/*.json` | `rust-demo`, `bun-opencode`, `front-demo` + auto-detect | Sin `test_mapping`; sin declaración de type-check |
| **Skills** | `reference/skills-flujo.md` | 46 skills activas declaradas (la tabla tiene 47 filas; dos sin descripción) | Declaradas por tarea (`--skills` en `task`), no asignadas al despachar |
| **Agentes revisores** | `agents/lint.md`, `agents/tester.md`, `agents/security-auditor.md` | Existen 3 agentes OpenCode; despacho manual | No despacho automático |
| **Estado** | `.goldfish/runs/<tema>.json` | Memoria persistente; tareas, verify, norte, pendientes, gates | Sin resultado por ejes; sin evidencia; sin registro de fallos |

**Estado de implementación: 0%.** Ninguna etapa de este plan tiene código. Etapa 0a está PENDIENTE: no existe script de medida ni informe de baseline. Etapa 0b está PENDIENTE: no existe flag `--plan`, ni parser YAML, ni schema, ni contrato de evidencia.

---

## Decisiones de arquitectura (resueltas — las seis últimas son nuevas en v6)

| # | Decisión | Resolución | Alternativas descartadas / evidencia |
|---|---|---|---|
| **D-01** | **Baseline: medir antes de cualquier andamiaje** | El baseline v1 mide el flujo secuencial actual sin `--plan` y se publica **antes** de construir parser, evidencia o ejes (Etapa 0a). El andamiaje llega después (Etapa 0b) y se evalúa contra ese baseline. | Descartado: exigir `--plan` para medir (dependencia circular). Descartado: empaquetar la medición con el andamiaje (el primer dato llegaría tras siete entregables y el efecto del paralelismo quedaría mezclado con el coste de la evidencia). |
| **D-02** | **Dependencias externas: reutilizar primero** | Base en `hands-run.py` + `enjambre`. `claude-devfleet` y `parallel-execution-optimizer` no se adoptan sin una carencia concreta demostrada contra el baseline. | Descartado: adoptar framework externo antes de medir. Cierre de esta decisión exige lista de carencias medida, no opinión. |
| **D-03** | **Despacho: un runtime (OpenCode)** | Adaptador único `opencode run --agent`. `claude-code` no es dependencia. | Descartado: dos runtimes, dos modelos de skill, dos auth. |
| **D-04** | **Contrato de superficie: rutas explícitas** | `toca[]` y `lee[]`: rutas relativas al repo. Globs solo con regla de expansión declarada. `no_toca[]`: rutas o patrones con resolución determinista. La validación inspecciona todos los archivos modificados, no solo los declarados. | Descartado: globs libres (hacen `no_toca` inválido). |
| **D-05** | **Base del diff: commit de referencia** | Cada ejecución guarda `base_commit` (SHA). `no_toca` se valida contra ese commit. Si el commit desaparece, el gate falla explícitamente. | Descartado: `HEAD~1` y `main` (rompen con DAG). |
| **D-06** | **Mapeo de tests: campo versionado** | `test_mapping` vive en el terreno JSON y se añade cuando se implemente `--partial`. No se infiere por convención de nombres. | Descartado: convención implícita (tests junto a src del mismo crate). |
| **D-07** | **Worktrees: un solo propietario** | `enjambre` extendido es el único ciclo de vida de worktrees, merge y gates. `dispatch` no mantiene una implementación paralela. | Descartado: dos motores de worktrees. |
| **D-08** | **YAML: contrato mínimo con DAG** | v1: `version`, `tasks[]` con `id`, `toca[]`, `terreno?`, `dependencias[]`. Sub-agentes no se declaran en v1: se derivan de `--subagentes N` con partición determinista de `toca[]` ordenado. Validación: IDs únicos, referencias existentes, sin ciclos, rutas existentes, versión de schema. | Descartado: siete campos desde el día uno (campos muertos hasta etapas lejanas). |
| **D-09** | **Resultado: cuatro ejes independientes** | Toda tarea registra `ejecucion`, `conformidad`, `validacion`, `integracion`. No existe un estado `success` agregado. | Descartado: un booleano de éxito (convierte "no evaluado" en verde). |
| **D-10** | **Evidencia: el agente declara, el sistema verifica** | El registro de evidencia se construye con hechos que el orquestador puede comprobar (git, exit codes, gates). Lo que solo declara el agente se marca `declarado`; lo que el sistema no puede comprobar se marca `no_verificado`, nunca `ok`. | Descartado: aceptar el autoinforme del agente como prueba de conformidad. |
| **D-11** | **Evaluación: coste por cambio aceptado** | Métrica primaria = (tiempo + tokens) / cambios aceptados. Se miden además aceptación inicial, regresión, retrabajo, coordinación e intervención humana. | Descartado: medir solo latencia y throughput (premia entregas que luego se revert). |
| **D-12** | **Fallos: control ejecutable o no está resuelto** | Todo fallo relevante entra en un registro con causa raíz, control, prueba de regresión y estado. Un fallo recurrente reabre el control; no se acumula como advertencia en prosa. | Descartado: lista de Blockers como memoria del sistema. |
| **D-13** | **Parada: condiciones explícitas** | Cuatro disparadores: bloqueo inmediato, reintento controlado, incidencia al backend, decisión del operador. Umbrales derivados del baseline. | Descartado: reintentos indefinidos con presupuesto implícito. |
| **D-14** | **Evaluación de decisiones: una por vez** | Cada etapa cambia un mecanismo, contra baseline congelado, con hipótesis y umbral de conservación. Si no mejora ni resuelve un requisito obligatorio, se revierte. | Descartado: cambiar cinco mecanismos y atribuir la mejora al conjunto. |

---

## Modelo de resultado por tarea (D-09)

Cuatro ejes independientes. Ninguno se deduce de otro.

| Eje | Pregunta | Fuente de verdad | Valores |
|---|---|---|---|
| **Ejecución** | ¿El agente terminó y produjo los artefactos esperados? | Runner: exit code, artefactos declarados, worktree existente | `correcta` · `fallida` · `incompleta` |
| **Conformidad** | ¿Respetó `toca`, `lee`, `no_toca` y `dependencias`? | Sistema: `git diff` contra `base_commit` comparado con el plan | `conforme` · `violada` · `no_evaluable` |
| **Validación** | ¿Qué se ejecutó, qué pasó y qué quedó sin comprobar? | Gate: checks ejecutados, exit codes, checks omitidos | `completa` · `parcial` · `no_ejecutada` |
| **Integración** | ¿El resultado combinado sigue siendo válido? | `--aggregate` sobre el worktree fusionado | `valida` · `invalida` · `no_ejecutada` |

**Regla de agregación:** `--aggregate` verde solo fija `integracion=valida`. No fija `conformidad` ni `validacion`. Una tarea puede tener ejecución correcta, conformidad correcta y validación parcial; el sistema lo muestra así y no lo convierte en verde global.

**Regla de ausencia:** un eje sin medición se registra `no_evaluable`, `no_ejecutada` o `no_verificado`. Nunca se rellena por defecto con el valor favorable.

---

## Contrato de evidencia (D-10)

Cada tarea produce un registro JSON verificable. El agente declara; el sistema comprueba. Ubicación: `.goldfish/runs/<tema>/evidencia/<tarea>.json`.

```json
{
  "version": 1,
  "tarea_id": "dominio-movimientos",
  "intencion": {
    "esperado": "endpoint de movimientos con validación de saldo",
    "restricciones": ["no_toca: crates/domain/src/traits.rs"],
    "origen": "plan_yaml"
  },
  "cambios": {
    "base_commit": "3f2a1c9",
    "archivos_modificados": ["crates/domain/src/movimientos.rs"],
    "diff_sha256": "9c1e...",
    "origen": "git"
  },
  "verificacion": [
    {"comando": "verify-hands.py --partial --tarea dominio-movimientos", "exit": 0, "checks": ["runtime_freshness", "suite_corrida"], "omitidos": ["git_dirty"], "fecha": "2026-11-18T10:31:00Z"}
  ],
  "desviaciones": [
    {"tipo": "dependencia_descubierta", "detalle": "el contrato de saldo vive en otro crate", "origen": "agente"}
  ],
  "integracion": {"commit": null, "gate": "no_ejecutado"},
  "resultado": {
    "ejecucion": "correcta",
    "conformidad": "conforme",
    "validacion": "parcial",
    "integracion": "no_ejecutada"
  }
}
```

**Campos y responsabilidad:**

| Campo | Quién lo llena | Cómo se comprueba |
|---|---|---|
| `intencion` | Diseñador (plan YAML) | El sistema lo copia del plan; si el plan no lo declara, el campo falta y el gate lo marca |
| `cambios` | Sistema | `git diff --name-only base_commit..HEAD` y hash del diff |
| `verificacion` | Sistema | Comandos realmente ejecutados con exit code capturado |
| `desviaciones` | Sistema y agente | Las de contrato las detecta el sistema; las de descubrimiento van marcadas `origen: agente` y no cuentan como verificadas |
| `integracion` | Sistema | Resultado de `--aggregate` sobre el worktree fusionado |
| `resultado` | Sistema | Derivado de los cuatro ejes, no de un campo libre |

**Prohibiciones:**
- Un campo `conformidad` no puede venir del texto del agente.
- Un check omitido no cuenta como pasado; se registra en `omitidos`.
- Un registro sin `base_commit` no es evidencia: es una declaración.

**Usos:** comparar ejecuciones entre modelos y entre etapas, detectar qué tipo de tarea necesita más supervisión y alimentar el registro de fallos.

---

## Protocolo de evaluación (D-11 y D-14)

### Baseline congelado

El baseline se mide en Etapa 0a, antes de cualquier andamiaje, con el runner tal como existe. Se congela una versión de referencia (commit + comando + hardware) y toda comparación posterior se hace contra ella, no contra la etapa inmediatamente anterior.

La comparación de Etapa 1 tiene dos referencias: **0a** (flujo original) y **0b** (flujo original más evidencia). El efecto del despacho se lee contra 0b; el coste del andamiaje se lee entre 0a y 0b. Sin ese punto intermedio, cualquier diferencia se atribuye al paralelismo y el umbral de conservación no significa nada.

### Métricas

| Métrica | Definición | Fuente | Baseline v1 |
|---|---|---|---|
| **Coste por cambio aceptado** (primaria) | (tiempo de pared + tokens) / cambios que pasan `--aggregate` sin corrección | Evidencia + uso del runtime | por medir |
| Tasa de aceptación inicial | tareas que pasan gates sin corrección / tareas despachadas | Evidencia | por medir |
| Tasa de regresión | cambios verdes que fallan después de integrarse / cambios verdes | Incidentes post-merge | por medir |
| Retrabajo | tiempo y tokens en corregir entregas rechazadas | Evidencia (duración por fase) | por medir |
| Coste de coordinación | tiempo y tokens en planificar, revisar y resolver conflictos | Evidencia (fases) | por medir |
| Intervención humana | decisiones escaladas al operador / tareas | Estado del run | por medir |
| Tiempo hasta integración válida | desde dispatch hasta `--aggregate` verde | Evidencia (timestamps) | por medir |

**Tokens:** si el runtime no expone consumo, el campo se registra `no_verificado` y la métrica se calcula solo con tiempo y número de ejecuciones. No se estima a ojo.

### Dos objetivos separados

- **Minimizar coste con calidad mínima:** umbral de aceptación inicial y tasa de regresión fijados antes de medir.
- **Maximizar calidad con presupuesto:** presupuesto de tiempo y tokens fijado antes de medir.

No se mezclan en una sola cifra. Una etapa puede mejorar una y empeorar la otra; eso es un resultado, no un empate.

### Protocolo por etapa (una decisión a la vez)

1. Congelar la versión de referencia.
2. Elegir un problema concreto y medible.
3. Implementar **un** control nuevo.
4. Repetir las mismas tareas en condiciones comparables.
5. Comparar corrección, retrabajo, coste y tiempo contra el baseline.
6. Conservar el cambio solo si mejora el resultado o resuelve un requisito obligatorio. Si no, revertir.

Cada etapa del plan lleva hipótesis y umbral de conservación. Sin ellos, la etapa no se inicia.

---

## Registro de fallos (D-12)

Un fallo que se repite no es una advertencia: es un control que falta. Registro en `.goldfish/fallos.jsonl`, una línea por fallo.

```json
{
  "id": "F-001",
  "fecha": "2026-11-18",
  "fallo": "El documento declaró 'Fase 0 validada' sin código que la implementara",
  "ejecucion": "goldfish-loop ronda 3",
  "causa_raiz": "prueba_insuficiente",
  "control": "Regla de cierre: decisión + implementación + evidencia",
  "prueba_regresion": "python3 verify.py docs/designs/hands-paralelismo-interno.md --json /tmp/cierre.json",
  "estado": "corregido"
}
```

**Causas raíz admitidas:** `contrato_ausente`, `error_orquestador`, `incumplimiento_agente`, `integracion_defectuosa`, `prueba_insuficiente`.

**Estados:** `detectado` → `corregido` → `verificado` → `reabierto`.

**Regla de verificación:** un fallo solo pasa a `verificado` cuando la prueba de regresión falla sin el control y pasa con él. Si no se puede construir esa prueba, el fallo queda en `corregido` y se declara la limitación.

**Regla de recurrencia:** un Major o Blocker que repite un ámbito ya corregido reabre el fallo (`reabierto`) y obliga a revisar el control, no a añadir una instrucción al prompt.

---

## Reglas de parada y escalado (D-13)

| Condición | Disparador | Acción | Estado del run |
|---|---|---|---|
| **Bloqueo inmediato** | Violación de `no_toca`, migración incompatible, ciclo en el DAG, restricción obligatoria incumplida | Parar tarea y run. Preservar worktrees. No reintentar. | `bloqueado` |
| **Reintento controlado** | Error recuperable con causa identificada y estrategia distinta | Reintentar hasta N veces (N del baseline), registrando causa y estrategia | `reintento` |
| **Incidencia al backend** | Una tarea de frontend descubre contrato ausente, API incorrecta o necesidad de tocar backend | No editar el backend. Emitir incidencia con evidencia y propuesta. | `escalado_backend` |
| **Decisión del operador** | Alternativas arquitectónicas incompatibles, requisitos ausentes, presupuesto de reintentos agotado | Pausar. Notificar con Efecto + Acción. | `escalado_operador` |

**Antes del baseline:** solo está activo el bloqueo inmediato y N = 1. Los umbrales de tiempo y coste no se inventan; se fijan con los datos de Etapa 0a.

---

## Plan de implementación por etapas

### Etapa 0a — Baseline medible (PENDIENTE)

Primer entregable del plan. Se ejecuta con `hands-run.py` tal como existe hoy: sin `--plan`, sin schema, sin evidencia y sin cuatro ejes. Su único propósito es producir el dato contra el que se juzgará todo lo demás.

**Entregables:**
1. **Script scripts/measure-baseline.py**: repite el flujo secuencial cinco veces sobre una lista fija de tareas y registra tiempo de pared, comandos invocados, exit codes y resultado del gate.
2. **Lista fija de tareas de medida**: fichero versionado con las tareas y el criterio por el que se eligieron. Sin lista fija no hay comparación entre etapas.
3. **Informe de baseline** en docs/auditorias/baseline-paralelismo-<fecha>.md: comando exacto, commit, hardware, mediana por tarea, desviación, metodología y limitaciones.

**Criterio de aceptación:**
```bash
python3 scripts/measure-baseline.py --runs 5 --out docs/auditorias/baseline-paralelismo-2026-11-18.md
# → 5 runs completados; mediana y desviación por tarea
# → comando, commit y hardware registrados en el informe

cat docs/auditorias/baseline-paralelismo-2026-11-18.md
# → metodología y limitaciones escritas; ningún umbral inventado
```

**Hipótesis:** el flujo secuencial actual deja un margen de mejora medible, o no lo deja.

**Umbral de conservación:** no aplica. Esta etapa no se conserva ni se revierte: se mide. Si el resultado desautoriza el proyecto, se registra y se para.

**Gate:** las Etapas 0b a 6 no empiezan hasta que el informe esté publicado. Si el baseline muestra que el flujo secuencial ya cumple los umbrales de calidad y coste que el operador fije, el plan se cancela. Es un resultado válido.

---

### Etapa 0b — Andamiaje: schema YAML, parser, cuatro ejes, evidencia, fallos y parada (PENDIENTE)

Va después del baseline por una razón concreta: empaquetar el andamiaje con la medición retrasaba el primer dato hasta después de siete entregables e impedía separar el coste del andamiaje del efecto del paralelismo.

**Entregables:**
1. **Schema YAML v1** en reference/plan-schema.yaml: `version`, `tasks[]` con `id`, `toca[]`, `terreno?`, `dependencias[]`. Validación: IDs únicos, referencias existentes, sin ciclos, rutas existentes, versión de schema.
2. **Parser YAML y flag `--plan`** en `scripts/hands-run.py`: carga, valida y crea el run con tareas pendientes. El flag `--tasks` ya existe en `start`; junto a `--plan` no se usa, porque las tareas vienen del fichero.
3. **Modelo de cuatro ejes** en el estado del run: cada tarea guarda `ejecucion`, `conformidad`, `validacion`, `integracion`.
4. **Contrato de evidencia v1**: `hands-run.py` emite el registro de evidencia por tarea para ejecución secuencial. `cambios`, `verificacion` e `integracion` los llena el sistema; nada se deduce del texto del agente.
5. **Registro de fallos v1**: `.goldfish/fallos.jsonl` con schema, y la entrada semilla F-001 (falso "Fase 0 validada").
6. **Reglas de parada v1**: estados `bloqueado`, `reintento`, `escalado_backend`, `escalado_operador` reconocidos por el runner y presentes en la evidencia.

**Lo que esta etapa NO exige:** `--partial`, `--aggregate`, `test_mapping` ni validación filtrada por tarea. Todo eso pertenece a Etapa 2. En 0b, `validacion` se deriva del gate completo: `completa` si el gate corrió entero, `parcial` si el terreno dejó checks N/A, con los omitidos listados. `conformidad` compara el diff contra `base_commit` usando los campos que el schema v1 declare (`toca[]` y `dependencias[]`); `lee[]` y `no_toca[]` se registran `no_evaluable` hasta que el schema los incluya.

**Criterio de aceptación:**
```bash
# 1. Parser valida y rechaza
hands-run.py start test-etapa0b --approved "test" --plan plan-etapa0b.yaml
# → run con las tareas del plan (id, toca[], terreno?, dependencias[])
hands-run.py start test-etapa0b --approved "test" --plan plan-invalido.yaml
# → exit 1 con "ciclo en dependencias" / "ruta inexistente" / "ID duplicado"

# 2. Evidencia emitida en ejecución secuencial, sin gate parcial
cat .goldfish/runs/test-etapa0b/evidencia/<tarea>.json
# → base_commit, archivos_modificados, comandos con exit, cuatro ejes
#   validacion derivada del gate completo, con omitidos listados
#   conformidad calculada desde git diff, no desde texto del agente

# 3. Fallo semilla registrado
cat .goldfish/fallos.jsonl
# → F-001 con causa_raiz, control y prueba_regresion

# 4. Reglas de parada reconocidas
hands-run.py status test-etapa0b
# → una tarea cuyo diff sale de toca queda en `bloqueado`, no en `reintento`
```

**Archivos a tocar:** `scripts/hands-run.py` (`--plan`, parser, evidencia, estados), reference/plan-schema.yaml, `.goldfish/fallos.jsonl`.

**Hipótesis:** la emisión de evidencia no encarece el run secuencial más allá del margen declarado en el informe de Etapa 0a.

**Umbral de conservación:** la sobrecarga de evidencia no puede superar el margen declarado en 0a. Si 0a no fijó margen, se fija antes de iniciar 0b y se registra en el informe. Si se supera, se reduce el alcance del registro antes de continuar.

**Gate:** no se inicia Etapa 1 sin parser validado y evidencia emitida en cinco runs secuenciales.

---

### Etapa 1 — Extender `enjambre` → sub-agentes (despacho único)

**Entregables:**
1. **Subcomando `dispatch`** en `scripts/hands-run.py`: lanza N sub-agentes concurrentes en worktrees aislados vía `opencode run --agent`.
2. **Partición determinista**: los sub-agentes no se declaran en v1; se derivan de `--subagentes N` repartiendo `toca[]` ordenado. Identidad `{tarea}-{i}`. La partición queda en el estado y en la evidencia.
3. **Plantilla de prompt** versionada en el repo, con variables explícitas: `{intencion}`, `{toca}`, `{lee}`, `{no_toca}`, `{terreno}`, `{skills}`, `{max_steps}`. Sin plantilla no hay dispatch.
4. **Adaptador OpenCode único**: ejecuta, captura salida, detecta fallo, cancela y reporta. Un solo camino de código.
5. **Límite de pasos**: se fija en el frontmatter del agente generado (campo `steps` de OpenCode), no en una flag inexistente.
6. **Tracking de sub-agentes** en el estado: id, tarea padre, worktree, estado, pasos, reintentos, partición de `toca`.

**Criterio de aceptación:**
```bash
hands-run.py dispatch test-etapa1 --tarea dominio --subagentes 3
# → 3 worktrees, 3 agentes con steps=N, partición de toca registrada
hands-run.py status test-etapa1
# → sub-agentes a/b/c con estado y worktree
# → evidencia por sub-agente con cuatro ejes
```

**Dependencia:** Etapa 0b. El baseline de 0a es la referencia de comparación.

**Hipótesis:** despachar sub-agentes reduce tiempo hasta integración válida frente al baseline secuencial, sin subir la tasa de regresión.

**Umbral de conservación:** mejora ≥ 20% en tiempo hasta integración válida y tasa de regresión ≤ baseline. Si no, se revierte el despacho y se conserva el resto de Etapa 0b.

---

### Etapa 2 — Gate `--partial` / `--aggregate` + `no_toca` + `test_mapping`

**Entregables:**
1. **Flags en `scripts/verify-hands.py`**: `--partial --tarea <id> --plan <plan>` y `--aggregate --plan <plan>`.
2. **Filtro `--partial`**: se aplica a la partición de `toca` del sub-agente registrada en el estado; checks filtrados: `runtime_freshness`, `impresion_prohibida`, `suite_corrida` (vía `test_mapping`), `migraciones_aplicadas` dentro de `toca`. `git_branch` y `git_dirty` sí se ejecutan: un worktree sucio o en rama incorrecta invalida la evidencia.
3. **Validación `no_toca` en `--aggregate`**: diff del worktree fusionado contra `base_commit`, comparado con `no_toca[]`.
4. **`test_mapping` en terrenos JSON**: campo versionado; sin él, `--partial` no filtra tests y lo declara `no_ejecutada`, no verde.
5. **Type-check por terreno**: campo `type_check` en el terreno (`cargo check` o `tsc`) con directorio y configuración explícitos.

**Criterio de aceptación:**
```bash
# ejecutar desde la raíz del repo: las rutas se resuelven contra ella
verify-hands.py --partial --tarea dominio-a --plan plan-run.yaml --json /tmp/partial.json
# → checks filtrados; git_branch y git_dirty presentes; omitidos listados
verify-hands.py --aggregate --plan plan-run.yaml --json /tmp/agg.json
# → 8 checks + type_check (si configurado) + no_toca vs base_commit
# → exit 1 si FALSE
```

**Dependencia:** Etapa 1.

**Hipótesis:** el gate parcial reduce tiempo de verificación sin ocultar violaciones de contrato.

**Umbral de conservación:** cero violaciones de `no_toca` no detectadas en 10 runs y reducción ≥ 30% del tiempo de gate. Si aparece un falso verde, se revierte `--partial` y queda solo `--aggregate`.

---

### Etapa 3 — Merge, revert y DAG

**Entregables:**
1. **Subcomando `merge`**: squash en la rama del run, `--aggregate`, revert si FALSE.
2. **Revert seguro**: `git reset --hard <base_commit>` solo en la rama del run. `main` no se toca. Worktrees preservados; estado `escalado_operador`.
3. **DAG en `dispatch`**: una tarea no arranca hasta que sus `dependencias[]` estén en `integracion=valida`. El check es del sistema, no del agente.
4. **Check DAG redundante en `--aggregate`**: si una dependencia no estaba válida, el resultado no puede ser verde.

**Criterio de aceptación:**
```bash
hands-run.py merge test-etapa3 --approved "test"
# → FALSE: reset en rama del run; main intacto; worktrees preservados
# → VERDE: push autorizado; estado integracion=valida
hands-run.py dispatch test-etapa3 --tarea tarea-b
# → espera a que tarea-a tenga integracion=valida
```

**Dependencia:** Etapa 2.

**Hipótesis:** el merge automático con revert seguro evita integraciones corruptas sin intervención manual.

**Umbral de conservación:** cero merges corruptos en 10 runs; ninguna escritura en `main` sin autorización.

---

### Etapa 4 — Observabilidad, métricas de coordinación y baseline v2

**Entregables:**
1. **JSONL por evento** en `.goldfish/runs/<tema>/progreso.jsonl`, con semántica operativa: `subtareas` = entradas de la lista de trabajo del sub-agente; `tests` = funciones de test ejecutadas según salida del runner; `false_count` = checks en FALSE del gate (minúsculas por convención de campo JSON; el veredicto sigue siendo FALSE); `retry_count` = reintentos consumidos; `false_detail[]` = check, archivo, línea y mensaje.
2. **Una línea por sub-agente** en stdout, con estado y cuatro ejes.
3. **`scripts/hands-observer.py` reescrito**: consume evidencia y JSONL; calcula las siete métricas del protocolo; publica docs/auditorias/hands-salud-<fecha>.md.
4. **Baseline v2** con paralelismo y comparación explícita contra baseline v1.

**Criterio de aceptación:**
```bash
hands-observer.py --write
# → docs/auditorias/hands-salud-2026-11-18.md con:
#   coste por cambio aceptado, aceptación inicial, regresión, retrabajo,
#   coordinación, intervención humana, tiempo hasta integración válida
#   y comparación contra baseline v1
```

**Dependencia:** Etapas 1 y 2.

**Hipótesis:** el coste de coordinación crece menos que la ganancia de paralelismo.

**Umbral de conservación:** coste por cambio aceptado ≤ baseline v1. Si es mayor, el paralelismo no se generaliza.

---

### Etapa 5 — Límites adaptativos, aislamiento y recuperación

**Entregables:**
1. **Backpressure**: muestreo de CPU/RAM con umbrales derivados del baseline e histéresis. Sin baseline no se activa.
2. **Aislamiento**: `TASK_DB_URL`, `TASK_PORT_BASE` y `CARGO_TARGET_DIR` por sub-agente.
3. **Artefacto y target dir**: el gate resuelve el artefacto del terreno contra el `CARGO_TARGET_DIR` efectivo; si no puede resolverlo, `validacion=no_ejecutada`.
4. **Recuperación**: reintento máximo 2× con estrategia distinta; si persiste, `escalado_operador`.

**Criterio de aceptación:**
```bash
hands-run.py dispatch test-etapa5 --tarea dominio
# → concurrencia reducida bajo presión; cola visible en status
# → evidencia con TASK_DB_URL, TASK_PORT_BASE y CARGO_TARGET_DIR efectivos
```

**Dependencia:** Etapa 4.

**Hipótesis:** el aislamiento de recursos evita interferencias sin coste de compilación desproporcionado.

**Umbral de conservación:** tiempo hasta integración válida ≤ baseline v2. Si la recompilación por target dir aislado domina, se comparte cache y se documenta el riesgo.

---

### Etapa 6 — Skills por sub-tarea y revisión automática

**Entregables:**
1. **Skills versionadas en el plan**: `subagentes[]` con `skills: [{name, version}]`, validadas contra `reference/skills-flujo.md`.
2. **Dispatch con skills**: agente generado con frontmatter que incluye las skills declaradas.
3. **Subcomando `review`**: despacha `lint`, `tester` y `security-auditor` vía `opencode run --agent` en worktrees temporales desde el commit integrado; resultados a la evidencia.

**Criterio de aceptación:**
```bash
hands-run.py dispatch test-etapa6 --tarea dominio
# → agentes con skills declaradas y versión validada
hands-run.py review test-etapa6 --tarea dominio-a
# → 3 revisores en paralelo; resultados en evidencia, no en prosa
```

**Dependencia:** Etapas 3 y 4.

**Hipótesis:** asignar skills por sub-tarea reduce retrabajo.

**Umbral de conservación:** retrabajo ≤ etapa anterior. Si no baja, las skills se asignan por tarea, no por sub-agente.

---

## Dependencias entre etapas

```text
Etapa 0a  (baseline medible, sin andamiaje)
    │
    ▼
Etapa 0b  (schema + parser + 4 ejes + evidencia + fallos + parada)
    │
    ▼
Etapa 1   (dispatch + sub-agentes)
    │
    ├──► Etapa 2  (gate --partial / --aggregate)
    │        │
    │        ├──► Etapa 3  (merge + revert + DAG)
    │        │
    │        └──► Etapa 4  (métricas)                    ← requiere 1 y 2
    │                 │
    │                 ├──► Etapa 5  (límites + aislamiento)
    │                 │
    │                 └──► Etapa 6  (skills + review)    ← requiere 3 y 4
```

**Regla:** no se inicia una etapa sin que sus dependencias tengan el criterio de aceptación ejecutado y la evidencia publicada. Un documento que describe una etapa no la cierra.

---

## Regla de cierre de hallazgos

Un hallazgo no se cierra porque el documento cambie. Se cierra cuando existen las tres cosas:

1. **Decisión explícita** en este documento (con alternativa descartada).
2. **Implementación** en el código, cuando la decisión lo requiere.
3. **Evidencia** reproducible de que el problema ya no ocurre.

Si falta la implementación o la evidencia, el hallazgo queda **abierto con condición de cierre**, no resuelto. Esta regla aplica a todos los ámbitos de esta tabla.

### Trazabilidad de los Blockers (24 ámbitos mapeados)

| Ámbito | Estado en v7 | Condición de cierre |
|---|---|---|
| Etapa 0 exigía evidencia filtrada de Etapa 2 | Decidido (Etapa 0b) | Evidencia derivada del gate completo en 5 runs secuenciales |
| Etapas 1–6 inexistentes (implementación) | Abierto | Código + criterio de aceptación ejecutado por etapa |
| `claude-devfleet` / `parallel-execution-optimizer` no evaluados | Decidido (D-02) | Lista de carencias medida contra baseline |
| Baseline imposible sin `--plan` | Decidido (D-01 + Etapa 0a) | Baseline medido sin `--plan` y publicado antes de iniciar 0b |
| `no_toca` roto con DAG | Decidido (D-05) | `base_commit` por ejecución + test con tarea dependiente |
| `claude-code` / `--skill` / `--max-steps` inexistentes | Decidido (D-03) | Dispatch con `opencode run --agent` y `steps` en frontmatter |
| Contrato de superficie sin schema | Decidido (D-04, D-08) | Schema v1 + parser que rechaza plan inválido |
| `--partial` sin `test_mapping` | Decidido (D-06) | `test_mapping` versionado en terreno + 10 runs sin falso verde |
| Base del diff "pendiente" | Decidido (D-05) | Gate falla si `base_commit` no existe |
| Plantilla de baseline inexistente | Abierto | Baseline v1 publicado en Etapa 0a con lista fija de tareas y 5 runs |
| Regla de alternativas violada | Decidido (D-01…D-14) | Cada etapa conserva o revierte con datos |
| Problema raíz no articulado | Decidido (Norte + D-11) | Coste por cambio aceptado medido |
| Convergencia semántica no resuelta | Abierto por diseño | Límite declarado; `conformidad` nunca afirma semántica |
| Sub-agentes no declarados | Decidido (D-08 + Etapa 1) | Partición determinista registrada en evidencia |
| Prompt sin plantilla | Decidido (Etapa 1) | Plantilla versionada + variables explícitas |
| `--partial` tarea vs sub-agente | Decidido (Etapa 2) | Filtro sobre partición registrada |
| `git reset --hard` en `main` | Decidido (Etapa 3) | Revert solo en rama del run; test de `main` intacto |
| JSONL sin semántica | Decidido (Etapa 4) | Campos definidos y consumidos por el observador |
| `CARGO_TARGET_DIR` rompe artefacto | Decidido (Etapa 5) | Gate resuelve artefacto contra target dir efectivo |
| Un solo estado de éxito | Decidido (D-09) | Cuatro ejes en estado y evidencia |
| Evidencia basada en autoinforme | Decidido (D-10) | `conformidad` calculada por git, no por el agente |
| Fallos como advertencias acumuladas | Decidido (D-12) | Registro con control y prueba de regresión |
| Escalado sin reglas | Decidido (D-13) | Cuatro condiciones y estados en el runner |
| Cambios múltiples sin atribución | Decidido (D-14) | Una etapa, una hipótesis, un umbral |

---

## Riesgos y límites (qué NO cubre este plan)

1. **Convergencia semántica** — `no_toca` y el type-check validan fronteras de archivos y tipos; no garantizan que dos sub-agentes hayan interpretado igual el diseño. `conformidad=conforme` no significa "semánticamente correcto".
2. **Migraciones concurrentes** — el orden se declara en el DAG; no hay validación automática del orden SQL.
3. **Paralelismo intra-sub-agente** — cada sub-agente sigue siendo secuencial.
4. **Modo emergencia** — no se implementa en v7. Si se necesita, se define con las reglas de parada, no al margen.
5. **Dependencias externas** — no se adoptan sin evidencia de carencia (D-02).
6. **Múltiples terrenos en un run** — no soportado. Heterogeneidad = runs hermanos.
7. **Aislamiento de `CARGO_TARGET_DIR` frente a cache** — tensión declarada; se resuelve con datos de Etapa 5.
8. **Tokens** — si el runtime no los expone, el coste se mide en tiempo y ejecuciones. La métrica primaria queda parcialmente `no_verificada`.
9. **Prueba de regresión de fallos de proceso** — no todos los fallos de coordinación producen una prueba binaria; los que no la producen quedan en `corregido`, no en `verificado`.
10. **El baseline puede desautorizar el proyecto** — si el flujo secuencial ya cumple los umbrales, las Etapas 1–6 se cancelan. Es un resultado válido.

---

## Glosario

| Término | Definición |
|---|---|
| **sub-agente** | Proceso `opencode run --agent` aislado en un worktree, con skills declaradas y límite de pasos, despachado por `dispatch`. |
| **enjambre** | Motor único de worktrees para tareas independientes y sub-agentes intra-tarea. |
| **cuatro ejes** | Ejecución, conformidad, validación e integración. Se registran por separado; no hay éxito agregado. |
| **evidencia** | Registro JSON por tarea construido con hechos verificables por el sistema. |
| **declarado** | Dato aportado por el agente que el sistema no ha comprobado. No cuenta como verificado. |
| **no_verificado / no_evaluable / no_ejecutada** | Valores explícitos para la ausencia de medición. Nunca se sustituyen por el valor favorable. |
| **coste por cambio aceptado** | (tiempo + tokens) / cambios que pasan `--aggregate` sin corrección. Métrica primaria. |
| **coste de coordinación** | Tiempo y tokens en planificar, revisar y resolver conflictos. |
| **tasa de regresión** | Cambios verdes que fallan después de integrarse / cambios verdes. |
| **registro de fallos** | `.goldfish/fallos.jsonl`: fallo, causa raíz, control, prueba de regresión, estado. |
| **base_commit** | SHA desde el que arranca una ejecución; base del diff para `no_toca` y el merge. |
| **terreno** | Descriptor JSON en `reference/terrenos/` con sondas del gate. Un solo descriptor compartido por todos los hermanos de un enjambre. |
| **gate** | `verify-hands.py --aggregate` en verde. Única vía a push. |
| **FALSE** | Hallazgo determinista: la realidad contradice lo declarado. |
| **Elefante** | Operador humano con autoridad de diseño. |
| **Norte** | Especificación vigente (este documento + plan YAML). Las manos no rediseñan. |

---

## Invariantes del Norte

Romper uno exige decisión del operador y peso de deriva ≥ 1.

1. **Manos no rediseñan** — la frontera está en el plan YAML (`toca`, `lee`, `no_toca`, `dependencias`, `skills`).
2. **Gate único** — `verify-hands.py --aggregate` verde es la única vía a push.
3. **Sin éxito agregado** — el resultado se publica en cuatro ejes; ningún eje implica otro.
4. **Evidencia sobre declaración** — lo que el sistema no comprueba se marca `no_verificado`.
5. **Sin dependencias externas de orquestación** — base en `scripts/hands-run.py` y `scripts/verify-hands.py`.
6. **Cierre con evidencia** — un hallazgo no se cierra por editar el documento.

---

## Estado del ciclo goldfish-loop

| Ronda | Revisores | Blocker | Major | Nit | Limpia | Cambios |
|---|---|---|---|---|---|---|
| 1 (orig) | 7/7 | 6 | 6 | 2 | NO | Backticks no-ruta eliminados (FALSE 1→0) |
| 2 (orig) | 7/7 | 9 | 14 | 6 | NO | Decisiones D-01 a D-07; métricas; glosario |
| 3 (orig) | 7/7 | 35 | 27 | 18 | NO | v3: plan por fases; "Fase 0 validada" era falso |
| 4 (orig) | 8/8 | 22 | 23 | 16 | NO | v4: Fase 0 PENDIENTE, 0% implementado |
| 5 (nuevo) | 8/8 | 27 | 34 | 31 | NO | v5: ocho decisiones de arquitectura |
| 6 (nuevo) | — | — | — | — | — | v6: cuatro ejes, evidencia, evaluación, fallos, parada |
| 7 (nuevo) | 7/7 | 26 | 28 | 16 | NO | v7: Etapa 0 partida en 0a (baseline) y 0b (andamiaje); hechos contradictorios corregidos |

**Nota de honestidad:** v7 sigue sin implementar nada. Cierra por decisión la circularidad que impedía arrancar —la evidencia de Etapa 0b ya no depende de un filtro de Etapa 2— y separa la medición del andamiaje. Los 24 Blockers restantes siguen abiertos: exigen código o decisiones que este documento no puede tomar solo. El primer entregable ejecutable es scripts/measure-baseline.py.
