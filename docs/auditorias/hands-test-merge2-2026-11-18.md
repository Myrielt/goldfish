# Ejecución de `reference/baseline/diseno-baseline.md`

**Rama:** `feat/test-merge2` · **Worktree:** `/ruta/al/goldfish/.goldfish/worktrees/test-merge2` · **Terreno:** `rust-demo` · **Fecha:** 2026-11-18 · **Tareas:** 1 hechas / 3 totales
**Aprobación declarada:** test merge green

**Métrica de aceptación:** ⚠️ SIN DECLARAR — el run no prueba que terminó

## Hechos medidos

| Veredicto | Comprobación | Resultado | Evidencia |
| --- | --- | --- | --- |
| FALSE | artefacto_ejecucion | ausente: /ruta/al/goldfish/docs/auditorias/hands-test-merge2-2026-11-18.md | un turno de /hands sin artefacto no existe |
| UNVERIFIABLE | db_colgada | sin DATABASE_URL en el entorno | levanta la base del terreno antes de la suite de integración |
| UNVERIFIABLE | migraciones_aplicadas | 25 ficheros en migrations/sql, applied no declarado | pasa --migrations-applied N con la salida de `make migrate` |
| VERIFIED | git_branch | rama=feat/test-merge2 | commits sobre main: 0 |
| VERIFIED | git_dirty | sucio: M  crates/domain/src/lib.rs | A  crates/domain/src/modulo_a.rs | A  crates/domain/src/modulo_b.rs | A  crates/domain/src/modulo_c.rs | git status --porcelain |
| VERIFIED | impresion_prohibida | 0 coincidencias | crates/domain/**/*.rs excluyendo ['/tests/', '/benches/', '_test.rs'] |
| VERIFIED | runtime_freshness | target/debug/api más nuevo que 5 fuente(s) | target/debug/api |
| VERIFIED | suite_corrida | 112 passed, 0 failed en 12 resúmenes | /tmp/test-domain.log |

## Tareas

- modulo-a: **done** — modulo a
- modulo-b: **bloqueado** — modulo b
- modulo-c: **bloqueado** — modulo c

## Pendientes

- run-sin-metrica: lección 10: sin métrica escrita, «terminado» no es falsable; el artefacto no puede cerrar limpio

## Hallazgos de ejecución

_Sin fichero `hallazgos.md` en el run: nada que escalar al Elefante._

_Estado del run: `en-curso` · ronda 1/3 · Norte peso 0 (umbral 1)_
