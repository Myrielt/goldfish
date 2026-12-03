# Plan Schema v2 — Referencia declarativa

## Schema (plan-schema.yaml)
```yaml
version: 2
tasks:
  - id: string                    # ^[a-z][a-z0-9-]*$
    toca: [string]                # ≥1, rutas/globs relativos a raiz terreno
    lee: [string]                 # opcional, solo lectura
    no_toca: [string]             # opcional, bloqueante en aggregate
    terreno: string               # opcional, default: terreno del run
    dependencias: [string]        # IDs tareas previas, sin ciclos
    subagentes:                   # Etapa 6: partición declarativa
      - id: string                # sufijo: tarea-{id}
        toca: [string]            # partición de toca padre
        lee: [string]             # opcional
        no_toca: [string]         # opcional
        skills:                   # validadas contra skills-flujo.md
          - name: string
            version: string       # semver
        max_steps: int            # frontmatter steps del agente
        terreno: string           # opcional, override
```

## Validaciones (automáticas en `start --plan`)
| Regla | Error si |
|-------|----------|
| `version ∈ {1,2}` | version inválida |
| `tasks[]` no vacía | tasks requerida |
| `id` único | id duplicado |
| `toca[]` ≥1 | toca vacía |
| `toca[]` rutas existen o son globs | directorio padre no existe |
| `dependencias[]` ⊆ IDs tareas | dependencia desconocida |
| Grafo sin ciclos | ciclo en dependencias |
| v2: `subagentes[].toca` cubre `toca` padre | partición incompleta |
| v2: `skills[]` = {name, version} | skill malformada |

## Ejemplo canónico
```yaml
version: 2
tasks:
  - id: modulo-dominio
    toca: [crates/domain/src/modulo_dominio.rs, crates/domain/src/lib.rs]
    no_toca: [crates/api/, crates/infrastructure/]
    terreno: mi-proyecto
    dependencias: []
    subagentes:
      - id: core
        toca: [crates/domain/src/modulo_dominio.rs, crates/domain/src/lib.rs]
        skills: [{name: backend-patterns, version: "1.0.0"}]
        max_steps: 10

  - id: modulo-api
    toca: [crates/api/src/modulo_api.rs]
    no_toca: [crates/domain/]
    terreno: mi-proyecto
    dependencias: [modulo-dominio]
```

## Variantes
| Caso | Cambio |
|------|--------|
| Sin sub-agentes | Omitir `subagentes[]`; usar `--subagentes N` en CLI |
| Skills por tarea (no sub-agente) | `skills` en tarea, no en subagente |
| Terreno distinto por sub-agente | `terreno` en subagente |
| Leer sin escribir | `lee[]` sin incluir en `toca[]` |
| Prohibir rutas | `no_toca[]` (validado en `--aggregate`) |

## Validación CLI
```bash
# Valida sin ejecutar
hands-run.py start test --design d.md --approved "x" --plan plan.yaml --terreno t 2>&1 | head -1
# OK: "run 'test' preparado" | Error: lista de validaciones
```