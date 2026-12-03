# Defectos de estado y plan P1 — detalle ejecutable

**Base:** análisis de `hands-run.py`, `verify.py`, `commands/goldfish-loop.md`; baseline de tests: `python3 test_verify.py` → **36 tests, OK, 54,8 s**.
**Alcance:** 4 defectos de estado identificados en la Parte C. No incluye P2 (hook `pre-commit`, CLI único de escritura) ni el hash de identidad del Paquete A, que está bloqueado por decisiones del operador.

## Parte 1 — Los 4 defectos

### D1 — Actualizaciones perdidas en `cmd_task` (severidad: media)

**Dónde:** `scripts/hands-run.py:458-489`.

**Qué pasa:** el comando hace read-modify-write sin lock:
1. `st = load_state(tema)` (línea 458)
2. muta `st["tareas"][id]` (481-488)
3. `save_state(tema, st)` (489)

Dos invocaciones concurrentes sobre el mismo run leen la misma foto; la segunda en guardar pisa la mutación de la primera. El marker de tarea es un fichero aparte (`task_marker`, `:463-470`) y sí sobrevive, pero el JSON de estado se queda con una sola tarea: `status` muestra progreso falso y no hay reconciliación marker→estado.

**Reproducción:**
```bash
# con un run 'T' existente con tareas t1 y t2 pendientes
(python3 scripts/hands-run.py task T t1 --estado done &) ; \
(python3 scripts/hands-run.py task T t2 --estado done &) ; wait
python3 scripts/hands-run.py status T   # una de las dos sigue pendiente
```
La ventana es pequeña (ms), pero crece con agentes paralelos marcando tareas.

**Por qué importa:** el estado es la memoria de reanudación (`:223-227`). Un estado que miente hace que un run reanude trabajo ya hecho o lo dé por hecho sin estarlo. No corrompe el árbol; corrompe la contabilidad.

**Fix:** lock por run (`flock` sobre `.goldfish/runs/<tema>.lock`) envolviendo load→mutate→save. `flock` se libera solo al morir el proceso: no hay locks huérfanos.

---

### D2 — Carrera y escritura no atómica del meta del enjambre (severidad: media)

**Dónde:** `scripts/hands-run.py:684-690` (lectura-modificación-escritura del meta) y `:645-654` (creación del meta).

**Qué pasa:** `merge-check` hace:
```python
meta = json.loads(meta_p.read_text())      # 687
if a.tema not in meta["mergeables"]:
    meta["mergeables"].append(a.tema)      # 689
    meta_p.write_text(...)                 # 690  ← no atómico
```
Dos `merge-check` simultáneos de hermanos distintos leen el mismo meta y el último pisa al primero: un run verificado desaparece de `mergeables`. Además, `write_text` directo deja JSON parcial si el proceso muere a mitad.

**Reproducción:**
```bash
# dos hermanos ya verificados y mergeables
(python3 scripts/hands-run.py merge-check hermano1 &) ; \
(python3 scripts/hands-run.py merge-check hermano2 &) ; wait
cat .goldfish/runs/<enjambre>-enjambre.json   # mergeables con uno solo
```
Y para el JSON parcial: matar el proceso durante `write_text` (ventana pequeña) o simular con un fichero grande.

**Por qué importa:** el meta es la lista de qué se puede mergear. Un falso negativo silencioso deja un run verificado fuera del gate; el operador no ve el error, solo nota que "falta" un hermano.

**Fix:** `flock` sobre `.goldfish/runs/<enjambre>.lock` + escritura tmp→replace. Aplicar el mismo writer atómico en `cmd_enjambre` (`:654`).

---

### D3 — `loop_state.json` único por repo, no por target (severidad: alta si se paraleliza; baja hoy)

**Dónde:** `commands/goldfish-loop.md:33-44` (ruta fija `.goldfish/loop_state.json`); lecturas en `:92`; referencias en `agents/goldfish-anticorrupcion.md:43`, `agents/goldfish-elephant.md:64`, `docs/ADR-agnostico-global.md:61,120`.

**Qué pasa:** el estado del ciclo es un solo fichero por repo. Dos `/goldfish-loop` en paralelo sobre documentos distintos comparten fichero: el segundo reescribe `ronda_actual`, `hallazgos_settled`, `fixes_aplicados` e `historial` del primero. El primero, en su ronda siguiente, reabre hallazgos ya settled ("retrocede a otro").

**Por qué hoy no explota:** el propio comando prohíbe auto-continuar y el ciclo es turn-taking (`commands/goldfish-loop.md:147-151`). El defecto es de diseño de ámbito, no de ejecución actual.

**Fix:** clave por target, p. ej. `.goldfish/loop_state-<slug>-<hash8(target)>.json`, e incluir `target_file` dentro del JSON. Es un cambio de protocolo (lo escribe el modelo), no de código Python. Actualizar las 4 referencias y migrar una vez desde el `loop_state.json` viejo si su `target_file` coincide.

**Aceptación:** dos loops sobre dos documentos distintos escriben ficheros distintos; ninguno pierde `hallazgos_settled` del otro.

---

### D4 — `learned.json` no atómico (severidad: baja-media)

**Dónde:** `verify.py:733-738` (`write_learned`).

**Qué pasa:** `dest.write_text(json.dumps(out, ...))` escribe en sitio. Un kill -9 a mitad deja JSON truncado; los comandos que lo leen "sin pensar" (docstring de `:734`) se encuentran un parse error o un fichero a medias. Dos `write_learned` concurrentes se pisan (misma clase que D1), aunque aquí el dato es derivado y regenerable.

**Por qué importa:** `learned.json` es de lectura caliente para los comandos; un fichero parcial rompe el ciclo hasta que alguien lo borre/regenera. El coste del fix es mínimo.

**Fix:** tmp→replace (mismo patrón que `save_state`, `hands-run.py:263-268`). Opcional: `os.fsync` antes del replace si se quiere durabilidad ante corte de energía (no necesario para el caso actual).

---

## Parte 2 — Plan P1 (listo para tickets)

**Orden recomendado:** T1 → T2 → T4 → T3 → T5. T1/T2 eliminan los dos defectos de concurrencia; T4 es barato; T3 es documental; T5 es el único con diseño nuevo.

| Ticket | Objetivo | Ficheros | Cambio | Test | Criterio de hecho | Riesgo | Est. |
|---|---|---|---|---|---|---|---|
| **P1-1** | Writer JSON atómico reutilizable | `scripts/hands-run.py` (junto a `save_state`, `:263-268`); `verify.py` (`:733-738`) | Helper `escribir_json_atomico(path, obj)` (tmp→replace); `save_state` y `write_learned` lo usan. Duplicar 8 líneas en cada script (no comparten módulo). | `test_verify.py`: `write_learned` deja JSON válido y no deja `.tmp`; test de fallo inyectado (escribir tmp y abortar) deja el destino anterior intacto. | `grep -c "write_text(json"` en ambos ficheros = 0 fuera del helper. | Ninguno relevante. | 1 h |
| **P1-2** | Lock por run en mutaciones de estado | `scripts/hands-run.py`: `cmd_task` (`:457-492`), `cmd_merge_check` (`:684-690`), `cmd_enjambre` (`:645-654`) | Context manager `lock_run(clave)` con `fcntl.flock` sobre `.goldfish/runs/<clave>.lock`. Envolver load→mutate→save completo (incluido marker en `cmd_task`). | Nuevo `test_hands.py` (unittest): lanzar 2 subprocesos `task` concurrentes con `multiprocessing.Barrier`; repetir 20×; ambas tareas quedan `done` en el JSON. Análogo para `merge-check` (2 hermanos → 2 en `mergeables`). | 20/20 iteraciones sin pérdida; sin `.lock` huérfano tras crash (`kill -9` y reintento). | `fcntl` no existe en Windows; el kit asume Linux/macOS (bash, flock). Documentarlo. No anidar locks (deadlock). | 3-4 h |
| **P1-3** | `write_learned` atómico | `verify.py:733-738` | Usar el helper de P1-1; sin cambio de semántica. | `test_verify.py` (clase `TestAprendizaje`): contenido final válido; escritura concurrente (2 hilos/procesos) no deja parciales. | Test verde y `learn()` idempotente. | Ninguno. | 1 h |
| **P1-4** | `loop_state` por target | `commands/goldfish-loop.md:36,92`; `agents/goldfish-anticorrupcion.md:43`; `agents/goldfish-elephant.md:64`; `docs/ADR-agnostico-global.md:61,120` | Ruta `.goldfish/loop_state-<slug>-<hash8>.json`; campo `target_file`; migración única desde el fichero viejo si coincide el target; actualizar todas las referencias. | Verificación manual: dos loops sobre dos documentos → dos ficheros, `hallazgos_settled` independientes. No hay test Python (lo escribe el modelo). | Dos loops paralelos no se pisan; referencias sin ruta fija antigua (`grep -rn "loop_state.json"` solo en histórico/ADR con nota). | Cambio de protocolo: si una referencia queda sin actualizar, el agente lee el fichero equivocado. Checklist de grep. | 1-2 h |
| **P1-5** | CLI de unión de journals | Nuevo `scripts/journals-union.py`; reutiliza `verify.py --learn` | `--repo <r> journal1.jsonl [journal2...] [--out .goldfish/journal.jsonl] [--strict] [--dry-run]`: parsea líneas, deduplica eventos exactos, ordena por `ts`, escribe atómico, recalcula `learned`. `--strict` falla si hay líneas inválidas. | `test_verify.py` o `test_journals_union.py`: dos journals con 1 evento común y 1 distinto → 3 únicos; ejecutar dos veces → mismo resultado (idempotente); `learned` recalculado coincide con `learn()` sobre el journal unido. | Idempotencia demostrada; 0 duplicados exactos; contadores de `learned` iguales al recálculo; líneas inválidas reportadas, no silenciadas. | Semántica de dedupe: decidir clave (evento exacto vs `doc+patron+ts`). Empezar por exacto; la identidad canónica llega con el Paquete A. | 4-6 h |

**Total P1:** ~1,5-2 días de trabajo efectivo, incluidos tests.

### Fuera de P1 (explícito)

- **Hash de identidad canónica (Paquete A, `docs/ADR-agnostico-global.md:206`):** es el fix de fondo de "unir ideas", pero está bloqueado por 4 decisiones del operador (`:203-208`): ámbito del aprendizaje, identidad, quién escribe el diario, enforcement. Sin esas decisiones, P1-5 deduplica eventos exactos, no redacciones distintas del mismo patrón.
- **P2 (hook `pre-commit` + CLI único de escritura):** contención de modelos débiles; no es un defecto de estado, es una capa nueva. Se decide después de P1.
- **Validar `version` de terreno (`verify-hands.py:204-211`):** deuda de estructura detectada, independiente de este paquete.

### Riesgos transversales

1. **`hands-run.py` no tiene suite propia.** Los tests de concurrencia (P1-2) son nuevos y hay que construirlos con subprocesos reales; un test con hilos no reproduce el fallo (el lock es entre procesos).
2. **Cambio de protocolo en P1-4.** El estado del loop lo escribe el modelo siguiendo el markdown; si el markdown y las referencias no quedan sincronizados, el agente escribe en un sitio y lee en otro.
3. **Dedupe de P1-5.** Sin identidad canónica, dos redacciones del mismo hallazgo siguen contando doble. El CLI no debe prometer más de lo que da: "une eventos, no interpreta".
4. **No tocar `save_state`'s atomicidad:** ya es correcta (`:263-268`). El defecto es el ciclo read-modify-write, no el write.

### Criterio de aceptación global

1. `python3 test_verify.py` sigue en 36/36 (más los nuevos).
2. Dos procesos `task` concurrentes sobre el mismo run: 20/20 sin pérdida.
3. Dos `merge-check` concurrentes: ambos hermanos en `mergeables`.
4. `kill -9` durante `write_learned`: nunca queda JSON parcial (o el anterior, o el nuevo completo).
5. Dos loops sobre targets distintos: estados separados, sin pérdida de `settled`.
6. `journals-union` ejecutado dos veces: resultado idéntico y `learned` igual al recálculo.
