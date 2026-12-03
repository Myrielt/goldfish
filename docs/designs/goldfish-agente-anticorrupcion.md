# Agente anticorrupción: el Norte del ciclo y su peso de deriva

## Problema y objetivo

**Problema, en una frase:** nadie sostiene la intención del documento a través de
las rondas, así que los cambios que la mueven entran por la misma puerta que las
correcciones de coma y se aplican sin que nadie los distinga.

**Objetivo:** que cada ronda declare cuánto se alejó el documento de su
intención original, en un número auditable, y que cruzar el umbral dispare una
decisión del operador en vez de una discusión sobre adjetivos.

**Evidencia** (ciclo anterior, `docs/archive/2026-11-12-run-anterior/estado-goldfish/loop_state.json`):

- El ciclo cerró **«tope alcanzado sin converger»** (`:264`) con 91 cambios
  aplicados en 4 rondas (41 + 20 + 17 + 13).
- La **ronda 4 refutó un hecho que introdujo la ronda 3** (`:260`): «no hay filas
  de ancho 6» era falso; hay 16. Una ronda degradó el documento y la siguiente
  lo reparó, sin que nadie lo notara como defecto.
- Una decisión de producto quedó **escalada y olvidada**: ronda 1 «1 escalado
  (justificación de la Fase 5, decisión del operador)» (`:196`); ronda 2 «Fase 5
  en suspenso»; ronda 3 «Fase 5 con entregable medible».
- `hallazgos_settled: []` **vacío** (`:33`): la puerta de redundancia no asentó
  nada, con 42 eventos y 23 contestados en `learned.json`. Memoria sin consumidor.

**Alcance:** la capa de intención del protocolo —sección Norte, peso de deriva,
rol del Elefante, agente de desempate y las reglas que lo vuelven exigible. **No
se tocan** el juicio de las lentes ni la mecánica interna del loop.

**Fuera de alcance:** cambiar qué buscan las lentes; reducir su número; la
política de anclado universal a `file:line`; emitir informes como parche.

## Heilmeier

| # | Pregunta | Respuesta |
|---|---|---|
| 1 | ¿Qué intentas hacer? | Sostener la intención del documento a través de las rondas y medir su deriva. |
| 2 | ¿Cómo se hace hoy y sus límites? | El Elefante redacta y las lentes corrigen. Ninguna tiene historia: una lente que ve «Fase 5 en suspenso» no sabe que la Fase 5 era la razón de ser. Límite medido: los cuatro puntos de Evidencia. |
| 3 | ¿Qué es lo nuevo y por qué debería funcionar? | Norte declarado + peso de deriva contado por invariantes violadas + umbral que dispara la redefinición. Funciona porque una invariante se nombra y se verifica; una apreciación no. |
| 4 | ¿A quién le importa? | Al operador, que es el dueño del Norte y hoy se entera de la deriva cuando el documento ya cambió. Al Elefante, que itera a ciegas. |
| 5 | ¿Riesgos y tratamiento? | Cuatro, con tratamiento, en §Riesgos. |
| 6 | ¿Cuánto cuesta y tarda? | Camino feliz: 0 agentes nuevos, ~200 palabras por ciclo. Con desempate: ~50k tokens por ciclo. Implementado en esta sesión; la instrumentación de `loop_state.json` queda pendiente. |
| 7 | ¿Cómo sabrás que funcionó? | En el próximo ciclo, `historial[].peso_norte` existe por ronda, ninguna decisión de producto queda escalada sin registro, y el cierre no dice «sin converger» con el Norte en silencio. |
| 8 | ¿Qué harás si falla? | Si el peso siempre da 0, la métrica no detecta nada: las invariantes las declara el operador. Si estorba y frena correcciones legítimas, el umbral baja a 0 —es decir, se retira. |

## Cómo se mide el peso

**Unidad: invariantes violadas, no apreciación.** El Norte declara 2–3
invariantes —las que, si se pierden, el documento dejó de ser este—. Al cierre
de cada ronda se cuentan las que los cambios aplicados dejan incumplidas.

- **0** → íntegro. El documento sigue en el Norte.
- **1** → en el umbral. El ciclo **para** y el operador decide: re-escribir el
  Norte (queda registrado con fecha) o revertir el cambio.
- **2 o más**, o el documento contradicho por su propio Norte → fuera del Norte:
  se re-escribe con el operador o se cierra el ciclo.

**Dos reglas que hacen el número auditable:**

1. **Cada invariante violada se nombra**, con el cambio y la ronda que la
   rompieron. Un peso sin nombres es un número decorativo, y un número
   decorativo es peor que la palabra: parece medición y no lo es.
2. **El umbral dispara la redefinición, no la ejecuta.** Re-escribe el Norte el
   operador, no el protocolo.

**Desempate:** cuando el peso declarado es ≥ 1, o cuando van tres rondas seguidas
con peso ≥ 1, corre `goldfish-anticorrupcion` —read-only, 15 pasos— que puede
**refutar el peso** nombrando las invariantes que sí se cumplen. Corre solo
entonces: una corrida de oficio es deriva del protocolo.

**Por qué invariantes y no un 1–10 de alejamiento:** un score sin unidad es
auto-calificación vestida de dato. Este repo ya midió ese patrón: el «2 de 3»
del brief del ciclo anterior era «conteo blando, no prueba dura»
(`concepts_brief-goldfish-model.md:15`).

## Alternativas consideradas

**1. Una lente más en el enjambre.** Descartada: cada lente es sin estado a
propósito, una más ve el mismo documento actual y tampoco tiene la intención.
Añade ~50k tokens por sesión (system prompt ~39k, `loop_state.json:263`) y
empeora lo ya medido: lentes que alcanzan su tope de pasos con informe parcial
(`:194`).

**2. Rol en el Elefante sin artefacto ni umbral** (autocertificación verbal).
Descartada: sesgo estructural —invirtió cuatro rondas en el documento— y sin
traza, que es el fallo que ya midió `hallazgos_settled: []` vacío.

**3. Verificador externo permanente.** Degradada a desempate: aísla el conflicto
de interés pero pierde la memoria de conversación, no detecta contradicción
factual entre rondas y cuesta ~50k por ciclo.

**4. Apreciación textual** (íntegro / mutado / perdido). Descartada por el
operador el 2026-11-12: «no indica nada». Un peso dice cuánto, y el umbral dice
qué hacer.

**5. Score 1–10 de alejamiento.** Descartada: sin unidad de medida, cada Elefante
inventaría su escala y los números no serían comparables entre ciclos. Viola la
Regla de Decisión Cero: dos lectores, dos números, ambos defendibles.

**La elegida combina 2 y 3:** el Elefante sostiene y declara el peso porque es
el único con memoria de conversación y el único que puede escalar con `question`
(`goldfish-elephant.md:20`); el agente externo corre solo a refutar, que es
donde el conflicto de interés es inaceptable.

## Implementación (hecho en esta sesión)

| Fichero | Cambio |
|---|---|
| `.opencode/agents/goldfish-elephant.md` | Regla 6 **Portero del Norte**: sección Norte en el `FeatureRange`, peso por invariante, umbral en 1, persistencia, contradicción entre rondas |
| `.opencode/agents/goldfish-anticorrupcion.md` | **Nuevo.** Desempate read-only, 15 pasos, corre solo con peso ≥ 1 o tres rondas seguidas |
| `.opencode/goldfish/plantilla-hallazgo.md` | Regla de higiene: romper una invariante del Norte se declara con su peso; hacerlo en silencio es defecto del ciclo |
| `.goldfish/rules.universales.json` | Regla `norte-intacto`, peso blocking |
| `.goldfish/verify.py` | `check_norte`: exige `norte.invariantes`, `norte.peso`, `norte.umbral` y `peso_norte` por ronda |
| `.goldfish/test_verify.py` | 7 tests del check + 4 alineados que estaban en rojo |
| `AGENTS.md` | El agente entra en la lista del protocolo |

## Fases y criterio de aceptación

**F1 · Contrato y reglas** — hecho. Criterio: `python3 .goldfish/verify.py AGENTS.md`
sigue en verde y `norte-intacto` queda cargada entre las reglas universales.

**F2 · Rol del Elefante** — hecho. Criterio: la regla 6 declara peso, umbral y
persistencia; el `FeatureRange` abre con `## Norte`.

**F3 · Agente de desempate** — hecho. Criterio: no corre de oficio y su salida
refuta o confirma el peso, no el documento.

**F4 · Instrumentación** — hecho. Se añadió a `loop_state.json` los campos
`norte.invariantes`, `norte.peso`, `norte.umbral` y `historial[].peso_norte`, y el
check `norte.*` en `verify.py` que los exige cuando hay ciclo abierto. Criterio:
cumplido —`python3 .goldfish/verify.py AGENTS.md` sigue en verde y los 43 tests
de `test_verify.py` pasan. Sin ciclo abierto el check no dispara: el silencio no
es defecto.

**F5 · Medición** — tras dos ciclos reales con F4. Criterio: el peso discriminó
—hubo alguna ronda con ≥ 1— y ninguna decisión de producto quedó escalada sin
registro.

## Hallazgo encontrado al implementar F4

Los tests de `test_verify.py` venían **en rojo por un renombrado**: buscaban las
reglas universales `fuente-unica`, `sin-lisonja` y `medir-antes-de-opinar`, ids
que `rules.universales.json` ya no tiene (`contrato-hallazgo-unico`,
`cifras-del-protocolo-frescadas`, `revisor-fallido-no-es-cero`,
`fichero-fantasma`). 4 de `TestRuleWeights` fallaban antes de tocar nada: la red
de seguridad del verificador estaba ciega para las reglas de peso. Se alinearon
los ids al fichero real, que es el que `load_universal_rules()` lee. Queda
anotado porque el mismo patrón —fichero renombrado, tests y documentos citando
el nombre viejo— es el que el brief del ciclo anterior midió como deriva.

## Riesgos y límites

- **Guardián del statu quo.** Si la intención original era mala, el protocolo
  puede impedir que el loop la arregle. Tratamiento: el umbral **re-escribe** el
  Norte, no lo defiende; una mutación con razón sobrevive y queda registrada. Lo
  prohibido es la muda.
- **Peso decorativo.** Si las invariantes son vagas («el documento debe ser
  bueno»), el número no significa nada. Tratamiento: cada invariante se nombra
  con el cambio que la rompe; sin nombre, el peso no se emite.
- **Burocracia.** Contar invariantes cada ronda cuesta turno. Tratamiento: son
  2–3 invariantes contra `fixes_aplicados`, que ya está estructurado
  (`loop_state.json:34-175`); no es una revisión nueva.
- **Límite dicho:** el peso mide alejamiento de una intención *declarada*. Si el
  Norte declarado ya era incorrecto —el documento descubrió un hecho que cambia
  el problema—, el peso dirá «fuera del Norte» cuando lo correcto sea
  re-escribirlo. El umbral existe justamente para forzar esa conversación, no
  para ganarla.
- **Deuda de versión:** `.opencode/goldfish/`, `.goldfish/` y `docs/designs/`
  están sin trackear (`git status`: `??`). Este diseño y el contrato que edita
  no sobreviven a un clone. Es el mismo B4 del brief del ciclo anterior, todavía
  abierto.

## Cómo sabrás que funcionó, y qué harás si falla

Funcionó si el próximo ciclo declara peso por ronda y el cierre no dice «sin
converger» con el Norte en silencio. Si el peso siempre da 0, la métrica no
detecta nada y las invariantes pasan a declararlas el operador al abrir el ciclo.
Si estorba y frena correcciones legítimas, el umbral baja a 0: se retira.

## Dónde vive cada pieza (unificado el 2026-11-12)

Las herramientas del port son **globales**: `~/.config/opencode/goldfish/`
(`verify.py`, `test_verify.py`, `rules.universales.json`, `standards/`,
`acceptance.sh`). El repo no guarda copia. `.goldfish/` queda solo para estado
—`loop_state.json` del ciclo en curso, `journal.jsonl`, `learned.json` y los
`run-*/` de trabajo—, y las reglas del proyecto siguen en `goldfish.rules.json`
de la raíz, que son legítimamente locales.

**Lo que medía la duplicación, y por qué se acabó:** `acceptance.sh` tenía el
mismo md5 en global y local, y `/goldfish-verify` buscaba la copia local primero
(paso 1). Con eso, el `check_norte` de F4 se aplicó **solo** a la copia local:
0 coincidencias en el global, 2 en el local. Esta máquina llegó a tener dos
versiones del mismo verificador (39.637 B local contra 36.790 B global) sin que
nada lo dijera, y otros proyectos con el port se quedaron sin el chequeo nuevo.

**Cómo se cerró:** respaldo en `/tmp/gf_backup_global`, sincronización
local → global (comprobado antes que el global no tenía una sola línea que el
local no tuviera), 43 tests del port en verde desde el global, borrado de las
cinco herramientas del repo con respaldo en `/tmp/gf_backup_local`, y
redirigidas al global las 7 rutas que los comandos tenían fijas a
`.goldfish/verify.py` (`goldfish.md`, `goldfish-loop.md`, `goldfish-drift.md`,
`goldfish-resolve.md`). El paso 1 de `/goldfish-verify` ahora manda el global
primero y avisa si el proyecto instaló una copia a propósito.

**Deuda que sigue:** la plantilla del hallazgo, `journal.jsonl` y `learned.json`
viven en `.opencode/goldfish/` y siguen sin trackear, así que el contrato y la
memoria de patrones tampoco sobreviven a un clone.
