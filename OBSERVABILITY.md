# Observabilidad — Etapa 4

## JSONL de progreso (`.goldfish/runs/<tema>/progreso.jsonl`)
Append-only, una línea por evento, timestamp ISO8601.

### Tipos de evento
| Tipo | Campos | Cuándo |
|------|--------|--------|
| `run_inicio` | `tema`, `puerta`, `tareas_total`, `plan` | `start` |
| `tarea` | `tarea`, `estado`, `conformidad`, `reintentos` | `task` done/fail |
| `verify` | `false_count`, `unverifiable`, `modo` | `verify` fin |
| `merge_intento` | `tarea_count` | `merge` inicio |
| `merge_ok` | `integracion_valida` | `merge` verde |
| `merge_fallo_revert` | `false_count` | `merge` rojo + revert |
| `dispatch` | `tarea`, `subagentes_total`, `subagentes_ok`, `duracion_total` | `dispatch` fin |
| `subagente_inicio` | `subagente`, `tarea_padre`, `toca` | hilo sub-agente start |
| `subagente_fin` | `subagente`, `tarea_padre`, `rc` | hilo sub-agente fin |
| `review` | `tarea`, `revisores[]` | `review` fin |

### Ejemplo
```json
{"tipo":"run_inicio","tema":"mi-run","puerta":"diseno","tareas_total":3,"plan":"plan.yaml","ts":"2026-11-18T10:00:00Z"}
{"tipo":"tarea","tarea":"modulo-a","estado":"done","conformidad":"completa","reintentos":0,"ts":"2026-11-18T10:05:00Z"}
{"tipo":"verify","false_count":0,"unverifiable":2,"modo":"completo","ts":"2026-11-18T10:30:00Z"}
{"tipo":"merge_ok","integracion_valida":3,"ts":"2026-11-18T10:35:00Z"}
```

---

## hands-observer.py — 7 Métricas del Protocolo

```bash
# Salida JSON (para tooling)
hands-observer.py --json

# Informe Markdown en docs/auditorias/hands-salud-<fecha>.md
hands-observer.py --write
```

### Métricas calculadas
| Métrica | Fórmula | Interpretación |
|---------|---------|----------------|
| `coste_por_cambio_aceptado` | tokens_totales / merges_ok | Eficiencia token/cambio |
| `aceptacion_inicial` | % tareas `done` en 1er intento | Calidad primera pasada |
| `regresion` | FALSE_agregado / tareas_totales | Estabilidad gate |
| `retrabajo` | (bloqueadas + reintentos) / tareas | Overhead correcciones |
| `coordinacion` | tiempo_merge_ok / merges_ok (min) | Overhead merge |
| `intervencion_humana` | escalados_operador / runs_totales | Autonomía |
| `tiempo_hasta_integracion_valida` | mediana(t_merge_ok - t_run_inicio) | Lead time |

### Salida JSON
```json
{
  "coste_por_cambio_aceptado": null,
  "aceptacion_inicial": 33.3,
  "regresion": 0.5,
  "retrabajo": 50.0,
  "coordinacion": null,
  "intervencion_humana": 0.0,
  "tiempo_hasta_integracion_valida": null,
  "baseline_v1_comparacion": "baseline v1 mediana total: 978s vs v2 estimado: N/Amin",
  "raw": {"total_runs": 9, "total_tareas": 6, "merge_ok": 1, "escalados_operador": 0, "false_agregado": 3}
}
```

### Informe Markdown (`--write`)
Genera `docs/auditorias/hands-salud-<fecha>.md` con:
- Tabla 7 métricas + interpretación
- Comparación explícita vs baseline v1 (Etapa 0a)
- Detalle por run (estado, tareas, merge, FALSE, escalado)
- Evidencia por tarea (4 ejes)

---

## Baseline v2 (Etapa 4)
Comparación automática contra baseline v1 (Etapa 0a):
- Busca último `baseline-0a-*.json` en `.goldfish/baseline/`
- Compara `tiempo_hasta_integracion_valida` v2 vs `total.mediana` v1
- Publica en informe: `baseline v1 mediana total: 978s vs v2 estimado: Xmin`

### Requisitos para baseline v2 válido
- Mínimo 5 runs con `merge_ok = true`
- Mismo terreno, mismo commit base, mismo agente/modelo
- `--plan` usado (para que `merge` ejecute `--aggregate`)

---

## Consumo programático
```python
import json
from pathlib import Path

runs_dir = Path(".goldfish/runs")
for f in runs_dir.glob("*/progreso.jsonl"):
    eventos = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
    # Procesar eventos...
```