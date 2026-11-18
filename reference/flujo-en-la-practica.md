# El flujo en la práctica — chuleta del operador

Los comandos del flujo parecen muchos porque cada uno cubre una situación. En la
práctica se usan **tres caminos**, y el operador escribe solo lo que está en
«vos escribís». Todo lo demás (banderas del runner, worktrees, gates) lo hace el
agente.

## Camino 1 — una feature nueva (el 90 % de los casos)

```text
vos:      /goldfish-draft <tema>
agente:   escribe docs/designs/<tema>.md con métrica de aceptación, pausando
          por sección para tu feedback
vos:      /goldfish docs/designs/<tema>.md
agente:   revisión Elefante/Pez (5 lentes + escéptico); te llega el informe
          consolidado con severidades
vos:      aprobás o rechazás cada hallazgo (contest/escalate/decline)
agente:   /goldfish-resolve aplica lo aprobado y re-verifica
vos:      /hands docs/designs/<tema>.md
agente:   ejecuta TDD por tarea, commitea por bloque, y cierra con la métrica
          medida contra el terreno real
vos:      aprobás el push (o no)
```

**Una bandera tuya en todo el camino: ninguna.** La métrica («X, medido con Y»)
la exige el runner al arrancar; si el diseño no la trae, el agente la negocia
con vos antes de empezar, no a mitad.

## Camino 2 — un hallazgo o bug concreto

```text
vos:      «el mostrador se cuelga al cobrar fiado sin red»
agente:   lo convierte en hallazgo (Efecto + Acción) y ejecuta /hands con
          puerta `hallazgo`; si toca algo que el diseño no cubre, vuelve a
          preguntar antes de parchear
```

## Camino 3 — emergencia (incidente, plazo de cliente)

```text
vos:      /hands --emergencia "cerrar el hueco de auth antes de las 8"
agente:   ejecuta con los gates de consenso en post-hoc; NUNCA apaga el gate
          determinista (compila, tests con cifra, migraciones) ni el push
```

## Herramientas sueltas (documentación, no código) — con casos reales

| Situación real de este repo | Comando | Qué salió |
|---|---|---|
| `AGENTS.md` mandaba verificar con `python3 .goldfish/verify.py` y **ese script no existía**; el README citaba 50/67 tests y los reales eran 112/52 | `/goldfish-verify AGENTS.md` | marcó STALE la línea de migraciones porque no decía cuáles estaban aplicadas; las cifras se midieron contra `seaql_migrations` y contra la suite. **Úsala antes de citar una cifra o mandar a alguien a un script** |
| Después de la auditoría móvil, `frontend/docs/` tenía 5 documentos obsoletos, 58 PNG de más y **un diseño huérfano** (`feature_offline.md`, sin commit y sin estar en el índice) | `/goldfish-bootstrap frontend/docs` | inventario con qué falta, qué miente y qué va al archivo; de ahí salió la reestructuración Diátaxis y el hallazgo del outbox duplicado |
| `docs/DESIGN.md §12` nombraba `StorePort`/`SessionPort` que no existen en el código (los reales son `api.ts`, `auth.ts`, `outbox.ts`), y §11 decía «7 estados y 8 transiciones» cuando el código no tenía máquina de estados | `/goldfish-drift docs/` | la lista de diferencias docs↔código con file:line, no un resumen: eso es lo que permitió encontrar que `feature_offline.md` reinventaba `OutboxRepository` |
| La idea «vender sin conexión» antes de escribir una línea: ¿qué pasa si la respuesta se pierde? ¿qué ve el cajero siguiente en la tablet compartida? | `/goldfish-brainstorm "vender sin conexión"` | las 7 lentes destaparon el riesgo de duplicado (brecha P0-2), la fuga de datos entre usuarios del mismo equipo y el borrador huérfano del cobro en dos pasos: los tres problemas que el diseño del outbox tuvo que resolver |
| Un documento ya escrito que se volvió fuente de verdad dudosa | `/goldfish <documento>` (revisión Elefante/Pez) | sobre `feature_offline.md`: 7 blockers, 9 majors — reinventaba puertos existentes, contradecía a DESIGN.md en logout y tenía 7 decisiones binarias sin resolver |

## Banderas que NUNCA tenés que escribir

Las de `scripts/hands-run.py` (`start --design --approved --tasks --por-run
--estimacion --skills …`): las escribe el agente como parte de la ejecución. Si
alguna vez te llega un runbook pidiéndotelas, el runbook se equivocó de público.

## La única regla que no se negocia

**Sin métrica escrita, el run no converge.** No es burocracia: es la diferencia
entre una ejecución autónoma y una que se cuelga pidiendo permiso o declara
victoria de oídas (lección 10 de `docs/lecciones-operativas.md`).