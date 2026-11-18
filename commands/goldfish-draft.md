---
description: Redactar una especificación desde el código y los documentos reales, pausando tras cada sección para feedback del operador. Es la mitad Elefante del patrón; produce docs/designs/<tema>.md listo para pasar por /goldfish.
argument-hint: <tema o brief>
subtask: false
---

# /goldfish-draft — el Elefante redacta

Convierte un tema o un brief en una especificación. Redacta **desde el repo**, no
desde la conversación.

## Reglas

1. **Solo diseño**: no escribas ficheros de implementación. Código de ejemplo,
   solo en bloques markdown o en un `mktemp -d` fuera del árbol.
2. **Compuertas de consenso**: confirma con el usuario en cada transición. No
   guardes ni avances sin su "adelante".
3. **UNA pregunta a la vez.**
4. **Sin resúmenes de vanidad**: ni "resumen del trabajo" ni checklist de
   reglas. La entrega al operador es otra cosa: cumple
   `~/.config/opencode/goldfish/voz-operador.md` (qué pasó, qué se decide, qué sigue).
5. **Auditoría de contradicción**: si lo que pide el usuario contradice lo
   acordado, **no toques ficheros**. Señálalo en texto y pide resolución.

## Paso 1 — Leer la realidad

Antes de escribir una línea: lee el código, las migraciones y los documentos que
el tema toque. La especificación nace de lo que hay, no de lo que se recuerda.

Pregunta (una): ¿el tema entero, o un rango/acotación concreta?

## Paso 2 — Estructura del documento

Produce `docs/designs/<tema>.md` con los dos rangos semánticos ya separados:

```markdown
# <Tema>

## Norte                        ← FeatureRange empieza aquí
(problema, objetivo e invariantes: si se pierden, el documento dejó de ser este)

## Alternativas consideradas
(al menos una real, y por qué se descartó)

## Diseño
(interfaces, flujo de datos, componentes; sin código de implementación)

## Riesgos y límites
(qué NO cubre el diseño, dicho)

## Requisitos
(concretos y verificables)

## Detailed Implementation Plan ← DetailedRange empieza aquí
### Fase 1 — <nombre>
- criterio de aceptación: <condición comprobable>
- dependencias: <orden cuando importa>
### Fase 2 …
```

**Regla de altitude**: en `FeatureRange` prohibido el detalle de implementación
(variables, helpers menores, pseudocódigo). Eso vive en `DetailedRange`.

**Contrato con las manos**: este fichero es el `TargetDesign` que exigirá
`/hands` (puerta `diseño`, `~/.config/opencode/scripts/hands-run.py`): sección Norte (o
`## Problema y objetivo`, alias aceptado por la puerta) más
`## Detailed Implementation Plan`, escrito en `docs/designs/` de este repo. Un
diseño fuera del árbol o sin esas secciones no tiene puerta de entrada, y las
manos lo rechazarán aunque el cerebro lo haya aprobado.

## Paso 3 — Pausar por secciones

Tras cada sección, para y pregunta en la voz al operador: primero, en 2-3
líneas, qué quedó escrito y para qué sirve; después la decisión, con la
consecuencia de cada opción:

- 0: `Seguir con la siguiente` (descripción: qué sección viene y qué cierra)
- 1: `Corregir esta sección`
- 2: `Pausar aquí` (descripción: dónde queda el borrador y cómo se retoma)

No acumules secciones sin feedback. Un borrador de 6 secciones escrito de golpe es
un prompt disfrazado de especificación.

## Paso 4 — Entregar y ceder el turno

Escribe el fichero y entrega en la voz al operador
(`~/.config/opencode/goldfish/voz-operador.md`): qué es el documento y qué toca después;
con la ruta y el comando sugerido:

```
/goldfish docs/designs/<tema>.md
```

Nada de volcar el borrador en el chat. Nada de lisonja.
