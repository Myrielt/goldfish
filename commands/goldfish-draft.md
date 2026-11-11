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
4. **Sin resúmenes** de cierre: ni "resumen del trabajo" ni checklist de reglas.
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

## Problema y objetivo          ← FeatureRange empieza aquí
(frase que se pueda pegar en un ticket)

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

## Paso 3 — Pausar por secciones

Tras cada sección, para y pregunta:

- 0: `Sección correcta, seguir con la siguiente`
- 1: `Corregir esta sección`
- 2: `Pausar aquí`

No acumules secciones sin feedback. Un borrador de 6 secciones escrito de golpe es
un prompt disfrazado de especificación.

## Paso 4 — Entregar y ceder el turno

Escribe el fichero, di solo la ruta, y sugiere:

```
/goldfish docs/designs/<tema>.md
```

Nada de volcar el borrador en el chat. Nada de lisonja.
