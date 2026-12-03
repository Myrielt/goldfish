# Terrenos — Descriptores por stack

## Estructura v2 (referencia/terrenos/<nombre>.json)
```json
{
  "version": 2,
  "nombre": "mi-proyecto",
  "raiz": "/ruta/absoluta/repo",
  "fuentes": {"extensiones": [".rs"], "glob": "crates/**/*.rs"},
  "suite": {"comando": "cargo test", "patrones": ["test result: ..."]},
  "test_mapping": {"patron": "crates/domain/**/*.rs", "filtro": "test result: ..."},
  "type_check": {"comando": "cargo check --workspace --all-targets", "directorio": "."},
  "impresion_prohibida": {"ambito": "crates/**/*.rs", "patron": "println!|eprintln!", "excluir": ["/tests/"]}
}
```

## Campos obligatorios
| Campo | Tipo | Descripción |
|-------|------|-------------|
| `version` | int | 2 |
| `nombre` | string | ID único (usado en `--terreno`) |
| `raiz` | string | Ruta absoluta al repo |
| `fuentes` | obj | `extensiones[]`, `glob` |
| `suite` | obj | `comando`, `patrones[]` (regex con named groups `passed`, `failed`) |

## Campos opcionales (activan checks)
| Campo | Check habilitado | Descripción |
|-------|------------------|-------------|
| `test_mapping` | `suite_corrida` en `--partial` | `patron` (glob fuentes), `filtro` (regex suite) |
| `type_check` | `type_check` en `--aggregate` | `comando`, `directorio` (relativo a raiz) |
| `impresion_prohibida` | `impresion_prohibida` | `ambito` (glob), `patron` (regex), `excluir[]` |
| `runtime` | `runtime_freshness` | `artefacto` (relativo a raiz), `ayuda` |
| `migraciones` | `migraciones_aplicadas` | `directorio` (relativo), `comando` |
| `db` | `db_colgada` | `tipo` (postgres), `url_env` (env var) |

---

## Ejemplos por stack

### Rust (Cargo)
```json
{
  "version": 2,
  "nombre": "rust-mi-proyecto",
  "raiz": "/ruta/repo",
  "fuentes": {"extensiones": [".rs", ".toml"], "glob": "crates/**/*.rs"},
  "suite": {"comando": "cargo test", "patrones": ["test result: (?P<estado>\\w+)\\. (?P<passed>\\d+) passed; (?P<failed>\\d+) failed"]},
  "test_mapping": {"patron": "crates/domain/**/*.rs", "filtro": "test result: ..."},
  "type_check": {"comando": "cargo check --workspace --all-targets", "directorio": "."},
  "impresion_prohibida": {"ambito": "crates/**/*.rs", "patron": "\\b(?:println!|eprintln!)", "excluir": ["/tests/", "/benches/", "_test.rs"]},
  "runtime": {"artefacto": "target/debug/api", "ayuda": "cargo build"},
  "migraciones": {"directorio": "migrations/sql", "comando": "make migrate"},
  "db": {"tipo": "postgres", "url_env": "DATABASE_URL"}
}
```

### TypeScript (Bun)
```json
{
  "version": 2,
  "nombre": "bun-mi-proyecto",
  "raiz": "/ruta/repo",
  "fuentes": {"extensiones": [".ts", ".tsx"], "glob": "**/*.ts"},
  "suite": {"comando": "bun test", "patrones": ["(?P<passed>\\d+)\\s+pass\\b", "(?P<failed>\\d+)\\s+fail\\b"]},
  "test_mapping": {"patron": "src/**/*.ts", "filtro": "(?P<passed>\\d+)\\s+pass"},
  "type_check": {"comando": "tsc --noEmit", "directorio": "."},
  "impresion_prohibida": {"ambito": "**/*.ts", "patron": "\\bconsole\\.log\\(", "excluir": ["/test/", ".test.ts"]}
}
```

### Python (pytest)
```json
{
  "version": 2,
  "nombre": "py-mi-proyecto",
  "raiz": "/ruta/repo",
  "fuentes": {"extensiones": [".py"], "glob": "**/*.py"},
  "suite": {"comando": "pytest", "patrones": ["(?P<passed>\\d+) passed", "(?P<failed>\\d+) failed"]},
  "test_mapping": {"patron": "src/**/*.py", "filtro": "(?P<passed>\\d+) passed"},
  "type_check": {"comando": "mypy src", "directorio": "."},
  "impresion_prohibida": {"ambito": "**/*.py", "patron": "\\bprint\\(", "excluir": ["/tests/", "test_*.py"]}
}
```

---

## Auto-detección (si no pasas `--terreno`)
El gate detecta por marcadores en el cwd:
| Marcador | Terreno inferido |
|----------|------------------|
| `Cargo.toml` | `auto-Cargo.toml` (Rust genérico) |
| `package.json` | `auto-package.json` (Node/Bun genérico) |
| `pyproject.toml` / `setup.py` | `auto-pyproject.toml` (Python genérico) |

**Limite:** Terrenos auto no tienen `test_mapping`, `type_check`, `impresion_prohibida` personalizados → checks salen N/A.

---

## Uso en CLI
```bash
# Por nombre de catálogo
verify-hands.py --terreno rust-mi-proyecto

# Por ruta absoluta
verify-hands.py --terreno /ruta/a/terreno.json

# Auto (detecta por marcadores en cwd)
verify-hands.py --terreno auto

# Sin --terreno (equivale a auto)
verify-hands.py
```

## Validación
```bash
# Verifica que el JSON es válido
python3 -c "import json, sys; json.load(open(sys.argv[1])); print('OK')" reference/terrenos/mi-proyecto.json
```