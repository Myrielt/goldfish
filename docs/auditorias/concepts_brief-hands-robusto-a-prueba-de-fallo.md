# Concepts Brief — Sistema robusto /hands a prueba de fallo

## Estado de los revisores
| Lente | completed | not run |
|---|---|---|
| goldfish-zoom-out | ✅ | |
| goldfish-inventive-catalyst | ✅ | |
| goldfish-comprehension | ✅ | |
| goldfish-design-critic | ✅ | |
| goldfish-structural | ✅ | |
| goldfish-implementation-readiness | ✅ | |
| goldfish-codebase-details | ✅ | |

## Riesgos por severidad

### 🔴 Blocker — Instalación no verificada (goldfish-codebase-details)
**Ámbito:** `scripts/hands-run.py`, `~/.config/opencode/scripts/hands-run.py`
**Discrepancia:** La instalación copia archivos pero NO valida que el resultado funcione (`hands-run.py --help` falla con NameError).
**Fundamento:** El script instalado tenía 8 funciones `def cmd_*` vs 14 requeridas por el wiring en `main()`. Faltaban: cmd_merge, cmd_dispatch, cmd_review, cmd_install, cmd_uninstall, cmd_observer, detectar_stack, generar_terreno_auto, generar_plan_por_defecto.
**Efecto:** Runner roto en producción; cualquier `start`/`merge`/`dispatch` falla antes de ejecutar lógica de negocio.
**Acción:** `cmd_install` debe ejecutar `python3 -m py_compile` + `hands-run.py --help` + verificar que todas las funciones wired en main() existen en el módulo.

### 🔴 Blocker — Worktree en repo equivocado (goldfish-codebase-details)
**Ámbito:** `cmd_start`, resolución de `raiz` del terreno
**Discrepancia:** `crud-panel-admin` usó `--terreno front-demo` (raiz=/ruta/al/proyecto/frontend) pero worktree se creó en `/ruta/al/proyecto/.goldfish/worktrees/` (ROOT repo).
**Fundamento:** En `cmd_start`, `raiz = Path(terreno["raiz"])` es correcto, pero `worktree = worktree_dir(tema)` usa `WORKTREES = PROYECTO / ".goldfish" / "worktrees"` donde `PROYECTO` se resuelve por git toplevel (ROOT repo), no por `raiz` del terreno.
**Efecto:** Worktree aislado del código que debe modificar; `verify`/`merge` operan en directorio vacío.
**Acción:** `worktree_dir` debe usar `raiz` del terreno, no `PROYECTO`. O `WORKTREES` debe resolverse por terreno.

### 🔴 Blocker — Auto-plan genera basura (goldfish-design-critic)
**Ámbito:** `generar_plan_por_defecto`, `cmd_start`
**Discrepancia:** Plan se genera desde `git diff HEAD~5 --name-only` SIN filtrar por `terreno["fuentes"]["glob"]`. En crud-panel-admin capturó: playwright.config.ts, vite.config.ts, e2e/, tmp/node_modules/.
**Fundamento:** El diff incluye archivos de configuración y node_modules temporales. No hay filtrado por relevancia del terreno.
**Efecto:** 5 tareas `modulo-*` irrelevantes; las 9 Tandas del diseño no se ejecutan.
**Acción:** Auto-plan DEBE filtrar `archivos` por `terreno["fuentes"]["glob"]` (usar `path.match(glob)`). Si resultado vacío → fallar exigiendo `--plan` explícito.

### 🟡 Major — `--plan` opcional permite runs inválidos (goldfish-design-critic)
**Ámbito:** `cmd_start` signature
**Discrepancia:** `--plan` es opcional; auto-plan es fallback silencioso.
**Fundamento:** Runs de producción DEBEN tener plan aprobado. El fallback oculta que no hay diseño.
**Efecto:** Runs sin plan válido entran en ejecución.
**Acción:** `--plan` obligatorio para `puerta=diseno`. Auto-plan solo para `puerta=emergencia` o `puerta=hallazgo` con flag explícito `--auto-plan`.

### 🟡 Major — Estado inconsistente: tareas_total=0, integracion perdido (goldfish-structural)
**Ámbito:** `cmd_start` (tareas_total), `cmd_task` (integracion)
**Discrepancia:** `tareas_total = a.tasks or 0` ignora auto-plan; `cmd_task` sobrescribe tarea completa perdiendo `plan` e `integracion`.
**Fundamento:** Código escrito asumiendo `--tasks` numérico, no plan con tareas.
**Efecto:** Progreso no medible (0/0); `merge` falla porque `integracion` = pendiente.
**Acción:** `tareas_total = len(plan_tareas)` SIEMPRE. `cmd_task` hace merge profundo preservando `plan`, `integracion`, `ejecucion`, `conformidad`, `validacion`.

### 🟡 Major — Falta gate de integridad en start (goldfish-implementation-readiness)
**Ámbito:** `cmd_start`
**Discrepancia:** No valida que worktree se pueda crear en `raiz` del terreno; no limpia runs huérfanos previos.
**Fundamento:** `WORKTREES` resuelto global, no por terreno; `esta_colgado` solo se chequea en otros comandos.
**Efecto:** Runs colgados creados silenciosamente; detectados tarde en `verify`/`merge`.
**Acción:** En `start`: (1) validar `raiz` existe y es git repo; (2) limpiar worktree/runs huérfanos del mismo tema; (3) verificar que `git worktree add` funcionará ANTES de crear estado.

### 🟢 Nit — Observabilidad no obligatoria (goldfish-zoom-out)
**Ámbito:** `cmd_merge`, `cmd_report`
**Discrepancia:** `observer` no se ejecuta automáticamente al cierre.
**Fundamento:** Métricas de salud (coste/cambio, aceptación inicial, regresión, retrabajo, coordinación, intervención, lead time) son el feedback loop del sistema.
**Efecto:** Sin datos, no hay automejora medible.
**Acción:** `merge` ejecuta `observer --write` implícito; `report` incluye resumen de métricas.

## Tensiones no resueltas

| Tensión | Lentes en conflicto | Decisión pendiente |
|---|---|---|
| Auto-plan: eliminar vs. hacer inteligente | design-critic (eliminar) vs. implementation-readiness (inteligente para emergencias) | ¿Mantener auto-plan solo para emergencias con flag explícito? |
| Worktree isolation: por terreno vs. global | structural (por terreno) vs. codebase-details (global PROYECTO actual) | ¿Un `.goldfish/worktrees` por terreno (en raiz del terreno)? |
| Runs multi-terreno | zoom-out (simplificar) vs. structural (soportar nativamente) | ¿Un run por terreno, coordinados por enjambre? |

## Oportunidades de reutilización (file:line)

| Qué existe | Dónde | Reutilizable para |
|---|---|---|
| `cargar_terreno` con auto-detección | `hands-run.py:103` | Resolver terreno + raiz consistente |
| `generar_terreno_auto` | `hands-run.py:649` | Terreno versionado en `.goldfish/terreno.json` |
| `generar_plan_por_defecto` | `hands-run.py:659` | Base para auto-plan inteligente (filtrar por glob) |
| `esta_colgado` | `hands-run.py:192` | Limpieza proactiva en start |
| `verify-hands.py --terreno` | `verify-hands.py` | Gate determinista reutilizable |
| `hands-observer.py` | `hands-observer.py` | Métricas 7 + baseline v2 |

## Decisión del operador

- [ ] 0: Quedarnos con la idea y refinarla (qué cambiaría)
- [ ] 1: Escribir ya la especificación → `/goldfish-draft docs/designs/2026-11-19-hands-robusto.md`