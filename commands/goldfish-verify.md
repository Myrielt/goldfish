---
description: Comprobar si un documento dice la verdad. Mide sus afirmaciones contra el repo y la base de datos: cuáles son falsas, cuáles están viejas y cuáles están verificadas. Sin terminal, sin modelo, sin gastar tokens.
argument-hint: <documento> | --dir <directorio>
subtask: false
---

# /goldfish-verify — ¿esto dice la verdad?

Comprobación **determinista**: el documento se contrasta contra el árbol de
ficheros, los tests, las migraciones, las variables de entorno y la base de
datos. No hay modelo de lenguaje en esta pasada: solo medidas. Corre en
segundos y no gasta tokens.

No arregla nada. No opina. Solo dice qué es falso, qué está viejo y qué está
verificado.

## Paso 1 — Localizar el verificador

El verificador es **del port, no del proyecto**. Úsalo en este orden:

1. El `verify.py` global del port: el directorio `goldfish/` hermano del
   directorio donde vive este comando. Si no está, dilo: el port está mal
   instalado.
2. `<raíz-del-repo>/.goldfish/verify.py` — **solo si el proyecto instaló una
   copia a propósito**. Si existe, dilo en una línea: una copia local puede
   divergir del global en silencio, y esa divergencia ya costó un chequeo nuevo
   que no llegó al resto de los proyectos.

Si no hay ninguno, dilo y para: sin verificador no hay medición.

## Paso 2 — Ejecutar

```bash
python3 <verify.py> <documento> --json <directorio-de-trabajo>/goldfish_verify_report.json
```

Si el argumento es un **directorio**, usa el modo lote:

```bash
python3 <verify.py> --dir <directorio> --json <directorio-de-trabajo>/goldfish_verify_report.json
```

El código de salida es **1 si hay afirmaciones falsas** y 0 si no. Anótalo: es
la señal de "el documento miente".

## Paso 3 — Presentar en claro

**Nunca vuelques el JSON ni la salida cruda.** Traduce cada fila a lenguaje
plano y cierra en la voz al operador (`~/.config/opencode/goldfish/voz-operador.md`):
qué está mal, qué significa para el trabajo y qué toca decidir. Ordena así:

### 0. Reglas del proyecto violadas (`rules.<id>`)

Van las primeras, ordenadas por peso: `blocking`, luego `major`, luego `nit`.
Para cada una:

> **Regla `logging-tracing` (peso `blocking`)** — la infracción está en
> `crates/infrastructure/src/push/fcm_sender.rs:65` y `:76`.
> **La regla dice:** «…» · **Peso:** `blocking` (no se puede descartar como un Nit)
> **Excepciones declaradas:** 1 (`crates/api/src/logging.rs`, con su porqué)

Si no hay ninguna: no uses esta sección.

Por cada una:

> **El documento dice:** «…» (cita literal)
> **La realidad:** … (con la cifra o el `fichero:línea`)
> **Dónde:** `fichero:línea` o la tabla de la base de datos

Si el verificador no da un `fichero:línea` concreto, da lo que sí dé (el
número real, el nombre de la tabla, la ruta). No inventes la ubicación.

### 2. Desactualizado (`STALE`)

Igual, pero en una sola línea por fila: qué dice el doc, qué es ahora.

### 3. Verificado (`VERIFIED`)

No loises: solo el número. «6 afirmaciones verificadas contra el repo.»

### 4. Sin criterio (`UNVERIFIABLE`)

Estas no se pueden medir. Dilo en una línea y explica que las juzga un
revisor con contexto fresco (lo hace `/goldfish`).

### 5. Lo aprendido (si existe `.goldfish/learned.json`)

Una línea, sin tabla:

> Ya decidido: **N** patrones (no se vuelven a litigar) · Promocionables a regla:
> **M** · Ruido que conviene dejar de despachar: **K**.

Si los tres son cero, omite la sección.

## Paso 4 — Qué hacer según el resultado

| Si hay… | Qué dices |
|---|---|
| `FALSE` | «El documento afirma X y la realidad es Y. Corregir antes de seguir.» Ofrece corregirlo, pero **no lo corrige sin que el operador lo pida**. |
| `STALE` | «Está desactualizado, no es falso. Actualizar es barato.» |
| Solo `VERIFIED` | «El documento no afirma nada que se pueda contradecir. Pasa a la revisión de criterio.» |
| `UNVERIFIABLE` | «Lo que no se puede medir necesita un revisor: usa `/goldfish` sobre este documento.» |

**Nunca apliques un cambio por tu cuenta.** Di qué está mal y deja la decisión
al operador.

## Lo que este comando NO hace

* No revisa la calidad, la claridad ni el diseño: eso es `/goldfish`.
* No repara nada: informa.
* No necesita el modelo: es la capa barata, y por eso debería ir **antes** de
  las caras.

## Prohibiciones

Sin lisonja. Sin adverbios decorativos. Sin disculpas. Crítica primero. No
volcados de JSON al chat. Un artefacto por entrega. Ni estado del arnés ni
términos internos sin traducir en mensajes al operador: esa voz la fija
`~/.config/opencode/goldfish/voz-operador.md`.
