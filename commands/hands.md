---
description: Las manos del flujo. Ejecuta un diseño YA APROBADO (/goldfish-draft + /goldfish-loop) sobre el terreno declarado (agnóstico de stack: Rust, Bun/TS, Python…) — TDD por tarea, verificación del terreno, gates de revisión y de commit. El cerebro diseña (/goldfish-*); esto solo construye. Si el plan es ambiguo, devuelve el hallazgo al Elefante, no lo parches.
argument-hint: <ruta-del-diseño> [--dry-run]
agent: build
---

# /hands — ejecución de un diseño aprobado

Comando de ejecución. Su contrato con el cerebro es simple: **las manos nunca
rediseñan**. Si durante la ejecución el diseño se contradice con la realidad, se
para y se escala al Elefante con un hallazgo (Efecto + Acción), no se parchea en
silencio. Si el plan no se puede construir sin preguntar, la puerta de entrada
debe haberlo detectado (`goldfish-implementation-readiness` ya existe para eso).

## Voz al operador

Todo mensaje al operador —gates de revisión y commit, escalados, cierres—
cumple `~/.config/opencode/goldfish/voz-operador.md`: qué se hizo, qué se pide y qué
pasa tras la respuesta. Los rechazos siguen, además, la regla de abajo.

## Rutas — el flujo no vive en el proyecto (medido el 2026-11-18)

Dos raíces distintas, y confundirlas fue el defecto de origen:

- **Flujo (`~/.config/opencode`)**: comandos, agentes, motor (`scripts/`),
  contratos (`goldfish/`) y catálogo de terrenos (`reference/terrenos/`). Es la
  instalación global; el comando funciona desde cualquier directorio.
- **Proyecto (el cwd, o la raíz git que lo contiene)**: diseño, código, worktrees
  y estado en `.goldfish/`. El motor lo detecta solo; se puede forzar con
  `GOLDFISH_PROYECTO`.

El proyecto **no contiene copias** del motor ni de los agentes: si aparecen, son
deriva y se borran. La fuente versionada del kit es `~/goldfish`; instalar es
`~/goldfish/install.sh`.

## Regla de rechazo corto (medido el 2026-11-13)

Un rechazo se emite en **una línea**: qué falta y la alternativa concreta, y se
termina el turno. Prohibido ensayar sobre contratos, formatos o filosofía: si
el operador empujó hasta aquí, la discusión ya pasó. Si la urgencia es real,
existe el Modo emergencia de abajo; si el rechazo se repite, es defecto del
runbook y va al observador como hallazgo, no al operador como excusa.

## Modo emergencia (`--emergencia "<orden>"`)

Para incidentes y auditorías extraordinarias donde el coste de preguntar supera
al coste de equivocarse. **Se apaga:** las compuertas de consenso (gates de
revisión y commit pasan a *post-hoc*: se reportan al cierre, no antes) y la
puerta de diseño formal (la orden verbal del operador queda registrada con
fecha como puerta `orden-verbal`). **Nunca se apaga:** el gate determinista del
terreno (`verify-hands.py`: compila, tests con cifra, convención de logging,
migraciones), el artefacto de ejecución, la frontera de terreno del flujo vs
producto, y el push. La razón es medible: un error que compilar habría cogido
cuesta más que la media hora que la prisa ahorró. El Elefante sigue siendo el
dueño del Norte: en emergencia, la deriva se declara al cierre con su peso.

## Protocolo de bloqueo autónomo (medido el 2026-11-19)

Un bloqueo técnico (runner roto, migración que falla, test flaky, worktree
perdido) **no termina el turno ni espera al operador**. El circuito es:

| Paso | Qué hace |
|---|---|
| 1 · Capturar | Contexto completo: run, tarea, terreno, comando, salida y código de salida (`hands-run.py status <tema>`). |
| 2 · Diagnosticar | Invoca la lente Goldfish que corresponde con esa evidencia: `goldfish-codebase-details` si el fallo es doc↔código, `goldfish-implementation-readiness` si es ambiguo, `/goldfish-diagnose` si existe. |
| 3 · Reparar | Aplica el fix más pequeño que elimina la causa, en el worktree del run. |
| 4 · Reintentar | Repite el comando **una** vez. |
| 5 · Continuar | Si pasa, el bucle sigue y el incidente solo se anota al cierre. |
| 6 · Escalar | Si vuelve a fallar, escribe el hallazgo y continúa con la tarea siguiente; no bloquea el run entero. |

Reglas duras:

- El turno no se cierra con un bloqueo sin nombre. Silencio = defecto del flujo.
- No se pide permiso para lo que la puerta de entrada ya aprobó.
- **Nunca** se borra ni reescribe una rama, un worktree o un fichero del
  operador. Rama ocupada → sufijo único con hora. Worktree existente → se
  reutiliza solo si está limpio; si no, se aborta nombrando el path.
- Un bloqueo que se repite dos veces es defecto del runbook: va al observador.
- Si el bloqueo es de **diseño** (el plan no se puede construir sin decidir algo),
  eso no es técnico: se escala al Elefante con un hallazgo.

## Paso 0 — Observar antes de operar (lazo de auto-mejora)

```bash
python3 ~/.config/opencode/scripts/hands-observer.py [--write]
```

Antes de abrir un run, mira la salud del flujo: runs colgados, gates que yerraron,
anti-patrones acumulados. Si el observador emite un hallazgo **Block🔴** del
propio flujo (gate que no bloquea, memoria perdida), atiéndelo o decláralo
antes de empezar: operar sobre un flujo roto multiplica el roto. Los hallazgos
de auto-mejora usan el mismo contrato único de hallazgo — son trabajo, no decoración.

## Entradas

- **`TargetDesign`**: ruta del diseño en `docs/designs/` (relativa a la raíz del
  terreno; el proyecto es el respaldo). Si falta, pídela y termina el turno.
- **`--terreno`** (recomendado): descriptor del repo destino
  (`~/.config/opencode/reference/terrenos/README.md`). Sin él se auto-detecta el proyecto.
- **`--dry-run`** (opcional): solo prepara — rama, tareas y estimación — y no
  escribe código.
- **`Tasks`** (opcional): subconjunto de tareas del plan a ejecutar. Si se
  omite, todas.

## Paso 1 — Puerta de entrada (cuatro puertas tipadas; rechazo en una línea)

El runbook acepta **cuatro** tipos de puerta, registrados en el estado del run
con su tipo —ninguno es "mejor": son situaciones distintas:

| Puerta | Qué la justifica | Requisito |
|---|---|---|
| `diseño` | feature planificada | `docs/designs/<tema>.md` con `## Norte` (o `## Problema y objetivo`, alias del redactor) + `## Detailed Implementation Plan` |
| `hallazgo` | corrección que nace de un hallazgo | artefacto con Efecto + Acción (contrato único) |
| `auditoria` | informe con hallazgos priorizados (capturas, POS/NAV/TAB…)** | informe en `docs/` + orden del operador |
| `orden-verbal` | emergencia: vida o muerte, plazo de cliente | la orden del operador, registrada con fecha |

**Una auditoría con hallazgos priorizados es especificación suficiente para
actuar** (medido el 2026-11-13: exigirle Norte+Plan a un informe de 28
capturas costó media hora de rechazo). Lo que NO es puerta: un fichero que no
existe, ni unos hallazgos sin Efecto ni Acción —esos se rechazan en **una
línea** con la alternativa concreta ("convierto estos hallazgos en tareas y
ejecuto" o "falta X: --puerta auditoria con tu orden").

**Evidencia de aprobación**: `hands-run.py start` exige `--approved "<evidencia>"`
sin excepción. Para la puerta `diseño`, la evidencia canónica es el informe del
ciclo que aprobó el documento: `docs/auditorias/goldfish-loop-<tema>-<fecha>.md`
(lo escribe `/goldfish-loop`, ver su Paso 7). Un "lo di por cerrado" en el chat
no es evidencia registrada.

Workspace sucio: en modo normal se pregunta antes de crear rama; en emergencia
se acepta con aviso (preservar trabajo ajeno sigue siendo regla: la rama nace
de `main`, nunca pisa el árbol del operador).

## Paso 2 — Preparación

1. Rama `feat/<tema>` desde `main` (o `fix/`, `chore/` según el tipo dominante
   del plan). Si el nombre está ocupado, se usa `feat/<tema>-<fecha>-<hora>`:
   **la rama existente no se toca**. Hands crea ramas y worktrees; nunca los
   borra ni los reutiliza sucios.
2. Copia las **invariantes del Norte** al runbook del turno. Si la ejecución
   rompe una, no se negocia en silencio: se para, se nombra la invariante y se
   escala al operador.
3. Parte el `DetailedRange` en tareas numeradas con `todowrite`. Cada tarea:
   ficheros a tocar, test que la verifica, y si toca SQL/migración.
4. **Estimación por tarea** (regla de costo de AGENTS.md): clasifica cada
   tarea —lectura/construcción = `bajo`; migración o integración PG = `alto`—
   y declara su **skill candidata** del inventario
   (`~/.config/opencode/reference/skills-flujo.md`; `ninguna` es un valor válido explícito).
5. Al cerrar cada tarea, la declaración viaja con el cierre — el observador
   contrasta estimación vs duración real y audita la cobertura de skills:

   ```bash
   python3 ~/.config/opencode/scripts/hands-run.py task <tema> <id> --estado done --nota "…" \
     --estimacion bajo --skills tdd-workflow,rust-patterns
   ```

6. `--dry-run` termina aquí: rama, tareas y estimación al chat.

## Puerta de métrica y memoria del run (medido el 2026-11-14, lecciones 10-13)

Dos condiciones de entrada que la sesión del outbox v2 midió como decisivas —la
que ejecutó 24 tareas sin preguntar y cerró con la métrica verificada— y que no
son suerte del modelo:

1. **Métrica de aceptación escrita, con comando.** El run no arranca sin una
   frase del tipo «la métrica es X, medida con Y» copiada al principio del plan.
   Sin ella, «terminado» no es falsable y la ejecución se cuelga pidiendo permiso
   o declara victoria de oídas. Si la feature toca contrato o red, Y incluye
   **servidor real + build de producción**: los dobles verifican la lógica, el
   servidor real verifica la verdad (lección 13: la suite entera estaba verde
   mientras todo cobro online rebotaba).
2. **La memoria del run vive en un fichero**, no en el contexto:
   `docs/plans/loop-<tema>.md` en el repo tocado, con casillas por tarea, gates,
   condición de parada explícita y regla de recuperación. Se actualiza al cerrar
   cada tarea. Esa sesión perdió el contexto dos veces y el fichero la salvó dos
   (lección 11).
3. **Comandos que callan mienten** (lección 12): una búsqueda con cero
   resultados se valida con un control positivo antes de concluir; después de
   lanzar background, `pgrep` confirma el proceso; antes de concluir de la app
   construida, comparar tiempos de `dist/` contra `src/`.
4. **La prueba falla por la razón correcta**: antes de implementar, correr la
   prueba nueva y comprobar que falla por lo que debe (módulo ausente, aserción
   roja), no por un error de sintaxis o de tipos. Una prueba que falla "por
   cualquier cosa" no verifica nada.

## Terreno declarado (agnóstico de stack, medido el 2026-11-14)

Las manos ejecutan **ideas**, y las ideas no están casadas con ningún lenguaje
ni suite. Todo lo que el runner y el gate necesitan del repo destino se declara
en un descriptor JSON — contrato completo en `~/.config/opencode/reference/terrenos/README.md`—:

- `raiz` — el repo destino. El worktree nace allí; el estado del run
  (`.goldfish/runs/`) y los artefactos (`docs/auditorias/`) siguen en el repo
  del flujo.
- `fuentes`, `runtime`, `suite`, `migraciones`, `db`, `impresion_prohibida` —
  las sondas de cada comprobación determinista. Lo que el terreno no declara
  sale `N/A`: ni FALSE por no saber, ni comprobación inventada.

Uso: `hands-run.py start <tema> --design <ruta> --approved <evidencia>
--terreno rust-demo|bun-opencode|/ruta/al/terreno.json`. Sin `--terreno`
se auto-detecta el proyecto (detectar adivina,
declarar es contrato). Catálogo vivo en `~/.config/opencode/reference/terrenos/`.

## Paso 3 — Ejecución por tarea (bucle)

Para cada tarea, en este orden, con **los comandos que declara el terreno**
(sección «Terreno declarado»): las manos ejecutan ideas, y las ideas no están
casadas con ningún stack.

1. **Test primero** (`tdd-workflow`): escribe el test que falla por la razón
   correcta, con la suite del terreno (`suite.comando`).
2. **Implementación mínima**: las skills del terreno (en el de Rust:
   `rust-patterns`, `hexagonal-architecture` si toca un límite de crate). Sin
   refactors oportunistas: lo que no pide el plan, no se toca.
3. **Si el terreno declara migraciones** y la tarea las toca
   (`database-migrations`): aplícalas con el comando del terreno (con `nohup`,
   ver Paso 4) y pasa `db-auditor` **antes** de darla por buena: orden, CHECK,
   idempotencia, triggers vs código.
4. **Logging**: la impresión prohibida que declara el terreno
   (`impresion_prohibida`). En Rust: `tracing::`, cero `println!`/`eprintln!`
   en biblioteca (lección medida, dos colaron). En TS: `console.log` reservado
   a la CLI y los tests, nunca en biblioteca.

## Paso 4 — Verificación de la tarea (reglas del terreno, no opcionales)

- Todo lo que tarde más de ~90 s va con `nohup … &` y se lee el log después.
  La shell corta a 900 s y mata el proceso: una compilación perdida son 15-25
  minutos.
- Los comandos de verificación del terreno (`suite.comando`, y su variante de
  integración si la declara) por cada bloque de tareas.
- **Antes de concluir nada de comportamiento en runtime**: si el terreno
  declara un artefacto de runtime, comparar su mtime con el fichero tocado
  (la fila `runtime_freshness` de `verify-hands.py` lo hace). Artefacto más
  viejo que la fuente = no hay conclusión posible (lección medida).
- Si el terreno declara base transaccional: los backends `idle in transaction`
  se matan con el `pg_terminate_backend` de costumbre.

### 4.1 Comprobaciones deterministas (obligatorias al cierre del bloque)

```bash
python3 ~/.config/opencode/scripts/verify-hands.py --terreno <nombre-del-catálogo|ruta-al-json|auto> \
    --touched <ficheros del bloque> \
    --test-log <log de nohup de la suite del terreno> \
    --migrations-applied <N declarado por el comando de migraciones, si aplica> \
    --artifact docs/auditorias/hands-<tema>-<fecha>.md
```

Exit 1 si hay alguna fila FALSE. Las filas **FALSE y STALE son hechos medidos**:
se pegan tal cual en el artefacto y no se reabren ni se discuten. UNVERIFIABLE
no es un pase: es trabajo por declarar. **N/A** tampoco lo es: significa que el
terreno no declara esa sonda, y la comprobación no se inventa.

Exit 1 si hay alguna fila FALSE. Las filas **FALSE y STALE son hechos medidos**:
se pegan tal cual en el artefacto y no se reabren ni se discuten. UNVERIFIABLE
no es un pase: es trabajo por declarar (log de tests, migraciones, PG). Lo que
este script no mide —si el código es correcto— lo juzgan las lentes del Paso 6.
Si una fila FALSE es un falso positivo **del script**, corrígelo en
`~/.config/opencode/scripts/verify-hands.py` con prueba de la corrección; degradar o ignorar una
comprobación para aprobar el turno es gate-hacking (lección 8).

## Paso 5 — Artefacto de ejecución (sin esto, el turno no existe)

Escribe `docs/auditorias/hands-<tema>-<fecha>.md` con esta plantilla mínima. Si
el run declaró métrica de aceptación (Paso 2), el artefacto la incluye **con su
resultado medido**: sin esa fila, el run no está cerrado aunque todo compile.

```markdown
# Ejecución de `docs/designs/<tema>.md`

**Rama:** <rama> · **Fecha:** <UTC> · **Tareas:** N hechas / M totales

## Hechos medidos

## Hallazgos de ejecución

| # | Severidad | Ámbito | Discrepancia | Fundamento | Efecto | Acción |
| --- | --- | --- | --- | --- | --- | --- |

## Pendientes
```

- «Hechos medidos» recibe **la tabla de `verify-hands.py` tal cual**, veredictos
  incluidos.
- «Hallazgos de ejecución» usa el contrato único
  `~/.config/opencode/goldfish/plantilla-hallazgo.md`: los mismos seis campos y topes.
  Cada uno numerado: ese número es su identificador estable.
- Un hallazgo bloqueante se escala al Elefante vía `/goldfish-loop` sobre el
  diseño que lo originó, con su número. Los no bloqueantes quedan listados para
  el operador. Nada se parchea en silencio (regla de frontera).

## Paso 6 — Gate de revisión (al cierre del bloque, una pregunta)

Despacha en paralelo: `lint` (warnings, clippy), `tester` (suite afectada) y
`security-auditor` **solo si** el bloque toca authN/authZ, secretos o permisos.
Un revisor fallido = `not run`, nunca "revisó y no encontró nada".

- Sin bloqueantes → sigue al Paso 7.
- Con bloqueantes → **no se parchean aquí**. Se convierten en hallazgo con
  Efecto + Acción (contrato `~/.config/opencode/goldfish/plantilla-hallazgo.md`) y van
  al Elefante vía `/goldfish-loop` sobre el diseño. Las manos construyen lo
  aprobado; no renegocian el qué.

## Paso 7 — Gate de commit (explícito, nunca silencioso)

1. `conventional-commit-review` redacta el mensaje (tipo, scope, texto).
2. `git-helper` commitea. Commits por tarea o por bloque coherente; si el
   cableado compartido (`main.rs`, `state.rs`, `mod.rs`) lo rompe, se documenta
   el commit más gordo en vez de prometer granularidad falsa (lección medida).
3. **Push solo con aprobación explícita del operador**, en esta sesión.

La pregunta del gate (revisión y commit) se redacta en la voz al operador:
qué se construyó, qué se pide aprobar y qué pasa después.

## Paso 8 — Cierre

- Completa el artefacto del Paso 5 con la tabla final de `verify-hands.py` y
  los pendientes reales.
- Si el diseño lo pide, actualiza los documentos que nombra (`AGENTS.md`,
  `docs/ESTADO.md`) — el plan manda, no el impulso.
- Resume en la voz al operador: qué se construyó y qué significa (2-3 líneas),
  tareas completadas, tests corridos (con cifra real, no la de AGENTS.md),
  pendientes, y cualquier hallazgo escalado al cerebro.
- Un resumen sin cifras medidas es decorativo: corre los tests, no cites los de
  la memoria del proyecto.

## Enjambre de runs (paralelismo medido, no decorativo)

Un run = un worktree = una cadena. Cuando el plan parte en **tareas
independientes**, se pueden correr en paralelo como runs hermanos:

- **Regla dura de independencia**: dos lotes van en paralelo solo si no
  comparten fichero ni salida. Worktrees aislados + fichero compartido =
  conflicto seguro: esa pareja va en serie.
- **Coste declarado** (medido el 2026-11-13): la verificación del terreno en
  worktree aislado tardó 15m43s frente a 2m50s compartido. Mitigación: un
  directorio de compilación común que el toolchain serialice por lock (en Rust,
  `CARGO_TARGET_DIR`; no corrompe). Lotes que solo tocan
  docs/scripts tienen coste ~0: el paralelismo ahí es libre.
- **Comandos**:

```bash
python3 ~/.config/opencode/scripts/hands-run.py enjambre <tema> --tasks t1,t2,t3 --por-run 1 \
    --design <ruta> --approved "evidencia"
python3 ~/.config/opencode/scripts/hands-run.py merge-check <tema-a> --touched <ficheros del lote>
```

- **Merge gate (patrón bors-ng)**: se mergea solo lo verificado. Un FALSE **del
  lote** bloquea; un FALSE **del terreno** (ámbito ajeno, p. ej. el `eprintln!`
  del producto) se declara como deuda y no fleta al lote —pero sigue abierto
  para el operador. Sin `--touched`, todo FALSE bloquea.
- Un lote bloqueado no retiene a los demás: se reporta y se escala.

## Despacho en abanico (subagentes)

Las fases que reparten trabajo entre subagentes (revisión del Paso 6,
investigación, mapeo) despachan en abanico con cinco reglas, medibles:

1. **Prompts disjuntos**: qué buscas, qué NO, y el formato de retorno. Dos
   prompts que se solapan devuelven el mismo hallazgo dos veces y pagan doble.
2. **Tope de pasos por agente**, ya fijado en `~/.config/opencode/agents/<nombre>.md`
   (lint 25, tester 30, security 35…): el que despacha no lo sube.
3. **Retorno en formato contrato**: hallazgos con Efecto + Acción, o tabla
   con file:line. Nunca prosa suelta: el contrato es lo que permite consolidar.
4. **Máximo 3-4 agentes por abanico**: más agentes que prompts distintos son
   tokens quemados.
5. **Revisor sin informe = `not run`**, nunca «revisó y no encontró nada»: un
   informe vacío es ausencia de revisión.

## Cierre — estado del flujo

Antes de dar el turno por terminado, corre el vigilante determinista:

```bash
git status --short          # working tree del proyecto
git log --oneline @{u}..    # commits locales sin push
~/goldfish/install.sh doctor  # instalado en ~/.config/opencode == fuente del kit
```

Mide tres planos: trabajo del ciclo sin versionar, commits locales sin push, y
deriva entre el kit (`~/goldfish`) y lo instalado en `~/.config/opencode`. Lo que
encuentre, resuélvelo en el turno: **comitea lo del ciclo** —la aprobación es
genérica y quedó registrada el 2026-11-13, cuando el operador pidió que el cierre
fuera automático porque "el único con contexto eres tú"— y **reinstala** con
`~/goldfish/install.sh` si el doctor marca deriva. El **push nunca es
automático**: el vigilante lo reporta y espera tu visto bueno.

Un ciclo que cierra con el vigilante en rojo deja la próxima sesión
descubriendo el estado a mano, que es exactamente lo que este script evita.

## Prohibiciones

- Rediseñar, cambiar el Norte, o "adaptar" el plan en silencio.
- Comandos largos en foreground. `eprintln!` en código con `tracing`.
- Push sin el visto bueno del operador. Commits sin `conventional-commit-review`.
- Presentar un revisor fallido como revisión sin hallazgos.
- Cerrar un turno de ejecución sin su artefacto en `docs/auditorias/hands-*`.
- **Auto-mejora ≠ invadir el producto**: el ciclo se mejora a sí mismo solo en su
  propio terreno (`.opencode/`, `scripts/`, `docs/` del flujo). Un cambio en
  `crates/`, `migrations/` o `frontend/` se propone como hallazgo con Efecto y
  Acción y espera diseño aprobado por el operador. Medido el 2026-11-13: usar
  el producto como conejillo de indias del runner costó un revert (`d4e5aad`).
- Vocabulario interno sin traducir o estado del arnés en mensajes al operador:
  esa voz la fija `~/.config/opencode/goldfish/voz-operador.md`.
