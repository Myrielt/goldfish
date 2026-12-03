# Análisis arquitectónico — Parte C

## Evaluación de la justificación del operador a favor del estado estructurado/centralizado

> **Claims evaluados (desglose del enunciado del operador):**
> 1. «Tenerlo estructurado nos facilitaría la unión de estas ideas por más que yo pida más y más».
> 2. Ese mismo estado permitiría **absorber más y más alcance** sin rehacerlo.
> 3. «Mejoraría el flujo para paralelizar tareas sin que uno vaya detrás de otro, entorpezca a otro o retroceda a uno».
>
> **Método:** lectura directa del repo en `/ruta/al/goldfish` con `read`/`grep`/`glob`, más un benchmark local de `verify.learn()` con journals sintéticos. Cuando un problema **no** aparece en el código, se dice y se explica cómo se buscó.
>
> **Límites:** el análisis stateless-vs-cambio (`stateless_architecture_analysis.md`) aún no existía al escribir esto; no se usó. `concepts_brief.md` sí se leyó como contexto (es un artefacto del enjambre, no una fuente de verdad). **No se modificó ninguno de los dos.**

---

## 0. Veredicto en una frase

La intuición es correcta en dirección pero identifica mal la pieza que falta: **el estado de Goldfish ya es estructurado** (JSON y JSONL con campos nombrados, no texto libre). Lo que falta para «unir ideas» es **identidad canónica del hallazgo y una política de merge**; lo que falta para paralelizar sin pisarse es **locking y estado por ámbito**, no un motor de base de datos. Una BD central no compra ninguna de las tres cosas por sí sola, y en el claim 3 puede empeorar el problema al introducir un escritor único.

---

## 1. CLAIM 1 — «Unir ideas»: ¿cómo se consolidan hoy dos runs, dos agentes o dos repos?

### 1.1 Inventario de los mecanismos que existen hoy

| Mecanismo | Qué guarda | Ámbito | ¿Fusiona? | Evidencia |
|---|---|---|---|---|
| `journal.jsonl` | Una línea JSON por hallazgo resuelto: `ts`, `doc`, `patron`, `severidad`, `categoria`, `estado` | Por repo (`.goldfish/`) | **No.** Es un log append-only; unir dos journals es copiar líneas | `verify.py:676`, `commands/goldfish-resolve.md:156-162` |
| `learned.json` | Destilado derivado del journal: `asentados`, `promocionables`, `ruidosos`, `eventos` | Por repo | **No.** Se **recalcula entero** desde el journal, no se mergea | `verify.py:683-730`, `verify.py:733-739` |
| `loop_state.json` | Memoria de un ciclo `/goldfish-loop`: ronda, settled, fixes, historial | **Por repo, no por documento** (un solo fichero) | **No.** Se reescribe completo cada ronda | `commands/goldfish-loop.md:31-44` |
| `merge-check` / `merge` | Estados de runs hermanos y `mergeables` | Por repo | **No fusiona nada.** `merge-check` solo verifica y anota; `cmd_merge` no ejecuta `git merge` | `hands-run.py:660-692`, `hands-run.py:862-957`; confirmado por `goldfish_verdict.md:36` y `docs/designs/hands-paralelismo-interno.md:24` |
| `concepts_brief.md` / ADRs | Ideas y decisiones en Markdown | Por repo / por corpus | **No por código.** Lo consolida un LLM (synthesizer) con dedupe por «(ámbito, idea)» | `commands/goldfish.md:142-144`, `commands/goldfish-brainstorm.md:37` |
| Índice de ADRs | Tabla de decisiones | Por repo | **No.** Ya divergió: declara 004–007, esos ficheros no existen | `ADR/README.md:10-13` vs `ls ADR/` (solo 001–003 + README) |

### 1.2 Respuestas directas

**¿Existe merge/unificación o hay que hacerlo a mano?**
Hoy **hay que hacerlo a mano**, en tres niveles:

1. **Estado de aprendizaje:** no hay comando `learn --merge` ni equivalente. `learn()` recibe un único `repo` y lee un único journal (`verify.py:683-691`). Para unir dos repos hay que concatenar los `.goldfish/journal.jsonl` a mano y volver a ejecutar `verify.py --learn`.
2. **Estado de ciclo:** `loop_state.json` vive en una ruta fija por repo, no por `target_file` (`commands/goldfish-loop.md:36`). Dos ciclos paralelos sobre documentos distintos comparten el mismo fichero y el último que escribe borra al otro.
3. **Código:** `merge-check` **no fusiona**; solo comprueba y apunta el run en `meta["mergeables"]` (`hands-run.py:684-690`). `cmd_merge` ejecuta el gate agregado y marca `convergido`, pero **no contiene ninguna llamada a `git merge`** (búsqueda: `grep -n "git.*merge\|squash" scripts/hands-run.py` → solo el docstring de la línea 863). El merge de ramas lo hace el operador.

**¿Un CLI de unión sobre JSON (jq/sqlite-utils) o un git merge de estado resolvería sin BD?**
Sí para el estado de hoy, con matices importantes:

- **`jq`/`sqlite-utils` sí.** El journal es JSONL: `cat repoA/.goldfish/journal.jsonl repoB/.goldfish/journal.jsonl` y agrupar por clave es un `jq -s 'group_by(.patron)'`; `sqlite-utils insert` carga el JSONL en un `.db` efímero para consultar sin servidor. Cero dependencia operativa.
- **`git merge` no resuelve por sí solo.** `journal.jsonl` es línea a línea y dos appends paralelos al final del fichero **conflictan en el EOF**; haría falta un merge driver `union`, y aun así quedarían duplicados y orden indefinido. `learned.json` es un objeto derivado que se reescribe entero: mergearlo es mergear un artefacto, no una fuente. `loop_state.json` es un objeto JSON reescrito en cada ronda: conflicto garantizado, sin resolución línea a línea.
- **La operación correcta no es mergear `learned.json`, es mergear journals y recalcular.** `learn()` ya es determinista y deriva todo del journal (`verify.py:694-730`). Un `goldfish-merge` de ~80 líneas que concatene, deduplique y llame a `write_learned()` resuelve el caso sin BD.

**¿Qué se rompe al unir dos `learned.json`?**
Un merge directo de los destilados es incorrecto por estas razones, todas verificables:

1. **Clave de identidad = texto libre.** `key = str(ev.get("patron") or ev.get("hallazgo")).strip().lower()` (`verify.py:705`). Dos redacciones del mismo problema son dos claves y nunca suman. El propio ADR lo documenta como deficiencia A1: `docs/ADR-agnostico-global.md:194`. Una BD **no arregla esto**: indexaría la misma basura con otro motor.
2. **Contadores duplicados.** Si los dos `learned.json` derivan de journals que comparten eventos (p. ej. el mismo repo auditado dos veces), sumar `aplicado`/`contestado`/`veces` cuenta el mismo evento dos veces. `eventos` también se infla.
3. **`primero` no se suma.** Es un timestamp; el merge correcto es `min()`, no suma ni «el último gana» (`verify.py:710`).
4. **`docs` es un conjunto.** La unión de sets es correcta, pero un merge ingenuo de arrays deja duplicados (`verify.py:712`, `verify.py:726-728`).
5. **Categorías contradictorias.** Un patrón puede ser `promocionable` en un repo y `ruidoso` en otro; aparecería en dos arrays a la vez. La decisión solo es válida **recalculando sobre el journal unificado**, no fusionando salidas.
6. **Sin versión de esquema.** El destilado no lleva `version` (`verify.py:729-730`); dos `learned.json` generados por versiones distintas de `verify.py` no son fusionables con garantías.
7. **Sin procedencia.** El ADR ya lo declara como A8: no se distingue lo aprendido en un repo de lo aprendido en el componente (`docs/ADR-agnostico-global.md:201`). Unir «ideas de dos repos» sin campo de origen produce un agregado que no se puede auditar.

### 1.3 ¿Duele hoy?

**Parcialmente, y no por falta de estructura.** El estado ya es estructurado; lo que duele es:

- que la identidad es texto libre (semántica, no almacenamiento);
- que no hay comando de unión (herramienta, no motor);
- que `loop_state.json` no está particionado por documento (diseño de ámbito).

Volumen actual medido en este repo: **4 eventos** en `.goldfish/journal.jsonl` (643 bytes), `learned.json` de **75 bytes**, **6** runs en `.goldfish/runs/`. A ese tamaño, «unir a mano» son segundos y no hay dolor operativo medible.

**Veredicto Claim 1: hipotético en su forma actual, con una parte real (no hay merge tool) que se resuelve con un CLI, no con una BD.**

---

## 2. CLAIM 2 — «Absorber más y más alcance»: crecimiento de volumen vs crecimiento de tipos

### 2.1 La distinción que el claim mezcla

| Tipo de crecimiento | Ejemplo | Mecanismo actual | Coste marginal | ¿Necesita BD? |
|---|---|---|---|---|
| **Volumen** (más filas del mismo tipo) | más hallazgos, más runs, más eventos | Journal append-only + recálculo `learn()` | Lineal en lectura; sin migración | No. A escala, índice local o SQLite FTS |
| **Tipos/schema** (entidades nuevas) | «ahora quiero requisitos», «ahora decisiones», «ahora relaciones entre hallazgos» | JSON admite campos aditivos; descriptores de terreno con `version`; planes con `version` | Aditivo ≈ 0; renombrar/relacionar exige migración **en cualquier almacén** | No por sí sola; la migración existe igual |

### 2.2 Volumen: medido, no supuesto

Benchmark ejecutado en esta sesión con `verify.learn()` sobre journals sintéticos (mismo formato, 200 patrones, 50 docs):

| Eventos | Tiempo `learn()` | Tamaño journal |
|---:|---:|---:|
| 100 | 5,6 ms | 11 KB |
| 1.000 | 17,7 ms | 114 KB |
| 10.000 | 154 ms | 1,1 MB |
| 100.000 | 1.231 ms | 11,4 MB |

`learn()` lee el fichero entero (`j.read_text()`, `verify.py:696`) y agrega en memoria. Es **O(n) en tiempo y en memoria**, sin índice. A 100.000 eventos tarda ~1,2 s y consume ~11 MB: perfectamente tolerable para un CLI que se ejecuta al cerrar un ciclo. A 1.000.000 serían ~12 s y ~114 MB, y ahí sí conviene un índice. Pero la solución proporcionada es **SQLite FTS local o rotación/caché**, no un servidor central.

### 2.3 Tipos/schema: el versionado que ya existe es más débil de lo que parece

- **Planes:** `verify-hands.py` exige `plan["version"] == 1` y aborta si no (`verify-hands.py:234-235`). Eso es un contrato real.
- **Terrenos:** los descriptores llevan `version` (`reference/terrenos/rust-demo-test.json:2` declara `2`; `reference/terrenos/README.md:9` documenta `v1`), pero **nadie valida esa versión al cargar**: `cargar_terreno()` hace `json.loads` y devuelve el dict sin comprobar `version` (`verify-hands.py:204-211`). El versionado del terreno es hoy **decorativo**: sirve para documentar, no para gatear compatibilidad.
- **`learned.json`:** no tiene `version` (ver §1.2.6).

Conclusión honesta: **el crecimiento de tipos no está resuelto hoy** (no hay validación de versión de terreno ni de `learned`), pero una BD tampoco lo resuelve: añadir una entidad nueva sigue exigiendo decidir su esquema, su identidad y su migración. La diferencia es que en JSON la migración puede ser aditiva y tolerante; en una BD relacional es DDL + backfill + ventana de compatibilidad.

### 2.4 YAGNI

El claim pide construir para requisitos **futuros no declarados** («por más que yo pida más y más»). No hay en el repo un backlog de entidades nuevas, ni un consumidor que hoy haga joins, ni una consulta cross-repo recurrente. Construir el motor ahora:

- **no elimina** el coste de modelar cada requisito futuro (solo lo traslada);
- **añade** un coste fijo que hoy no existe: migraciones, backup, locking, observabilidad, versionado de esquema, SPOF y un operador que no es DBA. Ese catálogo está medido en `concepts_brief.md:46-52` para un cambio *menor* (stamping de campos); una BD completa lo multiplica.
- **puede frenar** la evolución: en JSON, añadir un campo es un `dict` más; en una BD, es una migración que hay que coordinar con el despliegue.

**Veredicto Claim 2: hipotético. El volumen está cubierto hasta ~100k eventos con el mecanismo actual (medido). El crecimiento de tipos exigiría migración con o sin BD; centralizar ahora solo adelanta deuda especulativa.**

---

## 3. CLAIM 3 — «Paralelizar sin que uno vaya detrás, entorpezca o retroceda a otro»

### 3.1 Lo que sí está aislado hoy

| Aislamiento | Evidencia | Estado |
|---|---|---|
| Código por run: worktree + rama única; nunca borra ramas/worktrees | `hands-run.py:350-360`, `hands-run.py:385-405`, `ADR/003-limites-operativos.md:21-23` | **Real** |
| Estado por run: un JSON por `tema`, escritura atómica tmp→replace | `hands-run.py:226-227`, `hands-run.py:263-268` | **Parcial** (atómico contra fichero a medias, no contra actualización perdida) |
| Merge con revert solo en la rama del run; `main` no se toca | `hands-run.py:862-865`, `hands-run.py:931-944` | **Real** |
| Terreno declarado y versionado por run | `hands-run.py:415-416`, `verify-hands.py:198-219` | **Real como metadato**, versión no validada |
| Estado global por repo fuera del árbol auditado | `docs/ADR-agnostico-global.md:60-67` | **Propuesto, no implementado**: `verify.py:676-677` sigue escribiendo `.goldfish/` del repo, y no existe `state_dir`/`GOLDFISH_HOME` en el código |

### 3.2 Modos de fallo reales que el aislamiento actual NO cubre

1. **Actualización perdida en el estado del run (mismo `tema`).**
   `cmd_task` hace `load_state()` (lee todo), muta en memoria y `save_state()` (escribe todo) sin lock: `hands-run.py:458` → `hands-run.py:489`. Dos procesos que marquen tareas distintas del mismo run pueden perder una de las dos marcas. El `replace` atómico evita un fichero corrupto, **no evita que el último escritor pise al primero**. Gravedad: media; hoy enmascarada porque la ejecución es serial (§3.3), pero es exactamente el escenario que el operador quiere habilitar.

2. **Carrera en el meta del enjambre.**
   `cmd_merge_check` lee `meta`, hace `append` y reescribe con `write_text` sin lock ni tmp→replace: `hands-run.py:686-690`. Dos hermanos que terminen a la vez pueden perder un `mergeable` y, si uno lee mientras el otro trunca, ver JSON parcial. Gravedad: media.

3. **`loop_state.json` es por repo, no por documento.**
   Ruta fija `.goldfish/loop_state.json` (`commands/goldfish-loop.md:36`), con un único `target_file` (`hands-run` no interviene; el estado lo escribe el modelo). Dos `/goldfish-loop` en paralelo sobre documentos distintos comparten fichero: el segundo borra `hallazgos_settled` y `fixes_aplicados` del primero. Esto **sí** es «entorpecer a otro» y **sí** puede «retroceder a uno» (reabrir lo ya settled). Gravedad: alta si se paraleliza el ciclo; hoy el turn-taking (`commands/goldfish-loop.md:147-151`) lo evita en la práctica.

4. **`learned.json` no atómico y journal sin lock.**
   `write_learned()` usa `dest.write_text(...)` directo (`verify.py:738`), no tmp→replace: un lector concurrente puede ver el fichero truncado. El journal lo escribe el modelo con «una línea JSON» (`commands/goldfish-resolve.md:156-162`), sin `O_APPEND` garantizado ni `fsync`; `learn()` descarta en silencio las líneas mal formadas o parciales (`verify.py:698-703`), de modo que un append concurrente con una lectura puede **perder un evento sin avisar**. Gravedad: baja por volumen, real por semántica (pérdida silenciosa).

5. **Reutilización del mismo `tema` + revert.**
   Dos invocaciones con el mismo `tema` comparten worktree (`worktree_dir(tema)`, `hands-run.py:242-244`). `start` aborta si el worktree está sucio (`hands-run.py:387-395`), lo que evita el caso normal; pero si una de las dos ya hizo commit y la otra deja cambios sin commit, el `git reset --hard base_commit` del merge (`hands-run.py:936`) borra esos cambios. Afecta solo a la rama del run, pero **es un «retrocede a otro»** dentro del mismo run. Gravedad: media-baja; se elimina prohibiendo reutilizar `tema` en paralelo (sufijo único, como ya se hace con ramas en `hands-run.py:355-361`).

6. **Dos repos compartiendo índice: hoy no ocurre.**
   No hay índice compartido: cada repo tiene su `.goldfish/` (`verify.py:676-677`, `hands-run.py:138-139`). Buscado con `grep -rn "state/\|GOLDFISH_HOME" verify.py install.sh commands/*.md` → sin resultados; el estado global por repo del ADR no está implementado. Por tanto, la colisión cross-repo es **hipotética**, no observada.

### 3.3 El hallazgo incómodo: hoy no hay paralelismo de ejecución real

`dispatch` se documenta como «sub-agentes paralelos» (`hands-run.py:960-964`) y el ADR-002 dice «Hilos Python» (`ADR/002-dispatch-subagents.md:11`), pero el código lanza cada sub-agente con `subprocess.run(...)` **bloqueante dentro de un `for`** (`hands-run.py:1031-1033`); `review` hace lo mismo (`hands-run.py:1108`). No hay `ThreadPoolExecutor`, `Popen` ni `asyncio` en el fichero (búsqueda: `grep -n "Thread\|Popen\|concurrent\|async" scripts/hands-run.py` → sin resultados). `enjambre` crea estados de runs hermanos, pero no los ejecuta (`hands-run.py:620-657`).

Es decir: **el escenario que el claim 3 teme (varios agentes pisándose) todavía no se produce a escala**, porque la herramienta ejecuta de uno en uno; el paralelismo es hoy una estructura de datos (worktrees + estados) preparada para que un orquestador externo la use. Esto refuerza la conclusión: el problema a resolver primero es **hacer el paralelismo real con aislamiento**, no comprar un almacén central para un paralelismo que aún no corre.

### 3.4 ¿Una BD central cubriría estos fallos? ¿A qué precio?

| Fallo | ¿Lo cubre una BD central? | Comentario |
|---|---|---|
| Actualización perdida mismo run | Sí, con transacción + `SELECT ... FOR UPDATE` | Pero un lockfile por run lo cubre con ~20 líneas y sin servidor |
| Carrera meta enjambre | Sí, con transacción | Ídem: lock + escritura atómica |
| `loop_state` por repo | **No** | Es un problema de **clave de ámbito** (target), no de motor; la BD también necesita `WHERE target = ?` |
| `learned` no atómico | Sí, con transacción | tmp→replace lo cubre |
| Journal sin append seguro | Sí, con transacción | `O_APPEND` + `fsync` o SQLite local lo cubren |
| Mismo `tema` + reset | **No** | Es una regla de negocio (no reutilizar tema); la BD no impide dos writers del mismo run |
| Unir ideas semánticamente | **No** | Requiere identidad canónica + criterio; el motor es indiferente |

Precio de la BD central: esquema y migraciones, pool/conexiones, backup/restore, observabilidad, locking y contienda, SPOF, y un operador sin DBA. Y un efecto paradójico: **un escritor único central serializa a los agentes**, que es justo el «uno detrás de otro» que el operador quiere evitar. Los ficheros por run, en cambio, permiten escritura concurrente real en runs distintos.

**Veredicto Claim 3: real hoy en el estado (no en el código); los fallos se corrigen con locking, ámbito por documento y escritura atómica. Una BD central no es necesaria y puede reintroducir serialización.**

---

# CIERRE OBLIGATORIO — PARTE C

## C.1 Veredicto por claim

| Claim | Veredicto | Evidencia principal |
|---|---|---|
| **1. Unir ideas** | **Hipotético en lo esencial; real solo la ausencia de herramienta de unión.** El estado ya es estructurado; falta identidad canónica y merge de journals. | `verify.py:705` (clave texto libre), `verify.py:683-739` (recalcula, no mergea), `commands/goldfish-loop.md:36` (estado único por repo), `hands-run.py:660-692` y `862-957` (merge-check no fusiona), `ADR/README.md:10-13` (índice divergente) |
| **2. Absorber alcance** | **Hipotético.** Volumen cubierto hasta ~100k eventos (1,2 s medido); tipos exigen migración con o sin BD; el versionado de terreno no se valida. | Benchmark §2.2; `verify-hands.py:204-211` (sin check de versión); `verify-hands.py:234-235` (solo planes); `reference/terrenos/rust-demo-test.json:2` vs `README.md:9` |
| **3. Paralelizar sin pisarse** | **Real en estado, no en código.** Worktrees aíslan el código; el estado tiene carreras; la ejecución es serial hoy. | `hands-run.py:458/489` (lost update), `hands-run.py:686-690` (meta RMW), `commands/goldfish-loop.md:36` (loop state compartido), `hands-run.py:931-944` (reset por run), `hands-run.py:1031-1033` (dispatch serial) |

## C.2 La solución MÁS SIMPLE (anti-YAGNI) para lo que duele de verdad

Ordenadas por dolor/evidencia; **ninguna requiere BD**:

1. **`loop_state` por objetivo** (5 líneas): `.goldfish/loop_state-<hash(target)>.json` o incluir `target_file` en la clave. Elimina el «retrocede a otro» más grave.
2. **Lockfile por run + escritura atómica del meta del enjambre** (~20-30 líneas): `flock` sobre `.goldfish/runs/<tema>.lock` en `cmd_task`/`cmd_merge_check`, y `tmp→replace` para el meta. Elimina actualizaciones perdidas y JSON parcial.
3. **`write_learned()` atómico** (5 líneas): `tmp.write_text(...); tmp.replace(dest)` como ya hace `save_state` (`hands-run.py:266-268`). Elimina lecturas truncadas.
4. **CLI `goldfish-merge` de journals** (~80 líneas): concatenar, deduplicar por `(ts, doc, patron, categoria, estado)`, recalcular `learned`. Resuelve «unir dos runs/repos» sin tocar el formato.
5. **Identidad canónica del hallazgo** (1-2 días, no infraestructura): `hash(lente, ámbito_normalizado, afirmación_canónica)` como propone el ADR (`docs/ADR-agnostico-global.md:206`). Sin esto, ni la BD ni el CLI arreglan la unión semántica.
6. **Si algún día hay volumen**: SQLite FTS local sobre el journal, o rotación; sigue sin ser central.
7. **Si algún día hay paralelismo real**: prohibir reutilizar `tema` en paralelo (sufijo único ya existente para ramas) y ejecutar `dispatch` con `ThreadPoolExecutor`/`Popen`; el aislamiento de worktrees ya está.

## C.3 Lo que no duele hoy (dicho sin adornos)

- **El volumen no duele:** 4 eventos, 75 bytes de `learned`, 6 runs.
- **La unión cross-repo no duele:** no hay índice compartido ni consulta cross-repo; cada repo tiene su estado.
- **El paralelismo real no duele porque no corre:** `dispatch`/`review` son seriales en el código actual.
- **El «más y más alcance» no está declarado:** no hay backlog de entidades nuevas; construir para él es YAGNI.
- **El claim 1, en su versión fuerte («una BD facilita unir»), no se sostiene:** el problema es de identidad y política, no de motor. La intuición acierta en que estructurar ayuda; se equivoca en que **ya está estructurado** y en que la pieza que falta sea una BD.

## C.4 Tabla resumen

| Claim | ¿Duele hoy? | Mecanismo actual | Alternativa mínima | ¿Requiere BD central? |
|---|---|---|---|---|
| 1. Unir ideas | **Parcial** (no hay merge tool; identidad libre) | Journal JSONL + `learned` recalculado; `loop_state` único; `merge-check` no fusiona | `goldfish-merge` (concat + dedupe + recalcular) + hash de identidad | **No** |
| 2. Más alcance | **No** (volumen 4 eventos; tipos no declarados) | Append-only + O(n); plan v1; terreno v1/v2 sin validar | Índice/caché local o SQLite FTS si >100k; validar `version`; campos aditivos | **No** |
| 3. Paralelizar sin pisarse | **Sí en estado; no en código** (ejecución serial) | Worktrees por run; `save_state` atómico; sin locks | `flock` por run + `loop_state` por target + `write_learned` atómico + tema único | **No** (solo multi-máquina) |

## C.5 Condición medible que justificaría centralizar

La centralización (y aun así, empezando por **SQLite embebido**, no Postgres/Redis) solo se justifica si se cumplen **varias** de estas condiciones a la vez, medidas — no anticipadas:

| Dimensión | Umbral medible | Estado actual medido |
|---|---|---|
| **Volumen** | `verify.py --learn` p95 > **2 s** o journal > **50 MB** o > **100.000 eventos por repo** | 100k → 1,23 s / 11,4 MB; real: 4 eventos |
| **Repos** | > **3 repos** con consulta cross-repo recurrente (> **1/día**) que hoy exija concatenar a mano | 1 repo activo; estado por repo |
| **Máquinas/operadores** | ≥ **2 máquinas** o ≥ **2 operadores** escribiendo el mismo estado (los ficheros locales dejan de ser suficientes) | 1 máquina, 1 operador |
| **Concurrencia** | ≥ **1 actualización perdida/semana** medida, o > **2 runs concurrentes** sobre el mismo repo | 0 medida; ejecución serial |
| **Fricción de merge** | > **10 merges/semana** de runs hermanos, o > **10 min/día** de unión manual, y > **20 %** de runs con hermanos | 6 runs totales; 0 `mergeables` |
| **Latencia de consulta** | consulta cross-entidad > **5 s** con el mecanismo actual, repetida > **10 veces/día** | no existe esa consulta |

**Regla de decisión:** mientras no se cumplan **volumen + (multi-máquina o multi-operador) + fricción de merge medida**, la respuesta correcta es **no centralizar**; aplicar C.2 puntos 1–4, que cuestan horas y eliminan los fallos reales. Si se cumplen, evaluar **SQLite por repo o agregado de solo lectura** antes que un servidor central; el servidor solo si hay escritura concurrente multi-máquina real.

---

## Anexo — Cómo se buscó lo que no aparece

- **Sin locking:** `grep -rn "flock\|fcntl\|filelock\|\.lock" scripts/*.py verify.py commands/*.md` → solo `bun.lock` (nombre de fichero de dependencias, `hands-run.py:774`), ningún lock de estado.
- **Sin `git merge`:** `grep -n "git.*merge\|squash" scripts/hands-run.py` → solo el docstring de `cmd_merge` (`:863`); ninguna llamada.
- **Sin estado global del ADR:** `grep -rn "GOLDFISH_HOME\|state/" verify.py install.sh commands/*.md` → sin resultados; `verify.py:676-677` sigue con `.goldfish/`.
- **Sin paralelismo real:** `grep -n "Thread\|ThreadPool\|Popen\|concurrent\|async" scripts/hands-run.py` → sin resultados; todos los lanzamientos son `subprocess.run` bloqueante (`:1033`, `:1108`).
- **Sin versión de terreno validada:** `verify-hands.py:204-211` carga el JSON y lo devuelve; no hay `if d.get("version") != ...` en el fichero (búsqueda `grep -n "version" scripts/verify-hands.py` → solo el plan, `:234`).
