# Síntesis de decisión — BD global / estado centralizado para Goldfish

**Fecha:** 2026-12-03
**Base:** `concepts_brief.md` (rondas 1 y 2), `stateless_architecture_analysis.md`, `stateless_architecture_analysis_partC.md`, `stateless_architecture_analysis_partD_triggers.md`.

## Veredicto

**No a la BD global. Mantener el estado en ficheros (JSON/JSONL/markdown).** El valor real que el operador busca existe, pero se obtiene con un paquete pequeño de fixes sobre los mecanismos actuales, no con un motor de base de datos.

**No a los triggers de BD.** Lo que contiene a un modelo deficiente es el control determinista (`verify-hands.py` con evidencia y exit code, gates de `report`/`merge`, run state atómico), no la activación automática. Un trigger de activación agrava el fallo de autonomía ya documentado en `ADR/003-limites-operativos.md`; `commands/goldfish-loop.md:147-151` prohíbe auto-continuar.

## Corrección de premisa (importante)

Ningún ADR declara "stateless". `ADR/001-baseline-first.md` es baseline-first (medir antes de andamiar). La arquitectura de estado la fijan `ADR/002-dispatch-subagents.md`, `ADR/003-limites-operativos.md`, `docs/ADR-agnostico-global.md` y la ausencia total de código de BD (grep de imports: solo stdlib + PyYAML). Además, la Fase 1 del state dir de `ADR-agnostico-global` **no está implementada**: el estado real vive en `<repo>/.goldfish/` (`verify.py:676-677`, `hands-run.py:139`), no en `~/.config/opencode/goldfish/state/<clave>/` (ese directorio no existe en esta máquina).

## Evidencia medida (no estimada)

| Dato | Valor | Fuente |
|---|---|---|
| Estado visible del repo | 682 líneas, 3 fuentes, 66 ms por consulta | Revisión 2 |
| El grep de 4,7 s | Era sobre 5,2 MB de código, no sobre el estado | Revisión 2 |
| Volumen soportado sin BD | ~100.000 eventos = 1,23 s / 11,4 MB | Parte C |
| Uso real hoy | 4 eventos, 1 repo, 1 operador, 6 runs, 1 máquina | Parte C |
| Escritores del estado | 10 rutas de código + 2 del modelo, todas a ficheros | Parte D |
| Hooks/CI/watcher del kit | Ninguno; solo `.git/hooks/*.sample` | Parte D |
| Concurrencia actual | 0; `dispatch`/`review` son seriales (`hands-run.py:1031-1033`, `:1108`) | Parte C |

## Los cinco argumentos, evaluados

1. **Auditoría / consulta única ("¿qué sabemos de X?").** El dolor no está medido a la escala declarada y el destilado ya existe: `learned.json` (`verify.py:683-739`), `hallazgos_settled` (`commands/goldfish-loop.md:39-44`), `verify-hands.py --json` (`verify-hands.py:625-628`). Lo que falta de verdad es identidad estable y procedencia del hallazgo (clave por texto libre en `verify.py:705`), ya diagnosticado y con remedio decidido en el Paquete A (`docs/ADR-agnostico-global.md:184-210`).

2. **Unir ideas de runs/agentes paralelos.** Hipotético con una parte real: falta un CLI de unión y la identidad canónica. Unir `learned.json` directamente es incorrecto (duplica contadores, `primero` y categorías contradictorias); lo correcto es unir journals y recalcular. No existe merge de estado hoy, y `merge-check` no fusiona (`hands-run.py:660-692`).

3. **Absorber más y más alcance.** Hipotético y YAGNI. El volumen está cubierto de sobra hasta ~100k eventos. Los tipos nuevos exigen migración con o sin BD. El `version` de terreno ni se valida todavía (`verify-hands.py:204-211`): hay deuda de estructura que resolver primero.

4. **Paralelizar sin pisarse, bloquearse ni revertirse.** **Real en el estado, no en el código.** Cuatro defectos concretos: actualizaciones perdidas (`hands-run.py:458/489`), carrera en el meta del enjambre (`hands-run.py:686-690`), `loop_state` único por repo (`commands/goldfish-loop.md:36`), `learned.json` no atómico (`verify.py:738`). Se arreglan sin BD.

5. **Triggers de activación para modelos deficientes.** El objetivo es correcto; el mecanismo no. El trigger de BD solo ve escrituras en la BD, y hoy las escrituras son a ficheros. La contención de modelos débiles ya la hace el control determinista. Alternativa mínima: hook `pre-commit` + CLI único de escritura.

## Paquete de acción propuesto (sin BD)

**P1 — defectos reales de estado (prioridad):**
- `flock` por run para eliminar actualizaciones perdidas.
- `loop_state` por target en vez de uno por repo.
- Escritura atómica de `learned.json` (tmp→replace, `verify.py:738`).
- CLI de unión de journals que recalcule `learned.json` (no fusionar contadores).
- Hash de identidad canónica del hallazgo: `hash(lente, ámbito normalizado, afirmación canónica)` (Paquete A, `docs/ADR-agnostico-global.md:206`).

**P2 — contención:**
- Hook `pre-commit` + CLI único de escritura (valida antes de persistir).
- Validar el `version` del descriptor de terreno (`verify-hands.py:204-211`).
- Mantener/extender los gates "no `done` sin evidencia" (`verify-hands.py:264-387`), no añadir activación automática.

## Condiciones medibles que reabrirían el caso

- **BD central:** ≥100.000 eventos/repo o >50 MB, **y** ≥2 máquinas/operadores escribiendo, **y** >10 merges/semana (o >10 min/día de unión manual), **y** p95 >1 s sostenido, **y** un operador dedicado al motor. Hoy: 0 de 5.
- **Triggers de BD:** en 30 días, ≥2 procesos escribiendo el mismo estado concurrentemente con ≥1 pérdida/corrupción por 100 runs, **y** ≥3 consumidores con fan-out transaccional o ≥2 rutas que eviten el CLI. Hoy: 0 de 2.
- **Índice/consulta derivada:** >10.000 hallazgos con >10 s sostenidos en `verify-hands.py --json` o `verify.py --learn`, **o** una consulta cross-repo que ni `jq` ni SQLite embebido resuelvan.

Si alguna condición se cumple, se abre como **hallazgo medido con `file:line`** sobre el mecanismo existente, no como concepto nuevo.

## Decisión al operador

- **0 — Archivar y cerrar.** El caso no se sostiene con los datos de hoy. Recomendado si no se va a actuar de inmediato.
- **1 — Convertir P1/P2 en tickets o spec.** Recomendado si se quiere capturar el valor real detectado (los cuatro defectos de estado y la identidad canónica). Pasar por `/goldfish-draft` si se formaliza.
- **2 — Implementar P1 ya.** Tocar `hands-run.py`, `verify.py` y `commands/goldfish-loop.md`; cada fix con test.
