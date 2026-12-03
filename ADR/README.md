# Architecture Decision Records (ADR)

Índice de decisiones arquitectónicas para `/hands`.

| ADR | Título | Estado | Fecha |
|-----|--------|--------|-------|
| [001](001-baseline-first.md) | Baseline medible antes de andamiaje | Aceptado | 2026-11-18 |
| [002](002-dispatch-subagents.md) | Dispatch con sub-agentes y partición toca | Aceptado | 2026-11-18 |
| [003](003-gate-partial-aggregate.md) | Gate --partial / --aggregate + no_toca | Aceptado | 2026-11-18 |
| [004](004-merge-revert-dag.md) | Merge con revert seguro + DAG en dispatch | Aceptado | 2026-11-18 |
| [005](005-observability-metrics.md) | Observabilidad JSONL + 7 métricas + baseline v2 | Aceptado | 2026-11-18 |
| [006](006-backpressure-isolation.md) | Backpressure, aislamiento, reintentos | Aceptado | 2026-11-18 |
| [007](007-skills-review.md) | Skills por sub-agente + review automático | Aceptado | 2026-11-18 |

## Formato ADR
```markdown
# ADR-NNN: Título

## Contexto
Problema que fuerza la decisión.

## Decisión
Qué se hace, conciso.

## Alternativas consideradas
| Opción | Pros | Contras | Por qué no |
|--------|------|---------|------------|

## Consecuencias
- Positivas: ...
- Negativas: ...
- Riesgos: ...

## Validación
Criterio de aceptación ejecutable que confirma la decisión.
```