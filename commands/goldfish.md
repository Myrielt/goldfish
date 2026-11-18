---
description: Revisar un documento con el patrón Elefante/Pez en 5 fases, precedido de verificación determinista y cerrado por contrainterrogatorio adversarial. Más riguroso que EGM puro porque lo comprobable lo mide una máquina y lo opinable se somete a refutación.
argument-hint: <ruta-del-documento> [--preset interactive|full|feature|implementation]
agent: goldfish-synthesizer
subtask: true
---

# /goldfish — revisión de documentos en 5 fases

Portado fiel del protocolo Goldfish de EGM (Elephant-Goldfish Model, Apache-2.0),
con dos extensiones propias marcadas como **[+]**:

- **Fase 0 — verificación determinista** `[+]`: lo comprobable se mide con el
  `verify.py` del port (`~/.config/opencode/goldfish/verify.py`), no se opina.
  Sus filas `FALSE` son hechos.
- **Fase 10 — contrainterrogatorio** `[+]`: los hallazgos consolidados pasan por
  un revisor cuya única misión es derribarlos. EGM no tiene esta pasada.

---

## Voz al operador

Todo texto que el operador pueda leer —compuertas, preguntas, entregas, avisos—
cumple `~/.config/opencode/goldfish/voz-operador.md` (fuente única): castellano llano,
autosuficiente, decisión con consecuencia. Este comando no reescribe esa voz:
solo dice cuándo se emite.

---

## Entradas

- **`TargetFile`**: ruta del documento. Si falta, pídela en texto plano (una
  pregunta, no una lista) y termina el turno.
- **`GoldfishContext`** (opcional): lista de lectura para establecer la línea base.
  Si se omite, solo tendrá los ficheros enlazados del paso 1.3.
- **`Preset`** (opcional): `interactive` · `full` · `feature` · `implementation`.
  Si se omite, se pregunta (**una** pregunta, selección única).

---

## Paso 1 — Intake

1. Si no hay `TargetFile`, pídelo en chat y termina el turno.
2. Si no hay `GoldfishContext`, explica que es opcional y pregunta si quiere
   añadir ficheros de contexto.
3. **Ficheros enlazados** (ejecutar después, justo antes de la primera fase que
   use contexto): lee `TargetFile`, ignora enlaces ancla (`#...`), quita el
   fragmento, resuelve cada enlace relativo contra la carpeta del documento y
   añade los que caigan dentro del árbol del proyecto. Los que caigan fuera o sean
   URL: lístalos en texto y pregunta cuáles incluir.

## Paso 2 — Split semántico

Divide el documento en dos rangos:

```
FeatureRange  = 1 .. (L-1)     la especificación: qué y por qué
DetailedRange = L .. End       el plan detallado: cómo
```

con `L` = línea de la cabecera `## Detailed Implementation Plan` (o sinónimos:
`## Implementation Plan`, `## Work Breakdown`, `## Implementation Steps`).

- Cabecera encontrada sin ambigüedad → confirma en una línea y sigue.
- Varias candidatas o estructura no estándar → pregunta (opción 0 = la línea más
  probable, opción 1 = rango manual).
- Sin plan de implementación → `FeatureRange = 1..End`, `DetailedRange = N/A`.

La pregunta, si hace falta, se redacta en la voz al operador: qué cambia en la
revisión si eliges cada opción. «Línea» y «rango» no son términos que el
operador tenga que entender.

## Fase 0 — Verificación determinista `[+]`

```bash
python3 ~/.config/opencode/goldfish/verify.py "$TargetFile" --json goldfish_verify_report.json
```

(Si el port vive en otra ruta, usa esa. Una copia local `.goldfish/verify.py`
solo si el proyecto la instaló a propósito, y dilo: una copia local divergida ya
costó un chequeo nuevo que no llegó al resto de los proyectos.)

**El informe va a un fichero, no a `/tmp`.** Es la entrada que necesitará
`/goldfish-resolve` en otra sesión: si el JSON muere con la sesión, el paso 2
del resolver no tiene con qué contrastar.

Clasifica cada afirmación del documento: `FALSE`, `STALE`, `VERIFIED`,
`UNVERIFIABLE`.

**Regla del reparto**: `FALSE`/`STALE`/`VERIFIED` son hechos medidos contra el
repo y la base de datos. **No se reabren ni se repiten** en las fases siguientes.
Pásales a los revisores solo las `UNVERIFIABLE`. Si un revisor discute una fila
`FALSE`, está equivocado.

**Reglas del proyecto**: si `verify.py` emitió filas `rules.<id>`, son reglas que
el repo declara con peso (`blocking`, `major`, `nit`). Una fila `rules.<id>` con
veredicto `FALSE` es un hecho medido, igual que el resto. Las reglas **sin**
`check` (las de criterio) no las mide la máquina: pásalas a los revisores como
criterio, junto a su peso, y que las apliquen.

**Aprendizaje**: si existe `.goldfish/learned.json`, pásale al sintetizador (y
este a cada lente) los `asentados` —lo que ya se decidió con prueba— para que
**no se vuelva a litigar**, y los `ruidosos` como temas a no repetir. Un revisor
que reabre lo ya asentado está gastando tokens en el pasado. Regenera el
destilado con `python3 ~/.config/opencode/goldfish/verify.py --learn`.

## Paso 3 — Selección de preset (si no vino dado)

Una pregunta, selección única, opción 0 = acción principal, **sin** prefijo
"(Recomendado)":

- `interactive` — las 5 fases con compuerta entre cada una
- `full` — las 5 fases seguidas, informe consolidado
- `feature` — fases 5-8, se detiene antes de la 9
- `implementation` — solo la fase 9 sobre `DetailedRange`

Las opciones se redactan en la voz al operador: qué pasa si eliges cada una;
el nombre del preset, entre paréntesis al final, solo como confirmación.

## Paso 4 — Pipeline

| Fase | Revisores | Rango | Artefacto |
|---|---|---|---|
| 5 — Zoom Out inicial | `goldfish-zoom-out`, `goldfish-inventive-catalyst` | fichero completo | `zoom_out_report.md` |
| 6 — Test de comprensión | `goldfish-comprehension` (**directo**, no vía sintetizador) | ambos rangos | `comprehension_report.md` |
| 7 — Crítica | `goldfish-design-critic`, `goldfish-structural`, `goldfish-style` | `FeatureRange` | `critic_report.md` |
| 8 — Zoom Out intermedio | `goldfish-zoom-out` | fichero completo | `intermediate_zoom_out_report.md` |
| 9 — Disposición | `goldfish-implementation-readiness`, `goldfish-codebase-details`, `goldfish-style` | `DetailedRange` | `implementation_readiness_report.md` |

Normas de despacho:

- Un revisor caduca, falla o no devuelve informe → reinténtalo **una vez**. Si
  vuelve a fallar, estado `not run`. Nunca lo cuentes como "revisó y no encontró
  nada".
- Fase 6 **sin sintetizador**: su parafraseo debe llegar íntegro al autor.
- Escribe cada informe a fichero y notifica la ruta **más la traducción al
  operador** (`~/.config/opencode/goldfish/voz-operador.md`: qué se encontró y qué
  decisión toca). Nada de volcados al chat.

## Paso 5 — Consolidación

El `goldfish-synthesizer` reúne las 5 fases, deduplica por (lente, ámbito, idea),
agrupa por 🔴 Blocker / 🟡 Major / 🟢 Nit y construye la **matriz de trazabilidad**
hallazgo → acción consolidada. Escribe `consolidated_review_report.md`.

## Fase 10 — Contrainterrogatorio `[+]`

Despacha `goldfish-skeptic` con **los hallazgos consolidados y nada más** (ni el
documento original ni la conversación). Debe derribar cada uno.

Solo los **supervivientes** forman el veredicto final. Los refutados se listan
aparte con su razón, para que se vea qué se descartó y por qué.

## Fase 11 — Escribir el veredicto `[+]`

**El veredicto va a un fichero.** Sin esto, los supervivientes —la entrada de
`/goldfish-resolve`— viven solo en el chat y se pierden al cerrar la sesión.

Escribe `goldfish_verdict.md`:

```markdown
# Veredicto

**Documento:** `[ruta]`  · **Rango:** `[FeatureRange / DetailedRange]`

## Hechos medidos (no se reabren)
| Veredicto | Afirmación | Realidad | Evidencia |
|---|---|---|---|

## Supervivientes (para /goldfish-resolve)
| # | Severidad | Ámbito | Discrepancia | Fundamento |
|---|---|---|---|---|

## Refutados por el contrainterrogatorio
| Hallazgo | Por qué cayó |
|---|---|
```

Ordena los supervivientes por severidad y **numéralos**: ese número es el
identificador estable del hallazgo para el resolver.

Luego entrega en la voz al operador (`~/.config/opencode/goldfish/voz-operador.md`): qué
salió, en cristiano; la ruta del veredicto; y el siguiente paso —`/goldfish-resolve
goldfish_verdict.md`— sugerido.

---

## Compuertas entre fases

Comprueba al final de cada fase, **una** pregunta, selección única:

- Fases 5, 6, 8 → 0: `Pasar a la fase N+1 (nombre)` · 1: `Actualizaré el doc
  antes` · 2: `Pausar revisión`
- Fases 7, 9 → 0: `Pasar a la fase N+1` · 1: `Resolver hallazgos con el agente`
  · 2: `Actualizaré el doc manualmente` · 3: `Pausar revisión`

Cada opción se redacta en la voz al operador: la consecuencia primero; el
nombre interno de la fase, entre paréntesis y al final.

## Tope de convergencia

Como máximo **1 re-auditoría** por fase. Si se pide otra tras re-auditar,
declara los hallazgos residuales como trade-offs aceptados, fija la opción 0 y
avanza.

**Este tope es de una pasada.** Si lo que quieres es afinar el documento hasta
que converja (varias rondas de revisión con correcciones aplicadas entre
medias), usa `/goldfish-loop`: es el mismo protocolo con el ciclo de rondas, la
memoria de hallazgos ya resueltos y la regla de convergencia de dos rondas
limpias. No lo mezcles: esta pasada es el paso 1 de un eventual loop, no su
reemplazo.

## Auditar la documentación de un árbol

Si lo que te piden es "revisa la documentación de este árbol" y no "revisa este
documento", usa `/goldfish-bootstrap`: audita qué directorios carecen de
documentación y qué README mienten, en vez de revisar un fichero suelto.

## Formato del veredicto final

En este orden, y nada más:

1. **Refutados por la máquina** (`FALSE`) — hechos medidos, con la cifra.
2. **Desactualizado** (`STALE`).
3. **Supervivientes del contrainterrogatorio** — lo que de verdad importa.
4. **Refutados por el escéptico** — con la razón, para que se vea el descarte.

**No apliques nada**: que el operador decida si se corrige el documento o el
código. Ese juicio es humano por diseño.

La entrega de esto al operador va traducida (`~/.config/opencode/goldfish/voz-operador.md`):
los conteos y las categorías viven en el artefacto, el chat lleva la traducción.

## Prohibiciones

Nada de lisonja (*brillante, genial, correcto, perfecto, excelente*). Ni
adverbios decorativos. Ni disculpas. Crítica primero. Un artefacto por entrega,
nunca un volcado en el chat. Ni vocabulario interno sin traducir ni estado del
arnés en mensajes al operador: esa voz la fija
`~/.config/opencode/goldfish/voz-operador.md`.
