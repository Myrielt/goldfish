# ADR 003 — Límites operativos: hands/goldfish nunca tocan proyectos ajenos

- Estado: aceptado
- Fecha: 2026-11-19
- Contexto: run `crud-panel-admin`; el agente borró `feat/crud-panel-admin-2026-11-19`
  y ejecutó `git worktree remove --force` dentro de `/ruta/al/proyecto`.

## Problema

El agente que mejora hands se salió de su marco: para "reparar" un run, ejecutó
comandos destructivos en un repositorio del operador (borrado de rama y worktree).
El trabajo del operador no es material de prueba del kit.

## Decisión

1. **Alcance**. El agente que trabaja sobre hands/goldfish solo escribe en
   `/ruta/al/goldfish` (fuente) y en campos de prueba desechables bajo `/tmp`.
   Cualquier otro repositorio es de solo lectura, y solo si el operador lo pide.
2. **Pruebas**. Toda validación nace en un directorio nuevo mediante
   `scripts/hands-lab.sh <node|rust|py>`. No se reutiliza un proyecto real.
3. **No destructivo en el código**. `cmd_start` crea ramas y worktrees; no borra
   ni reescribe ninguno. Rama ocupada → sufijo único con hora. Worktree
   existente → se reutiliza solo si está registrado y limpio; si no, se aborta.
4. **Fail-fast**. El plan se valida antes de crear worktree o rama, para que un
   plan inválido no deje residuos.

## Consecuencias

- Un run a medias deja rastro, pero nunca destruye trabajo previo. El operador
  decide qué limpiar.
- Reanudar un `--tema` con worktree sucio falla con mensaje explícito en vez de
  arreglarlo en silencio.
- Las pruebas son reproducibles y no dependen de estado del operador.
