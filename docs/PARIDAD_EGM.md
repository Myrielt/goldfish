# Paridad con google/elephant-goldfish-model

Comparación entre este port (`goldfish`) y el upstream de Google
(`google/elephant-goldfish-model`, Apache-2.0, 324 blobs, HEAD `main`).

Medido contra el árbol real del upstream vía la API de GitHub, no de memoria.

## Veredicto

**No estamos al 100%.** La arquitectura central coincide (Elefante + Goldfish,
revisores en contexto fresco, sintetizador, estándares de documento, drill de
deriva), pero faltan **3 de las 7 skills** del upstream, falta el modo de
**iteración con convergencia**, y el formato de entrega de las skills no es
equivalente al suyo.

| Dimensión | Estado |
|---|---|
| Modelo Elephant/Goldfish | ✅ equivalente |
| Revisor de deriva | ✅ portado, con prefiltrado determinista adicional |
| Sintetizador / enjambre | ✅ equivalente |
| Standards de documento | ✅ 5/5 |
| Cobertura de skills | ❌ 5/7 (faltan bootstrap y review-loop) |
| Modo review genérico | ⚠️ `/goldfish` cubre review + review-loop fusionados, sin convergencia formal |
| Formato de entrega | ❌ comandos vs skills (`SKILL.md` + `TEST.md` + `test_scenarios.yaml`) |
| Orquestador de bootstrap | ❌ ausente |
| Contrainterrogatorio adversarial | ➕ extensión propia, no está en upstream |
| Verificación determinista | ➕ extensión propia, no está en upstream |

## Skills: 5 de 7

| Upstream | Ours | Estado |
|---|---|---|
| `egm-brainstorm` | `/goldfish-brainstorm` | ✅ portado |
| `egm-draft` | `/goldfish-draft` | ✅ portado |
| `egm-resolve` | `/goldfish-resolve` | ✅ portado |
| `egm-drift-report` | `/goldfish-drift` | ✅ portado + prefiltrado determinista |
| `egm-review` | `/goldfish` (fusionado) | ⚠️ parcialmente |
| `egm-review-loop` | — | ❌ ausente |
| `egm-bootstrap` | — | ❌ ausente |

### `egm-review` vs `/goldfish`

Upstream `egm-review` (5 fases con split semántico FeatureRange/DetailedRange)
está mayormente cubierto por `/goldfish`. Diferencias reales:

* Upstream separa explícitamente `FeatureRange` (el qué/por qué) de
  `DetailedRange` (el cómo, bajo cabecera `## Detailed Implementation Plan`).
  Nuestro `/goldfish` nombra ambos rangos, pero no exige la cabecera como
  contrato de parseo.
* Upstream tiene `TEST.md` + `test_scenarios.yaml` por skill. Nosotros tenemos
  `test_verify.py` (del verificador) y `acceptance.sh` (de la suite), pero
  **ningún test del flujo de revisión por sí mismo**.

### `egm-review-loop` — la brecha más seria

Upstream tiene un driver de iteración con reglas precisas que no tenemos:

* Re-resolución **incondicional** del rango objetivo antes de cada ronda
  (el documento puede haber cambiado entre rondas).
* **Convergencia**: 2 rondas limpias consecutivas, no 1.
* **Cap de 5 rondas**, con salida explícita.
* **Churn** detectado: hallazgo nuevo en el scope de un fix ya aplicado.
* Findings **settled** que no se reabren si vuelve a salir el mismo scope.
* Round sucio si algún revisor queda `not run`.
* Turn-taking: el driver espera confirmación humana entre rondas.

Nuestro `/goldfish` es de una sola pasada. Es la mayor divergencia funcional
respecto a upstream: el loop es lo que hace que EGM "afine" un documento en
varias rondas.

### `egm-bootstrap` — ausente

Upstream genera README de contrato ("Peanuts" a nivel de componente, "Hay" a
nivel de repo) por todo el árbol, con:

* BFS incremental y compuerta de seguridad (>15 directorios → pide aprobación).
* Particionado adaptativo del árbol y sub-orchestradores en paralelo.
* Scout de solo lectura que extrae `{interface, invariants, side_effects}` con
  citas `[file:symbol]`.
* Política de corrección: no sobrescribe un README existente, lo extrae y lo
  fusiona.
* Verificación final de enlaces rotos y afirmaciones sin respaldo en código.

No tenemos nada equivalente. `/goldfish-drift` detecta deriva, pero no genera
contratos.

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
| `bootstrap_orchestrator` | — | ❌ solo útil con `egm-bootstrap` |
| — | `goldfish-skeptic` | ➕ extensión propia (refutación adversarial) |
| — | `goldfish-elephant` | ➕ extensión propia (el Elefante como agente) |

Los 8 lentes de revisión coinciden 1:1 con los nuestros. `bootstrap_orchestrator`
depende de `egm-bootstrap`:ported y `egm-bootstrap` falta.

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
  afirmar que el texto se parece.

## Qué hay que hacer para acercarse al 100%

1. **`egm-review-loop`** (brecha funcional mayor): portar el driver con sus
   reglas de convergencia, cap, churn, settled findings y re-resolución
   incondicional del rango.
2. **`egm-bootstrap`**: portar el generador de contratos (Peanuts/Hay) con
   compuerta de seguridad, scout de solo lectura y verificación de enlaces.
3. **Separar `review` de `review-loop`**: `/goldfish` debería hacer una pasada
   y `/goldfish-loop` el ciclo iterativo, como upstream.
4. **Formato de skill**: si se quiere distribuibilidad multi-harness, migrar a
   `SKILL.md` + `TEST.md` + `test_scenarios.yaml` y añadir el adaptador de
   OpenCode (`adapters/opencode`).
5. **Tests del flujo**: los escenarios de upstream sirven de spec ejecutable.
   Portarlos es lo que convierte "parecido" en "verificado".

## Decisión pendiente

Portar el formato completo de skills es trabajo de formato, no de lógica. Lo
que aporta comportamiento real es (1) y (2). La opción barata y honesta es:
mantener el formato de comandos y declarar la divergencia en el README —que ya
la declara— aceptando que **no** somos un reemplazo de upstream, sino un port
con dos extensiones propias.

Fuente: <https://github.com/google/elephant-goldfish-model> (árbol `main`,
consultado 2026-11-11).
