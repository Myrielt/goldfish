# /hands — Kit de orquestación de agentes

## Instalación
```bash
# En tu repo destino
cp -r /ruta/kit/.opencode/scripts/hands*.py /ruta/kit/.opencode/reference/ .opencode/
```

## Comandos (CLI.md generado)
```
hands-run.py start <tema> --design <ruta> --approved <txt> [--plan <yaml>] --terreno <nombre>
hands-run.py task <tema> <id> --estado done|fail [--nota <txt>]
hands-run.py verify <tema> [--test-log <ruta>] [--migrations-applied <n>]
hands-run.py merge <tema> --plan <yaml> [--test-log <ruta>]
hands-run.py dispatch <tema> --tarea <id> [--subagentes N] [--ejecutar] [--aislamiento] [--reintentar N]
hands-run.py review <tema> --tarea <id> [--revisores lint,tester,security-auditor]
hands-run.py status <tema>
hands-observer.py [--write] [--json]
measure-baseline.py [--runs N] [--out <json>]
```

## Exit codes
| Code | Significado |
|------|-------------|
| 0    | OK |
| 1    | FALSE en gate / error validación / subagente falló |
| 2    | DERIVA Norte / run escalado_operador / merge revertido |
| 124  | Timeout |
| 127  | Error ejecución (cmd no encontrado, etc.) |

## Estructura de estado
```
.goldfish/
├── runs/
│   ├── <tema>.json           # Estado principal
│   ├── <tema>.verify.json    # Salida verify-hands
│   ├── <tema>.evidencia.<id>.json
│   ├── <tema>.subagentes.json
│   └── <tema>/progreso.jsonl # JSONL eventos (Etapa 4)
├── worktrees/                # Worktrees git (se borran en revert)
└── subagentes/               # Agentes temporales generados
```

---

## Quickstart (copia-y-pega)
```bash
# 1. Terreno (una vez por repo)
cat > .opencode/reference/terrenos/mi-proyecto.json <<'EOF'
{"version":2,"nombre":"mi-proyecto","raiz":"/ruta/repo",
 "fuentes":{"extensiones":[".rs"],"glob":"crates/**/*.rs"},
 "suite":{"comando":"cargo test","patrones":["test result: (?P<estado>\\w+)\\. (?P<passed>\\d+) passed; (?P<failed>\\d+) failed"]},
 "test_mapping":{"patron":"crates/domain/**/*.rs","filtro":"test result: ..."},
 "type_check":{"comando":"cargo check --workspace --all-targets","directorio":"."},
 "impresion_prohibida":{"ambito":"crates/**/*.rs","patron":"println!|eprintln!","excluir":["/tests/"]}}
EOF

# 2. Plan v2
cat > plan.yaml <<'EOF'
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
EOF

# 3. Flujo
.opencode/scripts/hands-run.py start mi-run --design docs/design.md --approved "ok" --plan plan.yaml --terreno mi-proyecto
.opencode/scripts/hands-run.py dispatch mi-run --tarea modulo-dominio --ejecutar --model nvidia/stepfun-ai/step-5-preview --aislamiento --reintentar 2
.opencode/scripts/hands-run.py task mi-run modulo-dominio --estado done
.opencode/scripts/hands-run.py verify mi-run --test-log /tmp/test.log
.opencode/scripts/hands-run.py merge mi-run --plan plan.yaml --test-log /tmp/test.log
.opencode/scripts/hands-run.py review mi-run --tarea modulo-dominio
.opencode/scripts/hands-observer.py --write
```

---

## Referencias
- `PLAN.md` — Schema v2 + ejemplo canónico
- `GATES.md` — verify-hands: partial/aggregate, checks, exit codes
- `OBSERVABILITY.md` — progreso.jsonl, hands-observer, 7 métricas
- `TERRENOS.md` — Descriptores por stack
- `ADR/` — Decisiones (001-baseline-first, 002-dispatch, ...)