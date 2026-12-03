# Briefing para un agente nuevo — Goldfish/EGM y el caso "BD global"

**Fecha del briefing:** 2026-12-03. **Repo:** `/ruta/al/goldfish` (git). **Estado:** 36/36 tests en verde (`python3 test_verify.py`, 54,8 s).
**Cómo usar este documento:** eres un agente que va a analizar el caso "¿BD global para Goldfish?". Este brief te da el contexto mínimo completo. No sustituye a las fuentes: cuando cites algo, verifica el `file:line` en el repo.

---

## 1. Qué es Goldfish (y qué es EGM)

**EGM = Elephant-Goldfish Model** (upstream `google/elephant-goldfish-model`, Apache-2.0). Goldfish es un port fiel del protocolo, con dos extensiones propias marcadas como `[+]`:

- **Elefante:** escribe la especificación/decisión con contexto completo. Es el que "sabe".
- **Goldfish (pez):** revisores de contexto fresco que no recuerdan la conversación; atacan el documento desde su lente. No confirman: buscan lo que falta.
- **Sintetizador:** consolida los hallazgos de las lentes en un informe con severidad.

**Extensiones de este port (`commands/goldfish.md:10-17`):**
- **Fase 0 — verificación determinista `[+]`:** lo comprobable lo mide `verify.py`, no se opina. Sus filas `FALSE` son hechos.
- **Fase 10 — contrainterrogatorio `[+]`:** un `goldfish-skeptic` recibe solo los hallazgos consolidados y debe refutarlos. Los que sobreviven son los que importan. EGM no tiene esta pasada.

**Las lentes** (`agents/goldfish-*.md`): `zoom-out` (simplicidad, YAGNI, reutilización), `comprehension` (parafraseo obligatorio), `design-critic` (problema/alternativas/riesgos), `structural` (formato/jerarquía), `implementation-readiness` (Regla de Decisión Cero: ¿se puede construir sin preguntar?), `codebase-details` (deriva doc↔código con `file:line`), `inventive-catalyst` (qué no ve el autor), `style` (prosa llana), `anticorrupcion` (¿se movió de su intención?), `skeptic`, `elephant`, `synthesizer`.

**Comandos del ciclo:** `/goldfish` (pasada en 5 fases), `/goldfish-loop` (itera hasta convergencia con estado en fichero), `/goldfish-resolve` (aplica hallazgos aprobados), `/goldfish-brainstorm` (explora antes de escribir), `/goldfish-draft` (produce spec), `/goldfish-verify` (determinista), `/goldfish-drift` (deriva doc↔código), `/goldfish-bootstrap` (audita árbol documental), `/hands` (orquestación de runs con worktrees).

**Estándares que obligan** (`standards/`): `feature-spec.md` (problema raíz, ≥3 alternativas, criterios verificables, riesgos y límites), `zoom-out.md` (YAGNI, reutilizar antes de construir), `implementation-readiness.md` (cero decisiones abiertas), `heilmeier.md`, `re-implementation.md`.

**Vocabulario:** *hallazgo* (finding de una lente), *settled* (hallazgo decidido que no se reabre), *churn* (hallazgo nuevo en el ámbito de un fix), *terreno* (descriptor versionado de un repo: fuentes, suite, type-check, impresión prohibida), *FALSE/STALE/VERIFIED/UNVERIFIABLE* (veredictos deterministas de `verify-hands.py`), *Paquete A* (deuda de aprendizaje del ADR-agnostico-global), *Elefante/Pez* (el patrón).

---

## 2. Cómo se guarda el estado HOY (la arquitectura que el caso cuestiona)

No hay base de datos. Todo es fichero, con escrituras atómicas donde importa:

| Estado | Fichero | Quién escribe | Evidencia |
|---|---|---|---|
| Run reanudable (tareas, fases, gates) | `.goldfish/runs/<tema>.json` | `hands-run.py` | `hands-run.py:139`, `:226-268` |
| Memoria del ciclo de revisión | `.goldfish/loop_state.json` (uno por repo) | el modelo, siguiendo `commands/goldfish-loop.md` | `commands/goldfish-loop.md:33-44` |
| Diario de hallazgos | `.goldfish/journal.jsonl` (append, una línea JSON) | `/goldfish-resolve` | `verify.py:676`, `commands/goldfish-resolve.md:152` |
| Destilado del diario | `.goldfish/learned.json` (`asentados`/`promocionables`/`ruidosos`) | `verify.py` | `verify.py:683-739` |
| Checks deterministas | `--json` con filas y veredictos | `verify-hands.py` | `verify-hands.py:264-387`, `:625-628` |
| Terrenos/contratos versionados | `reference/terrenos/*.json` (`version`) | humano/kit | `verify-hands.py:196-217`; `hands-run.py:415-416` |
| Aislamiento de ejecución | git worktrees por run/subagente | `hands-run.py` | `hands-run.py:976-1033` |
| Estado global por repo (propuesto) | `~/.config/opencode/goldfish/state/<clave>/` | — | `docs/ADR-agnostico-global.md:60-67`; **Fase 1 no implementada** |

**Premisa corregida:** ningún ADR declara "stateless". `ADR/001-baseline-first.md` es baseline-first; la arquitectura la fijan `ADR/002`, `ADR/003`, `docs/ADR-agnostico-global.md` y la ausencia total de código de BD (solo stdlib + PyYAML). El estado real de este repo vive en `.goldfish/`, no en `~/.config/...`.

**Medido hoy:** 682 líneas de estado visible, 3 fuentes, 66 ms por consulta; ~100k eventos = 1,23 s / 11,4 MB; 4 eventos de journal, 1 repo, 1 operador, 6 runs, 1 máquina, 0 concurrencia; 10 rutas de escritura de código + 2 del modelo, todas a fichero; sin hooks de git/CI/watcher del kit (solo `.git/hooks/*.sample`).

---

## 3. El caso que vas a analizar

El operador propuso una **base de datos global** para el estado de Goldfish. En el debate añadió cinco justificaciones:

1. **Auditoría/organización difusa:** el saber está disperso; quiere una consulta única "¿qué sabemos de X?".
2. **Unir ideas:** consolidar hallazgos/ideas de runs y agentes paralelos sin trabajo manual.
3. **Absorber más y más alcance:** que el sistema crezca sin rehacer.
4. **Paralelizar sin pisarse:** que las tareas paralelas no se entorpezcan, bloqueen ni retrocedan entre sí.
5. **Triggers de activación automática:** mejor seguimiento incluso con modelos deficientes.

## 4. Qué se concluyó (y por qué)

**Veredicto: no a la BD global; mantener ficheros.** Se evaluó con 7 lentes + análisis arquitectónico + medición. Resumen por argumento:

| Argumento | Veredicto | Evidencia |
|---|---|---|
| Consulta única | El dolor no está medido a esa escala y el destilado ya existe | `learned.json` (`verify.py:683-739`), `hallazgos_settled` (`goldfish-loop.md:39-44`), `verify-hands.py --json` (`:625-628`); 682 líneas / 66 ms |
| Unir ideas | Hipotético con parte real: falta CLI de unión e identidad canónica. Unir `learned.json` directo duplica contadores; hay que unir journals y recalcular | `verify.py:705` (clave por texto libre); `hands-run.py:660-692` (`merge-check` no fusiona) |
| Absorber alcance | Hipotético/YAGNI; volumen cubierto a ~100k eventos; tipos nuevos exigen migración con o sin BD | medición Parte C; `version` de terreno ni se valida (`verify-hands.py:204-211`) |
| Paralelizar | **Real en el estado, no en el código**: 4 defectos concretos (abajo). `dispatch`/`review` aún son seriales (`hands-run.py:1031-1033`, `:1108`) | Parte C |
| Triggers | Objetivo correcto, mecanismo no: contiene el control determinista, no la activación. ADR-003 documenta un incidente de autonomía; `goldfish-loop.md:147-151` prohíbe auto-continuar | Parte D |

**Defectos de estado encontrados (reales, arreglables sin BD):**

| # | Defecto | Dónde | Severidad | Fix |
|---|---|---|---|---|
| D1 | Lost updates: `task` lee-muta-guarda sin lock; dos tareas concurrentes, una se pierde | `hands-run.py:458-489` | Media | `flock` por run |
| D2 | Carrera + escritura no atómica del meta del enjambre; un run verificado desaparece de `mergeables` | `hands-run.py:684-690` (y `:654`) | Media | `flock` + tmp→replace |
| D3 | `loop_state` único por repo; dos loops sobre targets distintos se pisan y reabren settled | `commands/goldfish-loop.md:33-44` | Alta si se paraleliza; baja hoy | Estado por target |
| D4 | `learned.json` escrito en sitio; kill -9 deja JSON parcial | `verify.py:733-738` | Baja-media | tmp→replace |

**Plan P1 propuesto (~1,5-2 días):** writer atómico reutilizable; `flock` por run + tests de concurrencia con subprocesos; `write_learned` atómico; `loop_state` por target + 4 referencias; CLI `journals-union.py` (concatena, deduplica eventos exactos, ordena, recalcula `learned`).

**Bloqueado:** hash de identidad canónica del hallazgo — `hash(lente, ámbito normalizado, afirmación canónica)` — decidido pero no implementado en el **Paquete A** (`docs/ADR-agnostico-global.md:203-208`). Requiere 4 decisiones del operador: ámbito del aprendizaje, identidad, quién escribe el diario, enforcement.

## 5. Umbrales que reabrirían el caso (no opinionar sin esto)

- **BD central:** ≥100.000 eventos/repo o >50 MB **y** ≥2 máquinas/operadores escribiendo **y** >10 merges/semana (o >10 min/día de unión manual) **y** p95 >1 s **y** un operador dedicado al motor.
- **Triggers de BD:** 30 días con ≥2 procesos concurrentes sobre el mismo estado + ≥1 pérdida/corrupción por 100 runs **y** ≥3 consumidores con fan-out transaccional o ≥2 rutas que eviten el CLI.
- **Índice/consulta derivada:** >10.000 hallazgos con >10 s sostenidos en `verify-hands.py --json` o `verify.py --learn`, **o** consulta cross-repo que ni `jq` ni SQLite embebido resuelvan.

## 6. Artefactos (léelos en este orden)

1. `decision_synthesis.md` — la síntesis de decisión (empieza aquí).
2. `concepts_brief.md` — ronda 1 (BD global) y ronda 2 (índice consultable) con las 7 lentes; veredicto cerrar.
3. `stateless_architecture_analysis.md` — por qué mantener ficheros y qué costaría cambiarlo (A/B).
4. `stateless_architecture_analysis_partC.md` — unir ideas y paralelismo (claims 1-3).
5. `stateless_architecture_analysis_partD_triggers.md` — triggers y modelos débiles.
6. `state_defects_and_p1_plan.md` — detalle de los 4 defectos y plan P1 ticket a ticket.

## 7. Instrucciones para tu análisis

1. **No rehagas las mediciones**: están fechadas y con comando. Sí verifica los `file:line` citados; si un número te parece clave, repítelo y di cómo.
2. **Aplica los estándares del propio repo**: `standards/feature-spec.md` (problema raíz en una frase, ≥3 alternativas con matriz de descarte, 3-5 criterios con números, riesgos y límites), `zoom-out` (YAGNI: reutilizar antes de construir), `implementation-readiness` (¿dos ingenieros construirían lo mismo?).
3. **Distingue dolor medido de preferencia.** "Consulta única" sin número es preferencia; "dos runs pierden un update" es defecto.
4. **Ataca el riesgo del índice derivado**: una segunda copia sin política de refresco responde "no sabemos nada de X" cuando la fuente sí lo tiene; un falso negativo silencioso es peor que un grep lento.
5. **Contra-argumenta de verdad**: si crees que la BD compensa, usa los umbrales de §5 y di qué número falta. Si crees que no, di qué fix mínimo cubre el dolor.
6. **No propongas triggers de activación** sin resolver antes el riesgo de autonomía (ADR-003) y el coste de forzar un único camino de escritura (hoy: 10 rutas de código + 2 del modelo).

## 8. Derivas conocidas (no te sorprendan)

- `ADR/README.md` lista 7 ADRs, pero solo existen `001`, `002` y `003`; además el título de 003 en el índice ("Gate --partial/--aggregate") no coincide con el fichero (`003-limites-operativos.md`).
- `docs/ADR-agnostico-global.md` está en estado **propuesto**; su Fase 1 (mover estado a `~/.config/...`) no está implementada.
- `hands-run.py` **no tiene suite propia**; solo `test_verify.py` (36 tests). Los tests de concurrencia de P1-2 hay que construirlos.
- El término "stateless" no aparece en ningún ADR; es una descripción, no una decisión formal.

## 9. Snapshot

- Repo: `/ruta/al/goldfish`, ~5,2 MB, 30 ficheros de código/kit principales.
- Tests: `python3 test_verify.py` → 36/36 OK.
- Estado: `.goldfish/` con 4 eventos de journal, 5 líneas de `learned`, 132 líneas de `loop_state`, 1 run.
- Artefactos del caso: 6 documentos (lista en §6), escritos el 2026-12-03 entre 00:54 y 02:14.
