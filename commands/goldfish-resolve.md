---
description: Resolver los hallazgos de una revisión. Cada hallazgo se clasifica en CONTEST, ESCALATE, PROPOSE FIX o DECLINE, se aplican solo los aprobados por el operador y se re-verifica. Cierra el ciclo que EGM llama egm-resolve.
argument-hint: <hallazgos.md | consolidated_review_report.md>
subtask: false
---

# /goldfish-resolve — cerrar el ciclo

Toma los hallazgos de una revisión y los convierte en acciones. Corre en el
contexto del Elefante (quien escribió el documento), no en uno fresco.

## Entradas

- `TargetFile` — el documento revisado (si no viene, pregunta).
- `FindingsList` — el veredicto de la revisión. Prefiere `goldfish_verdict.md`
  (lo que escribe `/goldfish` en su Fase 11: hechos + supervivientes +
  refutados). Si no existe, acepta un informe de hallazgos suelto y lo dices.
- `InformeDeterminista` — `goldfish_verify_report.json`, si existe. Sin él no
  hay con qué contrastar (Paso 2): pídelo o dilo.

Si `FindingsList` no viene, pregunta la ruta. **Una** pregunta.

## Paso 1 — Clasificar cada hallazgo

Exactamente una categoría por hallazgo:

* **CONTEST** — la crítica es inexacta o se basa en un malentendido del código.
  Exige evidencia que el revisor pudiera leer: un fichero y un símbolo, o una
  decisión registrada en el documento.
* **ESCALATE** — la crítica es inexacta pero la evidencia está fuera de todo
  fichero que el revisor pudiera leer (una convención de equipo, una decisión
  verbal). Dilo. No lo arregles. Entrégaselo al usuario.
* **PROPOSE FIX** — la crítica es válida. Define el reemplazo textual exacto o el
  ajuste estructural.
* **DECLINE** — es un Nit. Regístralo, no lo arregles. (Puedes usar PROPOSE FIX
  para un Nit si el arreglo lo merece.)

## Las reglas del proyecto tienen peso

El repo puede declarar reglas en `goldfish.rules.json` (ver
`docs/REGLAS.md` en el repo de la herramienta). Cada una tiene un peso:
`blocking`, `major`, `nit`. **Un hallazgo que cita una regla no puede decidirse
por gusto:**

| Peso | Qué puede hacer el árbitro |
|---|---|
| `blocking` | **No puede DECLINE.** Solo PROPOSE FIX o ESCALATE. Y si ESCALATE, va al operador, no al olvido. |
| `major` | Discreción normal: PROPOSE FIX, CONTEST, ESCALATE o DECLINE. |
| `nit` | DECLINE es opción válida. |

`verify.py` ya mide las reglas con `check`: si un hallazgo contradice una fila
`rules.<id>`, el hallazgo está mal y se contesta con la fila.

Una regla `blocking` que el operador quiera ignorar **no se silencia en el
árbitro**: se marca como decisión aceptada del operador, con la razón, en el
informe. Silenciarla sería quitarle el peso.

## Reglas de clasificación (no negociables)

* **Una contestación debe ser comprobable.** "Era intencional" no es evidencia. Si
  no puedes citar evidencia que el revisor pudiera leer, usa ESCALATE o PROPOSE
  FIX.
* **Si el hallazgo no trae ubicación, no lo contestes por falta de evidencia.**
  Un hallazgo sin ámbito (`file:line` o sección) se resuelve con PROPOSE FIX o
  ESCALATE, nunca con un CONTEST al que tendrías que inventar la prueba. Si el
  hallazgo no cita ubicación, **búscala tú** en el documento: el ámbito es
  localizable.
* **No añadas contexto para complacer a un revisor.** Añádelo cuando un lector
  humano lo necesite. Si solo lo necesita un subagente de contexto cero, usa
  ESCALATE.
* **No contests un hueco de comprensión.** Si un lector fresco no siguió el
  documento, el documento le falta contexto.
* **No cambies una severidad.** Si crees que un Blocker es un Nit, contéstalo con
  la razón.
* **Tú escribiste el documento.** Que quieras contestar no es prueba de que el
  revisor se equivoque.

## Paso 2 — Comprueba contra la máquina

Antes de proponer nada, compara los hallazgos con las filas `FALSE`/`VERIFIED`
de `goldfish_verify_report.json`. Un hallazgo que las contradice está mal: se
contesta con la fila como prueba.

Si el informe determinista no existe, **no lo inventes**: clasifica con la
evidencia que tengas y anota en el informe que el contraste con la máquina no se
pudo hacer.

## Compuerta de aprobación

**Si este comando se invoca en solitario** (no desde `/goldfish-loop`), no
aplices nada sin que el operador lo apruebe. Muestra la lista de `PROPOSE FIX`
propuestos y para:

- 0: `Aplicar todas las correcciones` (en la voz al operador, con qué cambia
  cada una en una línea)
- 1: `Revisarlas una a una`
- 2: `No aplicar nada; solo el informe`
- 3: `Revisar aparte los que necesitan decisión tuya`

Las opciones van en la voz al operador (`~/.config/opencode/goldfish/voz-operador.md`):
la consecuencia primero, el término interno fuera.

Tras la respuesta, **cede el turno con cero herramientas**. El informe del
Paso 4 se escribe después de aplicar, no antes.

Si vienes de `/goldfish-loop`, su compuerta de aprobación por ronda ya cubre
esto: no la repitas.

## Paso 3 — Aplicar, uno a uno, verificando

Por cada `PROPOSE FIX` aprobado:

1. Aplica el cambio.
2. **Vuelve a verificar inmediatamente**:
   `python3 ~/.config/opencode/goldfish/verify.py "$TargetFile" --json goldfish_verify_report.json`
3. **Regla del contador**: el número de `FALSE` **no debe subir**. Si el
   arreglo atacaba una fila `FALSE` concreta, además **debe bajar**. Un
   `PROPOSE FIX` sobre un hueco de comprensión o una crítica de diseño no toca
   ninguna fila `FALSE`: para esos, lo que se verifica es que el contador no
   sube y que el texto sigue siendo coherente.
4. Nunca acumules estado roto: un arreglo que **haga subir** el contador se
   revierte antes de seguir.

## Paso 4 — Informe

Escribe `goldfish_review_report.md`. **Guarda el razonamiento**: una categoría
sin justificación es una opinión con sello.
```markdown
# Resolución de hallazgos

**Documento:** `[ruta]`  · **Revisión:** `[goldfish_verdict.md]`

## Escalados primero
(los ESCALATE van aquí arriba: necesitan conocimiento humano, no solo permiso)

| # | Hallazgo | Por qué no se puede decidir con lo que hay en el repo |
|---|---|---|

## Tabla de resolución
| # | Severidad | Categoría | Ámbito | Evidencia | Justificación | Edición propuesta | Estado |
|---|---|---|---|---|---|---|---|
| 1 | 🟡 Major | PROPOSE FIX | §Riesgos | crates/x.rs:120 | el doc afirma X, el código hace Y | reemplazar «X» por «Y» | aplicado |
| 2 | 🔴 Blocker | CONTEST | §Rango | crates/x.rs:12 | la tabla real es Z, el doc dice W | — | rechazado por el autor |
| 3 | 🟢 Nit | DECLINE | §Tono | — | es una manía de estilo | — | registrado |
| 4 | 🟡 Major | ESCALATE | §Proceso | fuera del repo | depende de una convención verbal | — | pendiente de decisión humana |

Cierra con el delta: `FALSE: N → M` y el número de cambios aplicados.
```

Columnas obligatorias: **Justificación** (por qué esa categoría) y **Edición
propuesta** (el reemplazo textual exacto). Sin las dos, la decisión no es
auditable por nadie que no estuviera en la sesión.

## Paso 5 — Alimentar el diario (aprendizaje)

Por cada hallazgo resuelto, **una línea JSON** en `.goldfish/journal.jsonl` (se
crea si no existe). Es la materia prima del aprendizaje: sin diario no hay
memoria de uso.

```json
{"ts":"2026-11-11","doc":"docs/designs/webhooks.md","patron":"<el hallazgo normalizado, sin el detalle puntual>","severidad":"major","categoria":"PROPOSE FIX","estado":"aplicado"}
```

* `patron` = el hallazgo **normalizado**: qué se discute, no el dato de esta vez.
  «doc afirma migraciones sin aplicar» no «migraciones 014–018 sin aplicar»: de
  lo específico a lo general, para que el conteo agregue.
* `categoria` = CONTEST · ESCALATE · PROPOSE FIX · DECLINE.
* `estado` = aplicado · rechazado · registrado · escalado.

## Paso 6 — Promover lo que se repite

Antes de cerrar, mira `.goldfish/learned.json` (regenera con
`python3 ~/.config/opencode/goldfish/verify.py --learn`):

| Señal | Qué hace |
|---|---|
| Un patrón con **≥3 aplicaciones** | Proponerlo como **regla declarada** en `goldfish.rules.json`, con peso. Lo que se arregla tres veces era una regla sin escribir. |
| Un patrón con **≥2 contestaciones** | Ya está **decidido**: va a `asentados`. Las revisiones futuras no lo vuelven a litigar. |
| Un patrón **≥3 veces registrado y nunca arreglado** | Es **ruido**: proponer dejar de despachar lentes sobre ese tema, o declararlo trade-off aceptado en el documento. |

Las promociones las aprueba el operador. Una línea en el informe con lo que se
promovió, lo que se asentó y lo que se retira; si no hay nada que promover, dilo
en una línea. No inventes reglas desde un solo caso: el umbral existe para eso.

Columnas obligatorias: **Justificación** (por qué esa categoría) y **Edición
propuesta** (el reemplazo textual exacto). Sin las dos, la decisión no es
auditable por nadie que no estuviera en la sesión.

## Prohibiciones

Sin lisonja. Sin disculpas. Sin "(Recomendado)". Crítica primero. Un artefacto por
entrega. Ni vocabulario interno sin traducir en mensajes al operador: esa voz
la fija `~/.config/opencode/goldfish/voz-operador.md`.
