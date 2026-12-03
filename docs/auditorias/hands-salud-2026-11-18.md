# Informe de Salud /hands — 2026-11-18

**Runs analizados:** 9 | **Tareas totales:** 6 | **Merges OK:** 1

## Siete Métricas del Protocolo

| Métrica | Valor | Interpretación |
| --- | --- | --- |
| **Coste por cambio aceptado** | N/A (requiere tokens) | tokens / cambio |
| **Aceptación inicial** | 33.3% | tareas done en 1er intento |
| **Regresión** | 0.5 FALSE/tarea | FALSE en gate agregado |
| **Retrabajo** | 50.0% | tareas bloqueadas + reintentos |
| **Coordinación** | N/A min | overhead merge / tarea |
| **Intervención humana** | N/A% | runs escalados a operador |
| **Tiempo hasta integración válida** | N/A min | start → merge OK |

## Comparación con Baseline v1 (Etapa 0a)

baseline v1 mediana total: 978s vs v2 estimado: N/Amin

## Detalle por Run

| Tema | Estado | Tareas | Merge | FALSE | Escalado |
| --- | --- | --- | --- | --- | --- |
| test-progreso | convergido | 3 | ✅ | 1 | — |
| test-dag | en-curso | 3 | ❌ | 2 | — |

## Detalle de Evidencia

### test-progreso
- **modulo-a**: done · ejecucion=completa conformidad=completa validacion=parcial integracion=valida
- **modulo-b**: bloqueado · ejecucion=completa conformidad=parcial validacion=pendiente integracion=valida
- **modulo-c**: bloqueado · ejecucion=completa conformidad=parcial validacion=pendiente integracion=valida
### test-dag
- **modulo-a**: done · ejecucion=completa conformidad=completa validacion=parcial integracion=pendiente
- **modulo-b**: bloqueado · ejecucion=completa conformidad=parcial validacion=pendiente integracion=pendiente
- **modulo-c**: pendiente · ejecucion=pendiente conformidad=pendiente validacion=pendiente integracion=pendiente

_Generado: 2026-11-18 18:26 UTC_