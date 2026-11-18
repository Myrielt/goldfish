# Resultado del ciclo goldfish-loop

- **Documento:** `docs/designs/hands-paralelismo-interno.md`
- **Rondas:** 7 (dos ciclos: 3 originales, 4 en el ciclo nuevo)
- **Estado:** **no converge — 24 Blockers abiertos, 0% implementado**
- **Versión final:** v7
- **Fecha:** 2026-11-18

---

## Por ronda

| Ronda | Revisores | Blocker | Major | Nit | Limpia | Cambios aplicados |
|---|---|---|---|---|---|---|
| 1 (original) | 7/7 | 6 | 6 | 2 | NO | Backticks no-ruta eliminados (FALSE 1→0) |
| 2 (original) | 7/7 | 9 | 14 | 6 | NO | Decisiones operativas, métricas, glosario |
| 3 (original) | 7/7 | 35 | 27 | 18 | NO | v3: plan por fases; se retira el falso "Fase 0 validada" |
| 4 (nuevo) | 8/8 | 22 | 23 | 16 | NO | v4: Fase 0 PENDIENTE, 0% implementado |
| 5 (nuevo) | 8/8 | 27 | 34 | 31 | NO | v5: ocho decisiones de arquitectura |
| 6 (nuevo) | — | — | — | — | — | v6: cuatro ejes, evidencia, evaluación, fallos, parada |
| 7 (nuevo) | 7/7 | 26 | 28 | 16 | NO | v7: Etapa 0 partida en baseline (0a) y andamiaje (0b); hechos contradictorios corregidos |

**Aviso de churn:** las rondas 1–5 y 7 reabrieron el mismo ámbito: arquitectura sin código. La ronda 6 aplicó una resolución sin revisar. La ronda 7 revisó v6 con siete lentes nuevas y pasó el resultado por contrainterrogatorio.

---

## Qué hizo la ronda 7

| Etapa | Hallazgos |
|---|---|
| Crudos de los siete revisores | 76 |
| Refutados | 1 |
| Duplicados absorbidos | 5 |
| Reclasificados | 2 |
| **Supervivientes** | **70** (26 Blocker · 28 Major · 16 Nit) |

### Refutado

`M-29`: el revisor sostuvo que los terrenos no están donde el documento dice. `reference/terrenos/` existe en el repo con los tres JSON. El documento acertaba.

### Duplicados y reclasificados

- `B-11`, `B-12`, `B-13`, `B-14` son `B-05` con otro vocabulario: el orden de etapas impide atribuir causa.
- `N-16` es `B-23`.
- `B-16` baja a Major: el invariante "manos no rediseñan" es aspiracional hasta Etapa 6.
- `M-10` baja a Nit: `merge-check` no fusiona, el nombre es aspiracional.

---

## Qué cambia en v7

### 1. Etapa 0 partida en dos

| Antes | v7 |
|---|---|
| Etapa 0 = parser + baseline + cuatro ejes + evidencia + fallos + parada, todo en un gate | **Etapa 0a**: baseline medible con el runner actual, sin `--plan`. **Etapa 0b**: el andamiaje, después |

El primer dato medible deja de llegar tras siete entregables.

### 2. Se cierra la circularidad de Etapa 0

La evidencia de aceptación de Etapa 0 exigía `validacion` filtrada por tarea. El filtro (`--partial` + `test_mapping`) es entregable de Etapa 2. La primera etapa no podía cerrarse.

En v7, `validacion` se deriva del gate completo: `completa` si corrió entero, `parcial` si el terreno dejó checks N/A, con los omitidos listados. El filtro por tarea sigue siendo Etapa 2.

### 3. Se separa el coste del andamiaje del efecto del paralelismo

La comparación de Etapa 1 tiene dos referencias: 0a (flujo original) y 0b (flujo original más evidencia). El despacho se lee contra 0b; el coste del andamiaje se lee entre 0a y 0b. Sin ese punto intermedio, cualquier diferencia se atribuye al paralelismo.

### 4. Se corrigen los hechos que contradicen al repo

| Afirmación anterior | Corrección |
|---|---|
| `merge-check` (bors-ng) | Verifica y reporta; no fusiona |
| 8 checks fijos | 6 efectivos + 2 condicionales por terreno |
| 46 skills activas | 46 declaradas; la tabla tiene 47 filas, dos sin descripción |
| Diagrama de dependencias en paralelo desde Etapa 1 | Coincide con las dependencias textuales |
| Trazabilidad: 27 Blockers | 24 ámbitos mapeados |
| "Las cinco últimas decisiones son nuevas" | Seis (D-09 a D-14) |
| Terreno "uno por enjambre" | Un descriptor compartido por todos los hermanos |
| Criterio de Etapa 2 con `../plan.yaml` | Ruta relativa a la raíz del repo, declarada |

---

## Los 24 Blockers abiertos, por causa

### A. La métrica primaria no es calculable ni atribuible (4)

- "Cambio aceptado" no define si revert, reintento o intervención humana cuentan como corrección.
- No hay suite de tareas, repeticiones ni significancia estadística.
- Etapa 1 se evalúa con el gate completo; el filtro llega en Etapa 2, así que su mejora no es atribuible.
- El umbral de Etapa 1 exige una tasa de regresión que un run secuencial sin merge no puede producir.

### B. El contrato de evidencia no cubre lo que promete medir (7)

- Un cambio vacío produce tres ejes verdes y coste cero.
- No hay `subagente_id`, `tarea_padre` ni `particion_toca`.
- El schema YAML v1 no tiene `lee`, `no_toca`, `intencion`, `skills` ni `max_steps`.
- "Artefactos esperados" no existe en ningún campo.
- Conformidad y validación se solapan sin caso diferencial.
- La tabla de cuatro ejes da valores, no reglas de derivación.
- `verificacion` y `desviaciones` no tienen reglas de población.

### C. Faltan definiciones operativas (12)

"Elefante" sin canal ni SLA; "error recuperable" sin taxonomía; N=1 con dos lecturas; precedencia de `--plan` sobre `--design`, `--tasks` y `--terreno`; algoritmo de partición de `toca[]`; ruta y formato de la plantilla de prompt; interfaz del adaptador OpenCode; comportamiento cuando desaparece `base_commit`; schema y migración de `test_mapping`; autoría y disparador del registro de fallos.

### D. El plan construye un mecanismo que el problema no pide (1)

D-03 descarta `claude-code` con un hombre de paja: "dos runtimes" no es la alternativa, lo es `claude-code` como único runtime o un adaptador común. No hay medición que sostenga la decisión.

### Majors que no cuentan como Blocker

- **B-16**: "manos no rediseñan" no tiene mecanismo de detección hasta Etapa 6. O se declara aspiracional, o exige rediseño desde Etapa 1.
- **M-05**: Etapa 6 depende de cinco etapas no validadas y añade `subagentes[]` al plan, que D-08 veta en v1.

---

## Delta medido

`python3 verify.py docs/designs/hands-paralelismo-interno.md` → **FALSE 0**.

Los dos `UNVERIFIABLE` son estructurales del repo: no hay base de datos accesible ni tests propios que contar.

| Versión | FALSE | Líneas |
|---|---|---|
| v6 | 0 | 534 |
| v7 | 0 | 567 |

---

## Qué NO está resuelto

Ninguno de los 24 Blockers se cierra con este documento. La regla de cierre exige decisión + implementación + evidencia, y aquí solo hay decisión.

El primer entregable ejecutable es `scripts/measure-baseline.py`, en Etapa 0a. Su resultado puede cancelar las Etapas 0b a 6. Ese es el objetivo: que el dato decida, no el plan.

---

## Estado del flujo

Artefactos del ciclo:

```
 M docs/designs/hands-paralelismo-interno.md        (v6 → v7)
 M docs/auditorias/goldfish-loop-hands-paralelismo-interno-2026-11-18.md
```

`.goldfish/` y `goldfish_verdict.md` están en `.gitignore`: la memoria del ciclo y el veredicto no se commitean.

El push no es automático: se reporta y se espera autorización.
