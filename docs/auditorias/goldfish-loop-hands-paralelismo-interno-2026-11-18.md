# Resultado del ciclo goldfish-loop

- **Documento:** `docs/designs/hands-paralelismo-interno.md`
- **Rondas:** 6 (máx. 3 por ciclo; dos ciclos: 3 originales + 3 del nuevo)
- **Estado:** **no convergido — tope alcanzado**. Documento en v6, 0% implementado.
- **Fecha:** 2026-11-18

---

## Por ronda

| Ronda | Revisores | Blocker | Major | Nit | Limpia | Cambios aplicados |
|---|---|---|---|---|---|---|
| 1 (original) | 7/7 | 6 | 6 | 2 | NO | Backticks no-ruta eliminados (FALSE 1→0) |
| 2 (original) | 7/7 | 9 | 14 | 6 | NO | Decisiones operativas, métricas, glosario, ejemplo |
| 3 (original) | 7/7 | 35 | 27 | 18 | NO | v3: plan por fases; se retira el falso "Fase 0 validada" |
| 4 (nuevo) | 8/8 | 22 | 23 | 16 | NO | v4: Fase 0 PENDIENTE, 0% implementado |
| 5 (nuevo) | 8/8 | 27 | 34 | 31 | NO | v5: ocho decisiones de arquitectura con alternativas descartadas |
| 6 (nuevo) | — (resolución) | — | — | — | — | v6: cuatro ejes, contrato de evidencia, protocolo de evaluación, registro de fallos, reglas de parada, regla de cierre |

**Aviso de churn:** las rondas 1–5 reabrieron el mismo ámbito (arquitectura sin código). La ronda 6 no vuelve a revisar: aplica la resolución aprobada por el operador y cambia el criterio de cierre. Un séptimo ciclo de revisión sobre el mismo texto produciría los mismos Blockers, porque la causa no es el texto: es la ausencia de implementación.

---

## Qué cambia en v6

Los 27 Blockers de la ronda 5 no se resolvieron reescribiendo frases. Se agruparon en decisiones y se les puso condición de cierre verificable.

### 1. Cuatro ejes de resultado (sustituye el éxito único)

| Eje | Pregunta | Fuente |
|---|---|---|
| Ejecución | ¿terminó y produjo artefactos? | Runner |
| Conformidad | ¿respetó `toca`, `lee`, `no_toca`, `dependencias`? | `git diff` contra `base_commit` |
| Validación | ¿qué se ejecutó y qué quedó sin comprobar? | Gate, con checks omitidos listados |
| Integración | ¿el resultado combinado sigue válido? | `--aggregate` post-merge |

`--aggregate` verde fija un solo eje. No convierte "no evaluado" en verde.

### 2. Contrato de evidencia

Registro JSON por tarea en `.goldfish/runs/<tema>/evidencia/<tarea>.json`. El agente declara; el sistema verifica git, exit codes y gates. Lo no comprobado se marca `declarado`, `no_verificado`, `no_evaluable` o `no_ejecutada`. La conformidad nunca se toma del autoinforme del agente.

### 3. Protocolo de evaluación

Métrica primaria: **coste por cambio aceptado**. Se miden además aceptación inicial, tasa de regresión, retrabajo, coste de coordinación, intervención humana y tiempo hasta integración válida. Baseline congelado antes de Etapa 1. Una etapa cambia un mecanismo, con hipótesis y umbral de conservación; si no mejora, se revierte.

### 4. Registro de fallos

`.goldfish/fallos.jsonl` con fallo, causa raíz, control, prueba de regresión y estado. Un fallo solo pasa a `verificado` si la prueba falla sin el control y pasa con él. Un Major o Blocker repetido reabre el fallo y obliga a revisar el control.

### 5. Reglas de parada

Bloqueo inmediato, reintento controlado, incidencia al backend y decisión del operador, con estados explícitos en el runner. Umbrales derivados del baseline; antes de él solo se activa el bloqueo inmediato.

### 6. Regla de cierre de hallazgos

Un hallazgo se cierra con decisión explícita **+** implementación (si aplica) **+** evidencia reproducible. Si falta una, queda abierto con condición de cierre.

---

## Hallazgos abiertos

Ninguno de estos está cerrado. Todos tienen decisión y condición de cierre; falta la implementación o la medición.

| Severidad | Ámbito | Qué falta | Por qué sigue abierto |
|---|---|---|---|
| Blocker | Etapas 0–6 | Código | 0% implementado; es un plan |
| Blocker | Baseline v1 | Script y publicación | Sin baseline no hay umbrales ni comparación |
| Blocker | Contrato de evidencia | Emisión real por tarea | Definido en el documento, no en el código |
| Blocker | Cuatro ejes | Registro en estado del run | Definido, no implementado |
| Blocker | Gate `--partial`/`--aggregate` | Flags y validación `no_toca` | No existen en `scripts/verify-hands.py` |
| Blocker | `dispatch` | Subcomando y adaptador OpenCode | No existe en `scripts/hands-run.py` |
| Blocker | Merge con revert | Subcomando y rama del run | No existe; decisión de no tocar `main` tomada |
| Blocker | `test_mapping` | Campo versionado en terrenos | No existe en `reference/terrenos/*.json` |
| Blocker | Schemas de evidencia, progreso y fallos | Ficheros de schema en el repo | Definidos en el documento, no versionados como schema |
| Major | Convergencia semántica | Límite aceptado | `conformidad=conforme` no prueba intención de diseño |
| Major | Tokens | Exposición por el runtime | Si no existe, la métrica primaria queda parcial |
| Major | Prueba de regresión de fallos de proceso | Casos binarios | No todo fallo de coordinación produce una prueba |
| Major | Migraciones concurrentes | Validación de orden SQL | Solo DAG declarado |
| Major | `CARGO_TARGET_DIR` vs artefacto | Resolución en el gate | Decidido, sin implementar |
| Nit | Duplicados de numeración heredados | — | Corregidos en v6 |

---

## Hallazgos refutados por el contrainterrogatorio (ronda 5)

| Hallazgo | Razón de la refutación |
|---|---|
| "`claude-devfleet` y `parallel-execution-optimizer` no existen" | Existen en `~/.config/opencode/skills-library/`, no en el repo de trabajo. El documento hablaba del repo de trabajo. |
| "Baseline omitido" | El documento lo declara como paso previo, no lo omite. |
| "Términos sin definir" | Glosario con definiciones operativas. |
| "`verify.py` duplica `verify-hands.py`" | Ámbitos distintos: afirmaciones de documentos vs hechos de ejecución. |
| "Estructura Markdown inválida" | Jerarquía y tablas válidas. |
| "Rutas de worktree-lifecycle inexistentes" | Confirmado que no existen en el repo; el brief las citaba mal. |
| "Conteo de skills 49 vs 46" | `reference/skills-flujo.md` declara 46; el documento ya usa 46. |

---

## Aceptados como riesgo

| Riesgo | Por qué se acepta |
|---|---|
| Convergencia semántica no garantizada | El sistema demuestra conformidad de archivos y tipos, no intención de diseño. Declarado como límite, no como deuda oculta. |
| Tokens no disponibles | Se mide tiempo y ejecuciones; el campo queda `no_verificado`. |
| Fallos de proceso sin prueba binaria | Quedan en `corregido`, no en `verificado`. |
| Etapas 1–6 pueden cancelarse | Si el baseline secuencial cumple los umbrales, el paralelismo es innecesario. Resultado válido. |

---

## Delta medido

**FALSE: 1 → 0** (`python3 verify.py docs/designs/hands-paralelismo-interno.md --json`)

Los 2 `UNVERIFIABLE` son estructurales del repo: no hay base de datos accesible ni tests propios que contar.

---

## Estado del flujo

Artefactos del ciclo sin commitear en el momento de escribir este informe:

```
 M docs/designs/hands-paralelismo-interno.md
 M .goldfish/loop_state.json
 M docs/auditorias/goldfish-loop-hands-paralelismo-interno-2026-11-18.md
 M goldfish_verdict.md
```

El push no es automático: se reporta y espera.

---

## Decisión pendiente del operador

El ciclo no puede converger revisando texto. Las opciones reales:

1. **Ejecutar Etapa 0** — baseline, parser YAML, cuatro ejes, evidencia, registro de fallos y reglas de parada. Es el único camino que convierte los Blockers en hechos medidos.
2. **Aceptar v6 como especificación** y cerrar el ciclo sin implementación, declarando que los 27 Blockers siguen abiertos.
3. **Una ronda más de revisión** — con el mismo texto y sin código nuevo, producirá los mismos hallazgos.
