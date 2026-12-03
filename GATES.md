# verify-hands.py — Gate determinista

## Modos
| Modo | Flags | Uso |
|------|-------|-----|
| **Completo** | (ninguno) | CI/CD, merge final |
| **Partial** | `--partial --tarea <id> --plan <yaml>` | Sub-agente (Etapa 1) |
| **Aggregate** | `--aggregate --plan <yaml>` | Post-merge (Etapa 3) |

## Flags
| Flag | Req | Descripción |
|------|-----|-------------|
| `--touched` |  | Ficheros modificados (relativos a raiz terreno) |
| `--terreno` |  | Nombre catálogo / ruta JSON / `auto` |
| `--test-log` |  | Log suite (nohup) |
| `--migrations-applied` |  | N declarada por comando migraciones |
| `--artifact` |  | Artefacto ejecución (docs/auditorias/...) |
| `--json <ruta>` |  | Salida JSON adicional a stdout |
| `--partial --tarea --plan` | ✓ | Filtra checks a partición `toca` |
| `--aggregate --plan` | ✓ | Todos + `no_toca` + `type_check` |

## Checks (orden de salida)
| ID | Check | Completo | Partial | Aggregate | Evidencia |
|----|-------|----------|---------|-----------|-----------|
| `runtime_freshness` | Artefacto > fuentes tocadas | ✓ | ✓ (filtra `toca`) | ✓ | `CARGO_TARGET_DIR` si aislado |
| `impresion_prohibida` | 0 coincidencias patrón | ✓ | ✓ (filtra `toca`) | ✓ | file:line |
| `git_branch` | Rama ≠ main | ✓ | ✓ | ✓ | rama, commits sobre main |
| `git_dirty` | Working tree limpio | ✓ | ✓ | ✓ | git status --porcelain |
| `db_colgada` | 0 idle in transaction | ✓ | — | ✓ | pg_stat_activity |
| `migraciones_aplicadas` | N = ficheros .sql | ✓ | ✓ (filtra `toca`) | ✓ | dir migraciones |
| `suite_corrida` | Tests pasados = 0 failed | ✓ | ✓ (`test_mapping`) | ✓ | log suite |
| `type_check` | `cargo check` OK | — | — | ✓ | comando + salida |
| `no_toca` | 0 violaciones vs base_commit | — | — | ✓ | git diff --name-only |
| `artefacto_ejecucion` | Existe + secciones requeridas | ✓ | ✓ | ✓ | ruta artefacto |

## Filtros Partial
- `runtime_freshness`: solo fuentes en `toca[]` del sub-agente
- `impresion_prohibida`: solo ficheros en `toca[]`
- `suite_corrida`: usa `test_mapping.filtro` si existe
- `migraciones_aplicadas`: solo si `toca` incluye dir migraciones
- `git_branch` / `git_dirty`: **siempre** (worktree sucio invalida)
- `type_check` / `no_toca`: **N/A** (omitidos, se validan en aggregate)

## Aggregate extras
- `type_check`: corre `type_check.comando` en `type_check.directorio` (timeout 180s)
- `no_toca`: `git diff --name-only <base_commit>` vs `no_toca[]` de **todas** tareas del plan

## Terreno v2 (referencia/terrenos/*.json)
```json
{
  "version": 2,
  "nombre": "mi-proyecto",
  "raiz": "/ruta/repo",
  "fuentes": {"extensiones": [".rs"], "glob": "crates/**/*.rs"},
  "suite": {"comando": "cargo test", "patrones": ["test result: ..."]},
  "test_mapping": {"patron": "crates/domain/**/*.rs", "filtro": "test result: ..."},
  "type_check": {"comando": "cargo check --workspace --all-targets", "directorio": "."},
  "impresion_prohibida": {"ambito": "crates/**/*.rs", "patron": "println!|eprintln!", "excluir": ["/tests/"]}
}
```

## Salida
```bash
# Tabla en stdout + exit code
verify-hands.py --terreno mi-proyecto --test-log /tmp/test.log
# Exit 1 si cualquier FALSE, 0 si 0 FALSE

# JSON para tooling
verify-hands.py --terreno mi-proyecto --json /tmp/out.json
# {"terreno":"...","raiz":"...","rows":[...],"false":0,"modo":"completo"}
```

## Aislamiento Etapa 5
Si `CARGO_TARGET_DIR` en env → `runtime_freshness` resuelve artefacto contra esa ruta (no raiz terreno).