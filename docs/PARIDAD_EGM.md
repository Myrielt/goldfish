# Paridad con google/elephant-goldfish-model

Comparación entre este port (`goldfish`) y el upstream de Google
(`google/elephant-goldfish-model`, Apache-2.0, 324 blobs, HEAD `main`).

Medido contra el árbol real del upstream vía la API de GitHub, no de memoria.

## Veredicto

**Cobertura funcional completa, formato divergente.** La arquitectura central
coincide (Elefante + Goldfish, revisores en contexto fresco, sintetizador,
estándares de documento, drill de deriva) y las dos skills que faltaban
(`egm-review-loop` y `egm-bootstrap`) están adaptadas a nuestro ciclo, no
copiadas. Lo que **no** es equivalente es el formato: upstream distribuye
skills (`SKILL.md` + `TEST.md` + `test_scenarios.yaml`) y nosotros distribuimos
comandos.

| Dimensión | Estado |
|---|---|
| Modelo Elephant/Goldfish | ✅ equivalente |
| Revisor de deriva | ✅ portado, con prefiltrado determinista adicional |
| Sintetizador / enjambre | ✅ equivalente |
| Standards de documento | ✅ 5/5 |
| Cobertura de skills | ✅ 7/7 (adaptadas, no copiadas) |
| Modo review genérico | ✅ `/goldfish` (pasada) + `/goldfish-loop` (ciclo) |
| Convergencia, cap, churn, settled | ✅ en `/goldfish-loop` |
| Cobertura documental de árbol | ✅ en `/goldfish-bootstrap` (audita, no genera contratos) |
| Formato de entrega | ❌ comandos vs skills (`SKILL.md` + `TEST.md` + `test_scenarios.yaml`) |
| Distribuible como plugin multi-harness | ❌ no |
| Orquestador de bootstrap | ➖ innecesario: no generamos contratos (§ adaptaciones) |
| Contrainterrogatorio adversarial | ➕ extensión propia, no está en upstream |
| Verificación determinista | ➕ extensión propia, no está en upstream |

## Adaptaciones: qué cambiamos y qué costó

Upstream y nosotros no tenemos el mismo ciclo, así que copiar sus skills
habría producido un tool que habla un idioma que el resto de nuestro sistema
no entiende. Dos adaptaciones, con sus beneficios y contras:

### 1. `egm-review-loop` → `/goldfish-loop`

**Diferencia de forma.** Upstream tiene `egm-review` (una pasada) y
`egm-review-loop` (el ciclo) como piezas separadas, porque su `review` no
itera. Nuestro `/goldfish` **ya** itera: tiene compuertas entre fases y un tope
de re-auditoría por fase. Por eso el loop no es un comando paralelo sino un
modo del mismo ciclo.

**Qué se conserva de upstream** (medido, no aproximado):

| Regla de upstream | En `/goldfish-loop` |
|---|---|
| Re-resolución incondicional del rango antes de cada ronda | Paso 1.3 — los números de línea se recalculan siempre, nunca se cachean |
| Convergencia = 2 rondas limpias consecutivas | Paso 5 |
| Cap de 5 rondas | `MaxRondas`, tope duro con salida explícita |
| Churn: hallazgo nuevo en el ámbito de un fix aplicado | Paso 3 y Paso 6 |
| Findings settled: no se reabren | `hallazgos_settled` en `loop_state.json` |
| Ronda sucia si algún revisor quedó `not run` | Paso 5 |
| Turn-taking: el driver espera al humano | Paso 6 — **para al final de cada ronda** |
| Revisores frescos, sin hallazgos previos | Paso 2 |

**Qué se cambia, y por qué:**

| Cambio | Beneficio | Contra |
|---|---|---|
| El estado del ciclo vive en `.goldfish/loop_state.json`, no en el contexto | El loop sobrevive a un reinicio de sesión y es auditable | Hay que escribir ese fichero; si el operador edita el documento a mano entre rondas, el estado puede quedar desfasado (se mitiga re-leyendo el rango en cada ronda) |
| Los revisores no reciben los hallazgos de la ronda anterior | No se confirma lo ya encontrado: cada ronda busca de verdad | El revisor puede volver a encontrar algo que ya se arregló; el filtro de `settled`/`churn` es la red que lo evita, y depende de que el ámbito se describa igual en ambas rondas |
| Se reusa `/goldfish-resolve` como aplicador en vez de reimplementarlo | Una sola definición de `CONTEST`/`ESCALATE`/`PROPOSE FIX`/`DECLINE` | `/goldfish-loop` hereda cualquier defecto de `/goldfish-resolve` |
| Se reusa `verify.py` como indicador de verdad | El contador de `FALSE` da una medida objetiva de mejora por ronda | Solo mide lo comprobable; una ronda puede mejorar sin mover el contador y eso no cuenta como convergencia (correcto: convergencia la dan los revisores) |
| Una compuerta de aprobación por ronda, no por hallazgo | Menos interrupciones: el operador aprueba un lote | Aprobar en lote puede dejar fixes que el operador no quería |
| Tope de 5 rondas y parada al final de cada una | El loop es supervisable y no se auto-continúa | Más turnos y más interrupciones que un loop automático |

**Contras que aceptamos conscientemente:**

1. **No es un loop desatendido.** Upstream también exige turno humano entre
   rondas, así que aquí no nos alejamos: pero nuestro tope de 5 rondas con
   parada por ronda puede cansar. Mitigación: `--max-rondas`.
2. **El estado en fichero puede desfasarse** si el operador edita el documento
   fuera del ciclo. Mitigación: los rangos se re-leen, pero los `settled` se
   mantienen (que es lo correcto: un hallazgo decidido no se reabre por un
   cambio externo).
3. **La convergencia depende de la calidad de los revisores**, igual que en
   upstream. No hay forma de medirla sin falsos positivos.

### 2. `egm-bootstrap` → `/goldfish-bootstrap`

**La diferencia de fondo: upstream *genera* contratos; nosotros *auditamos* la
documentación.**

Upstream `egm-bootstrap` produce README de "Peanuts" (componente) y "Hay"
(repo) por todo el árbol, con un scout de solo lectura que extrae
`{interface, invariants, side_effects}` y un orquestador que particiona el
árbol para paralelizar.

**Por qué no lo copiamos:** nuestro ciclo ya tiene las dos piezas que lo hacen
innecesario:

- `verify.py` mide las afirmaciones de un documento contra el repo y la base
  de datos.
- `goldfish-codebase-details` contrasta cada fichero, símbolo, endpoint y campo
  que el documento nombra contra el estado real, con `file:line`.

Lo único que faltaba era la **cobertura**: saber qué directorios con código no
tienen documentación. Eso es lo que hace nuestro `/goldfish-bootstrap`.

| Aspecto | Upstream | Nuestro `/goldfish-bootstrap` |
|---|---|---|
| Objetivo | Generar README de contrato por directorio | Auditar qué falta, qué miente y qué está viejo |
| Extracción de símbolos | Scout dedicado con JSON schema | `goldfish-codebase-details` (mismo propósito, otro formato) |
| Escritura | Automática | Solo con `--escribir`, y solo lo que el operador aprueba |
| Compuerta de tamaño | >15 directorios → pide aprobación | Igual (`--max-dirs`, por defecto 15) |
| Recorrido | BFS incremental, nunca `find` recursivo | Igual |
| Particionado y sub-orchestradores | Sí | No: sin particionado |
| Política sobre README existentes | Extrae y fusiona, no sobrescribe | No se toca un README escrito por una persona sin aprobación explícita |
| Verificación final de enlaces | Obligatoria | Sí (Paso 6) |
| Verificación del README generado | No explícita | Sí: el README nuevo pasa por `verify.py`; si sale `FALSE`, se corrige antes de seguir |

**Beneficios de auditar en vez de generar:**

1. **No inventamos documentación.** Un README generado que describe la
   estructura en vez de los contratos hay que mantenerlo, y envejece peor que
   el código que documenta. El README de un humano con una afirmación falsa es
   un bug localizado; el README generado con una afirmación falsa es un patrón
   de mentiras que se propaga.
2. **Encaja con lo que ya sabemos medir.** `verify.py` + `codebase-details` dan
   hallazgos con evidencia (`file:line`). Un generador produce texto, no
   evidencia.
3. **Menos superficie que mantener.** Un orquestador con particionado
   adaptativo, scouts y esquemas JSON es código que hay que depurar; el
   equivalente upstream son cientos de líneas de skill y varios ficheros de
   referencia.

**Contras que aceptamos:**

1. **No creamos la documentación que falta**, la señalamos. Quien quiera
   README de contrato lo escribe (o lo encarga), y el comando deja el trabajo
   preparado: la lista de símbolos con `file:line` y la prioridad de escritura.
2. **Sin paralelismo**: auditar un árbol grande es secuencial y lento. Es el
   precio de no tener el orquestador. Para árboles grandes, el flujo es
   auditar por partes.
3. **El scout de upstream tiene límites finos** (orden de lectura de ficheros,
   budgets de ~1.500 líneas por llamada, exclusiones). Nuestro
   `codebase-details` no los tiene: puede perder cobertura en directorios
   grandes. Es la brecha técnica más concreta que queda abierta.

## Skills: 7 de 7 (5 copiados, 2 adaptados)

| Upstream | Ours | Estado |
|---|---|---|
| `egm-brainstorm` | `/goldfish-brainstorm` | ✅ portado |
| `egm-draft` | `/goldfish-draft` | ✅ portado |
| `egm-resolve` | `/goldfish-resolve` | ✅ portado |
| `egm-drift-report` | `/goldfish-drift` | ✅ portado + prefiltrado determinista |
| `egm-review` | `/goldfish` | ✅ portado |
| `egm-review-loop` | `/goldfish-loop` | ♻️ adaptado (§ adaptaciones) |
| `egm-bootstrap` | `/goldfish-bootstrap` | ♻️ adaptado (§ adaptaciones) |

### `egm-review` vs `/goldfish`

Upstream `egm-review` (5 fases con split semántico FeatureRange/DetailedRange)
está cubierto por `/goldfish`. Diferencias que quedan:

* Upstream separa explícitamente `FeatureRange` (el qué/por qué) de
  `DetailedRange` (el cómo, bajo cabecera `## Detailed Implementation Plan`).
  Nuestro `/goldfish` nombra ambos rangos, pero no exige la cabecera como
  contrato de parseo.
* Upstream tiene `TEST.md` + `test_scenarios.yaml` por skill. Nosotros tenemos
  `test_verify.py` (del verificador), `acceptance.sh` (de la suite) y la red
  de dependencias que comprueba que los comandos nuevos citan las piezas de las
  que dependen, pero **ningún test del flujo de revisión por sí mismo**.

## Agentes: 10 upstream vs 11 nuestros

| Upstream | Ours | Nota |
|---|---|---|
| `zoom_out` | `goldfish-zoom-out` | ✅ |
| `comprehension` | `goldfish-comprehension` | ✅ |
| `design_critic` | `goldfish-design-critic` | ✅ |
| `structural` | `goldfish-structural` | ✅ |
| `style` | `goldfish-style` | ✅ |
| `codebase_details` | `goldfish-codebase-details` | ✅ |
| `implementation_readiness` | `goldfish-implementation-readiness` | ✅ |
| `inventive_catalyst` | `goldfish-inventive-catalyst` | ✅ |
| `synthesizer` | `goldfish-synthesizer` | ✅ |
| `bootstrap_orchestrator` | — | ➖ innecesario: no generamos contratos |
| — | `goldfish-skeptic` | ➕ extensión propia (refutación adversarial) |
| — | `goldfish-elephant` | ➕ extensión propia (el Elefante como agente) |

Los 8 lentes de revisión coinciden 1:1 con los nuestros.

## Formato: comandos vs skills

Upstream usa el formato de skills:

```
skills/<nombre>/SKILL.md            # la instrucción
skills/<nombre>/TEST.md              # cómo se prueba
skills/<nombre>/test_scenarios.yaml  # escenarios
skills/<nombre>/references/*.md      # plantillas y esquemas
skills/<nombre>/agents/openai.yaml   # adaptador de harness
```

Nosotros usamos comandos (`.md` con frontmatter `description`/`argument-hint`).
La diferencia tiene consecuencias:

* No somos instalables como plugin de Claude/Codex/Antigravity: upstream tiene
  `distributions/`, `adapters/opencode`, `.claude-plugin/`, `.codex-plugin/`.
* No hay escenarios de prueba ejecutables por skill, así que **no podemos
  afirmar que el flujo de revisión funciona igual que upstream**. Solo podemos
  afirmar que el texto coincide en las reglas que importan.

## Brechas que quedan abiertas

1. **Escenarios de prueba por comando.** Upstream trae `test_scenarios.yaml`
   como spec ejecutable. Portarlos es lo que convertiría "adaptado" en
   "verificado". Es el siguiente paso natural.
2. **Límites del scout.** Nuestro `codebase-details` no tiene los budgets de
   lectura ni el orden de ficheros de upstream (§ adaptaciones, contras 3).
3. **Formato distribuible.** Si se quiere salir de OpenCode, hace falta
   migrar a `SKILL.md` + `TEST.md` + `test_scenarios.yaml` y el adaptador de
   OpenCode (`adapters/opencode`).
4. **Cabecera `## Detailed Implementation Plan` como contrato.** Ahora es una
   convención leída por el LLM, no un marcador parseable.

Fuente: <https://github.com/google/elephant-goldfish-model> (árbol `main`,
consultado 2026-11-11).
