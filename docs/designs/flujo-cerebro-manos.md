# Flujo cerebro → manos: ejecutar diseños aprobados sin reinventar la rueda

## Problema y objetivo

**Problema:** el protocolo Goldfish cubre el cerebro —idea, diseño, rondas de
revisión, veredicto— y se detiene antes del código. El informe de fidelidad
`docs/auditorias/goldfish-fidelidad-egm-2026-11-12.md` mide el hueco: la fase
del EGM que escribe código con guardrails es «Nada en el protocolo», y la
consecuencia ya se pagó una vez: *el documento se audita con más rigor que el
código que lo implementa* (mismo informe, línea 59). Al otro lado del hueco, los
orquestadores genéricos del entorno (`~/.config/opencode/commands/orchestrate.md`,
`feature-dev.md`, `orch-add-feature.md`) no sirven: citan agentes que este
proyecto no tiene (`planner`, `code-explorer`, `tdd-guide`) y su skill
`orch-add-feature` no está instalada.

**Objetivo:** que un diseño en `docs/designs/<tema>.md`, aprobado por el ciclo
goldfish, se ejecute sobre este workspace Rust con verificación del terreno,
gates humanos y trazabilidad — sin abrir un segundo cerebro que contradiga al
primero. Alcance: el comando de ejecución y su contrato con el protocolo. No se
toca el protocolo goldfish ni las lentes.

## Alternativas consideradas

**1. OpenHands Agent Canvas** (analizado en `~/proyect/OpenHands`, v1.40.0, MIT).
Es frontend React sobre el OpenHands Agent Server y su propia
`docs/architecture.md` declara que *no* ejecuta acciones de agente ni provee el
sandbox: coordina UI, backends y automatizaciones. Sabe hablar con **OpenCode
como agente ACP local** (`docs/ACP_AGENTS.md`), lo que la vuelve otra boca sobre
el mismo agente. **Descartada como manos**: no ejecuta, y duplicaría la TUI de
OpenCode. Queda anotada como opción de supervisión siempre-on si algún día hace
falta panel web con webhooks.

**2. Orchestrator.inc / agent-orchestrator** (analizado en
`~/proyect/agent-orchestrator`, v0.14.11-nightly.202611122237, Apache-2.0, CLI
`ao` v0.10.0). Da lo que pide el problema: worker = agente + worktree + branch
propio (`README.md`), **OpenCode 2 seleccionable como worker** con reviewer
read-only (`docs/superpowers/specs/2026-09-29-opencode-v2-harness-design.md:5`),
API/CLI headless completas (`ao daemon`, `ao spawn`, `ao session ls/send`,
`ao report --needs-input|--stuck|--done` en `docs/cli/README.md:70-136`),
entregable en fichero sin PR obligatorio (`ao spawn --output artifact`,
`docs/cli/README.md:163`) y Kanban con carriles humanos. **No adoptada hoy**,
por tres motivos medidos: (a) producto en-nightly con API en movimiento, sobre
un workspace cuyo terreno es lento y frágil; (b) su orquestador *planifica*
(`README.md`: «It plans the work»), que pisaría al Elefante salvo bypasseándolo
con spawn dirigido; (c) para un operador solo con trabajo secuencial, el coste
de instalación (tmux, daemon, Electron para la UX completa) supera al beneficio.
**Queda como el escalado natural**: cuando el trabajo sea paralelo o de sesiones
largas, el flujo de abajo evoluciona a «spawn de workers AO con el plan
verificado como prompt», sin cambiar el cerebro.

**3. Comando propio sobre el agente `build`**. Es la elegida. Cada pieza ya
existe en el proyecto: las lecciones del terreno (nohup >90 s, binario más
nuevo que la fuente, transacciones colgadas de PG), los subagentes (`lint`,
`tester`, `db-auditor`, `security-auditor`, `git-helper`), las skills
(`tdd-workflow`, `rust-patterns`, `database-migrations`,
`conventional-commit-review`) y el contrato de hallazgo ya versionado. Lo que
faltaba era el dueño del hueco, no un invento. Límite, dicho de entrada: no
paraleliza, no tiene Kanban ni móvil; su puerta de calidad es la misma que ya
tiene el protocolo para los documentos.

## Cómo funciona

1. **Puerta de entrada**: `<ruta>` en `docs/designs/`, con `## Norte` y
   `## Detailed Implementation Plan`, y aprobación demostrable (veredicto en
   `docs/auditorias/` o visto bueno en sesión). Lo que no pasa, vuelve al
   Elefante; las manos no rediseñan.
2. **Preparación**: rama `feat/<tema>`, Norte copiado al runbook, plan partido
   en tareas con estimación registrada. `--dry-run` para solo esto.
3. **Ejecución**: por tarea, test que falla primero, implementación mínima,
   `db-auditor` antes de dar por buena cualquier migración, convención de
   `tracing` desde la primera línea.
4. **Verificación**: `nohup` para todo lo >90 s; `make check` y
   `make test-domain` por bloque; comparar fecha del binario contra la fuente
   antes de concluir nada en runtime; matar `idle in transaction` de PG.
5. **Gates**: revisión (lint + tester, security-auditor si toca el perímetro) y
   commit (`conventional-commit-review` + `git-helper`, push solo con
   aprobación explícita). Los bloqueantes no se parchean: se convierten en
   hallazgo con Efecto y Acción y vuelven al cerebro por `/goldfish-loop`.

El runbook completo vive en `.opencode/commands/hands.md` —fuera de este
documento a propósito: este fichero es la decisión, el comando es la mecánica.

## Frontera con el cerebro (invariante)

**El cerebro nunca escribe código; las manos nunca rediseñan.** Un hallazgo de
ejecución que contradice el diseño es un hallazgo nuevo, con Efecto y Acción,
que se somete al mismo protocolo que auditó el documento. Mutar el plan en
silencio es el mismo defecto que mutar el Norte.

## Endurecimiento (2026-11-13)

La primera versión del runbook dejaba la ejecución **sin artefacto ni medición**:
el documento se auditaba, el código que lo implementaba no. Cerrado con tres
piezas, todas ya existentes en casa y ningún invento nuevo:

1. `scripts/verify-hands.py` — comprobaciones deterministas del terreno
   (frescura del binario, `println!`/`eprintln!`, migraciones aplicadas,
   transacciones colgadas en PG, tests corridos con cifra, artefacto escrito).
   Filas VERIFIED / STALE / FALSE / UNVERIFIABLE, igual que `verify.py`: las
   FALSE no se reabren. Dos bugs reales salieron ejecutándolo, no leyéndolo.
2. Artefacto obligatorio por turno: `docs/auditorias/hands-<tema>-<fecha>.md`
   con hechos medidos, hallazgos de ejecución y pendientes. Un turno sin
   artefacto no existe.
3. El artefacto reusa el contrato único de hallazgo
   (`.opencode/goldfish/plantilla-hallazgo.md`): seis campos, mismos topes,
   hallazgo numerado como identificador estable para el Elefante.

Límites que siguen en pie, dichos de entrada: sin reintentos, sin UI de
supervisión. Cuando el uso mida sesiones de más de un día o fallos que exijan
reencaminamiento automático, la categoría runbook se rompe y Orchestrator.inc
compite (disparadores medibles en el informe de paridad).

## Límites del enjambre (2026-11-14)

El modo enjambre cubre **lotes paralelos con merge verificado**, no una flota:
- Sin reencaminamiento: si un lote falla, lo vuelve a lanzar un humano (o el
  operador por orden), no el sistema.
- Sin scheduler: los hermanos se lanzan a la vez y punto; no hay cola ni
  prioridades.
- Coste real medido: 15m43s de compilación aislada por worktree de código
  frente a 2m50s compartido. Los lotes de docs/scripts son ~0 y por eso son
  los que paralizar sin miramientos.
- Techo impuesto por el terreno: 3-4 lotes por enjambre. Más lotes que
  worktrees útiles son tokens y minutos quemados.

## Riesgos aceptados

- Sin aislamiento por worktree: las tareas corren en la rama del operador, en
  serie. Es el límite de la alternativa 3, no un descuido.
- Gates manuales: si el operador aprueba sin mirar, la puerta no existe. La
  frontera documento↔código se mantiene solo si el gate se honra.
- AO evoluciona por su cuenta: las citas de este documento son del análisis del
  2026-11-12 y envejecerán.
