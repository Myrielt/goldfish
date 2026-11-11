# Reglas con peso

Una regla que vive solo en prosa se cumple mientras alguien la recuerda. La
regla de logging de este repo (`AGENTS.md`, lección 5: "si el crate tiene
`tracing`, usar `tracing::` siempre") se escribió **porque dos `eprintln!` se
colaron** en código que usa `tracing`. El día que se midió, la misma regla estaba
violada **otra vez** en dos sitios (`crates/infrastructure/src/push/fcm_sender.rs:65`
y `:76`), sin que nadie lo supiera. Eso es lo que resuelve este fichero.

## Dónde vive cada familia de reglas

| Familia | Dónde | Quién la aplica |
|---|---|---|
| Universales (de la herramienta) | `commands/` del port | siempre, innegociables |
| **De proyecto** | `goldfish.rules.json` en la raíz de tu repo (versionado) | la máquina si tiene `check`; las lentes si no |
| De criterio (estándares de documento) | `standards/` del port | las lentes según el rango |

**Las reglas de proyecto no pueden vivir en `.goldfish/`**: ese directorio es
local, está en `.gitignore`, y una regla que no se versiona no se comparte con
el equipo ni con el siguiente clon.

## El peso

`blocking` · `major` · `nit`. No es decoración: cambia lo que el árbitro puede
hacer con un hallazgo que cita la regla.

| Peso | El árbitro NO puede | Debe |
|---|---|---|
| `blocking` | descartarlo como un Nit | PROPOSE FIX · CONTEST (con prueba) · ESCALATE (al operador) |
| `major` | — | discreción normal |
| `nit` | — | DECLINE es opción válida |

Y una regla `blocking` que el operador decida ignorar **se registra como decisión
aceptada con su razón**, nunca se silencia: quitarle el peso sin dejar rastro es
como no haberla tenido.

## Los dos tipos de regla

### 1. Medibles (`check`)

Las mide `verify.py` contra el repo, sin LLM y sin gastar tokens.

```json
{
  "id": "logging-tracing",
  "weight": "blocking",
  "statement": "Todo el código de biblioteca usa tracing::. Ningún println!/eprintln!.",
  "check": {
    "type": "forbidden",
    "pattern": "\\be?println!\\s*\\(",
    "paths": ["crates"],
    "exclude": ["**/tests/**"]
  },
  "exceptions": [
    {"path": "crates/api/src/logging.rs",
     "why": "aviso del fallo de instalación del subscriber: en ese punto tracing no tiene a quién escribir"}
  ]
}
```

* `type: "forbidden"` — el patrón no debe aparecer en `paths`.
* `type: "forbidden_path"` — la ruta no debe existir.
* `exclude` — globs fuera de alcance (los tests casi siempre).
* `exceptions` — rutas permitidas **con su porqué**. La máquina respeta la ruta
  y el operador sigue viendo que la excepción existe y por qué.

### 2. De criterio (sin `check`)

Las declara el repo para que las lentes las apliquen:

```json
{
  "id": "sin-commits-sin-aprobacion",
  "weight": "blocking",
  "statement": "Nunca se commitea sin aprobación explícita del operador."
}
```

`/goldfish` las pasa a los revisores junto a su peso; `/goldfish-resolve` aplica
la tabla de pesos al arbitrar.

## Cómo se ven

```
$ python3 .goldfish/verify.py AGENTS.md      → exit 1

  ✗ FALSE   la regla 'logging-tracing' (peso blocking) se incumple en 2 sitio(s)
```

`/goldfish-verify` las pone las primeras, ordenadas por peso, con la evidencia y
las excepciones. `/goldfish` las trata como hechos: una fila `rules.<id>` con
veredicto `FALSE` no se reabre.

## Por qué el peso y no una lista

Sin peso, todas las reglas parecen iguales y el árbitro decide por gusto: la
convención de logging acaba al mismo nivel que una opinión sobre el nombre de un
fichero. Con peso, la decisión deja de ser juicio y pasa a ser consulta: si la
regla dice `blocking`, no hay nada que decidir.
