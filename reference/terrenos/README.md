# Terrenos — contrato de ejecución de /hands

Las manos trabajan sobre **ideas**, y las ideas no están casadas con ningún
lenguaje ni suite. Todo lo que el runner y el gate necesitan saber del terreno
donde se ejecuta se **declara** en un fichero JSON de este directorio (o en una
ruta que pase el operador con `--terreno`). Nada de eso va codificado en los
scripts: lo no declarado es `N/A` honesto, nunca FALSE por no saber.

## Esquema (versionado, v1)

```json
{
  "nombre": "rust-demo",
  "raiz": "/ruta/absoluta/al/repo/destino",
  "fuentes": {"extensiones": [".rs", ".toml"], "glob": "crates/**/*.rs"},
  "runtime": {"artefacto": "target/debug/api", "ayuda": "compilar antes de concluir"},
  "suite":  {"comando": "make test-domain",
             "patrones": ["test result: (?P<estado>\\w+)\\. (?P<passed>\\d+) passed; (?P<failed>\\d+) failed"]},
  "migraciones": {"directorio": "migrations/sql", "comando": "make migrate"},
  "db": {"tipo": "postgres", "url_env": "DATABASE_URL"},
  "impresion_prohibida": {
    "ambito": "crates/**/*.rs",
    "patron": "\\b(?:println!|eprintln!)",
    "excluir": ["/tests/", "/benches/", "_test.rs"]
  }
}
```

Reglas del esquema:

- `raiz` es el repo destino; el estado del run y los artefactos del flujo siguen
  viviendo en el repo del flujo (`.goldfish/runs/`, `docs/auditorias/`).
- `fuentes.extensiones` decide qué ficheros tocados envejecen el artefacto de
  runtime; `fuentes.glob` es el respaldo cuando nadie declara `--touched`.
- `suite.patrones` son regex con grupos nombrados `passed`/`failed` (`estado`
  opcional). Cada suite tiene su formato de resumen: cargo imprime
  `test result: ok. N passed; M failed`, bun imprime `N pass` / `M fail`.
- `runtime`, `migraciones`, `db`, `impresion_prohibida` pueden ser `null`: la
  comprobación correspondiente sale `N/A` con su razón, no bloquea ni se inventa.
- Auto-detección (para no obligar a declarar antes de la primera pasada):
  `Cargo.toml` → probes Rust; `package.json` → probes Bun/TS;
  `pyproject.toml`/`setup.py` → probes Python. Lo no reconocido arranca con un
  descriptor vacío y el gate lo dice.

## Catálogo

| Terreno | Repo destino | Suite | Notas |
|---|---|---|---|
| `rust-demo` | este repo (Rust + PostgreSQL) | `make test-domain` | el contrato que estaba implícito en los scripts, ahora escrito |
| `bun-opencode` | repo de OpenCode (Bun/TypeScript) | `bun test` | terreno no-Rust: migraciones y db son `null` → `N/A` |