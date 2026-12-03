# ADR-002: Dispatch con sub-agentes y partición toca

## Contexto
El runner serial ejecuta tareas una a una. El paralelismo intra-tarea requiere partir una tarea en sub-agentes concurrentes, cada uno con su worktree aislado, y recombinar resultados sin violar contratos (`toca`, `no_toca`, `dependencias`).

## Decisión
Implementar `hands-run.py dispatch` con:
1. **Partición determinista**: `toca[]` de la tarea se reparte round-robin entre N sub-agentes (o usa `subagentes[]` declarados en plan v2).
2. **Worktrees aislados**: Cada sub-agente obtiene `git worktree add -b feat/<tema>-<tarea>-<a,b,c> <base_commit>`.
3. **Plantilla Handlebars**: `reference/dispatch-prompt-v1.hbs` con variables `{tarea_id}`, `{toca}`, `{lee}`, `{no_toca}`, `{terreno}`, `{skills}`, `{max_steps}`, `{worktree_path}`.
4. **Ejecución paralela**: Hilos Python + `opencode run --standalone --agent general --format json --auto --archived`.
5. **Tracking**: Estado en `.goldfish/runs/<tema>.subagentes.json` + evidencia por sub-agente.
6. **DAG check**: `dispatch` bloquea si `dependencias[]` no tienen `integracion=valida`.

## Alternativas consideradas
| Opción | Pros | Contras | Por qué no |
|--------|------|---------|------------|
| Procesos hijos sin worktree | Simple | Conflictos git, sin aislamiento, sin rollback | Riesgo de corrupción |
| Thread pool compartido | Menos overhead | Sin aislamiento git, cache contendido | No permite revert por sub-agente |
| Sub-agentes declarados en CLI | Flexible | Propenso a errores, no versionable | Plan v2 declara en YAML |
| Partición aleatoria | Simple | Desbalance carga, no determinista | Round-robin sobre `toca[]` ordenado |

## Consecuencias
- **Positivas**: Aislamiento real (git worktree), partición auditable, reintentos con backoff, backpressure CPU/RAM (Etapa 5), skills por sub-agente (Etapa 6).
- **Negativas**: Overhead worktree (~3s c/u), compilación aislada si `--aislamiento` (CARGO_TARGET_DIR propio), agente `general` tiende a explorar.
- **Riesgos**: Agente no enfocado en tarea → tiempo variable; mitigación: prompt estricto + `max_steps` + reintentos con estrategias.

## Validación
```bash
# Dispatch con plan v2 (subagentes declarados)
hands-run.py dispatch test --tarea modulo-a --ejecutar --model nvidia/stepfun-ai/step-5-preview --aislamiento --reintentar 1
# → worktrees creados, sub-agentes en paralelo, evidencia por sub-agente
```