# ADR-001: Baseline medible antes de andamiaje

## Contexto
El diseño original empaquetaba la medición del baseline (Etapa 0) con la construcción del andamiaje (schema, parser, evidencia). Esto retrasaba el primer dato medible hasta después de 7 entregables y mezclaba el coste del andamiaje con el efecto del paralelismo, imposibilitando juzgar si el paralelismo mejora algo.

## Decisión
Separar **Etapa 0a** (baseline medible, solo runner actual) de **Etapa 0b** (andamiaje: schema YAML, parser `--plan`, 4 ejes, evidencia, fallos, parada).
- 0a: `measure-baseline.py` mide flujo serial actual (start→agente→test→task→verify→report) en 5 runs sobre repo real.
- 0b: Construye andamiaje; su coste se mide como delta 0a→0b.

## Alternativas consideradas
| Opción | Pros | Contras | Por qué no |
|--------|------|---------|------------|
| Medir con andamiaje incluido | Un solo entregable | Primer dato tras 7 pasos; coste andamiaje mezclado con paralelismo | No permite juzgar efecto paralelismo |
| Baseline sintético (mock) | Rápido, sin tokens | No mide trabajo real, cache frío, variabilidad agente | No representa producción |
| Solo orquestación (sin agente) | Cero tokens | No mide fase agente (90% del tiempo) | Métrica inútil para paralelismo |

## Consecuencias
- **Positivas**: Primer dato en horas, no semanas; compara 0a vs 0b vs 1+; umbrales basados en evidencia.
- **Negativas**: Requiere repo real con tests (aquí `proyecto-demo`); tokens medidos solo si modelo los expone.
- **Riesgos**: Variabilidad alta en fase agente (68–332s); baseline v1 no mide calidad ni coste/cambio.

## Validación
```bash
# 5 runs medidos, reporte con mediana/desv
python3 scripts/measure-baseline.py --runs 5 --out .goldfish/baseline/baseline-0a.json
# → Informe .goldfish/baseline/INFORME-0a.md con tiempos por fase
```