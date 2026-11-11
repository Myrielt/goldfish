---
description: Explorar una idea con los 7 revisores Goldfish en modo BRAINSTORM antes de escribir nada. Cada lente ataca el concepto desde su ángulo; el resultado se guarda en concepts_brief.md. Portado fiel de egm-brainstorm.
argument-hint: <idea o feature a explorar>
agent: goldfish-synthesizer
subtask: true
---

# /goldfish-brainstorm — atacar la idea antes de escribirla

Explora un concepto con el enjambre completo en `Mode: BRAINSTORM`. No se produce
diseño todavía: se produce `concepts_brief.md` con lo que los siete revisores
digan del concepto.

## Lentes y su mandato en BRAINSTORM

| Lente | Pregunta que ataca |
|---|---|
| `goldfish-zoom-out` | ¿Hace falta esto ahora? ¿Resuelve el 90% algo que ya existe? |
| `goldfish-inventive-catalyst` | ¿Cuál es el contraargumento más fuerte y la alternativa no considerada? |
| `goldfish-comprehension` | ¿Se entiende sin conocimiento no declarado? ¿Es intuitivo de usar? |
| `goldfish-design-critic` | ¿Qué alternativas reales se evaluaron? ¿Qué riesgos y límites? |
| `goldfish-structural` | ¿Qué deuda técnica y acoplamiento introduce a 2 años? |
| `goldfish-implementation-readiness` | ¿Se puede construir sin tomar decisiones nuevas? |
| `goldfish-codebase-details` | ¿Los ficheros y símbolos que da por existentes, existen? |

Despacha los siete en paralelo con `Mode: BRAINSTORM` y `FeatureConcept: <idea>`.
Un revisor que falle se reintenta **una vez**; si vuelve a fallar, estado
`not run` — nunca "revisó y no encontró nada".

## Paso 0 — Prefiltro determinista `[+]`

Si la idea menciona ficheros, rutas o endpoints concretos, pásalos por
`verify.py` antes de gastar un token de modelo.

## Consolidación

El sintetizador deduplica, agrupa por severidad, y escribe `concepts_brief.md`:

```markdown
# Concepts Brief — <idea>

## Estado de los revisores
| Lente | completed | not run |

## Riesgos por severidad
🔴 Blocker · 🟡 Major · 🟢 Nit — cada uno con su lente y su fundamento

## Tensiones no resueltas
(lugares donde dos lentes tiran en direcciones distintas; no eligir una)

## Oportunidades de reutilización
(con file:line de lo que ya existe)
```

## Paso final

Di solo la ruta de `concepts_brief.md` y ofrece:

- 0: `Refinar el concepto`
- 1: `Pasar a /goldfish-draft con este brief`

Sin lisonja. Crítica primero. Un artefacto por entrega.
