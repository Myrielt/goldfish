# Troubleshooting — Códigos de salida + Fix

## hands-run.py

| Exit | Causa | Fix |
|------|-------|-----|
| 0 | OK | — |
| 1 | FALSE en gate / validación fallida / subagente rc≠0 | Ver salida `verify-hands` / logs subagente |
| 2 | DERIVA Norte / run `escalado_operador` / merge revertido | Revisar invariantes Norte / gate agregado / `git reset --hard` ejecutado |
| 124 | Timeout (subagente 900s, merge 300s) | Aumentar `--max-steps` / `--agent-timeout` / dividir tarea |
| 127 | Error ejecución (cmd no encontrado, permision denied) | Ver `opencode` en PATH / worktree existe / env vars |

## Errores frecuentes

### "terreno no encontrado"
```bash
# Ver catálogo
ls .opencode/reference/terrenos/
# Usar nombre exacto o ruta absoluta
hands-run.py start x --terreno rust-mi-proyecto
# o
hands-run.py start x --terreno /abs/path/terreno.json
```

### "plan inválido: version del plan debe ser 1 o 2"
```yaml
# Corregir version en plan.yaml
version: 2  # no 1, no "2"
```

### "id duplicado: modulo-a"
```yaml
# IDs únicos en tasks[]
tasks:
  - id: modulo-a
  - id: modulo-b  # no repetir
```

### "ciclo en dependencias"
```yaml
# Kahn detecta ciclos; romper:
tasks:
  - id: a; dependencias: [b]
  - id: b; dependencias: [a]  # ← ciclo
# Fix: quitar dependencia circular o reordenar
```

### "partición de toca en subagentes no cubre todos los elementos"
```yaml
# En plan v2, union(subagentes[].toca) debe == tarea.toca
tarea:
  toca: [a.rs, lib.rs]
  subagentes:
    - id: x; toca: [a.rs]  # falta lib.rs
# Fix: cubrir todos en subagentes
```

### "base_commit no disponible para revert"
- `start` guarda `base_commit` del `git rev-parse <base>`
- Si worktree se borró manualmente, `merge` no puede revertir
- Fix: no borrar worktrees manualmente; usar `merge` que limpia

### "worktree ya existe / missing but already registered"
```bash
# Limpiar worktrees huérfanos
git worktree list | grep <tema>
git worktree remove --force <path>
git worktree prune
git branch -D feat/<tema>*
```

### "Agent not found: general"
```bash
# Ver agentes disponibles
ls .opencode/agents/
# Usar agente existente o crear
```

### "Insufficient balance / quota" (opencode)
- Modelo de pago sin créditos
- Usar modelo gratuito: `--model nvidia/stepfun-ai/step-5-preview`
- Ver `.config/opencode/model-assignment.json` para fallbacks

### "CARGO_TARGET_DIR not found" en runtime_freshness
```bash
# Aislamiento activa CARGO_TARGET_DIR por subagente
# Verificar que existe:
ls /ruta/worktree/target/
# Si no, cargo build no corrió
```

### "psutil not found" (backpressure)
```bash
pip install psutil
# O desactivar backpressure: --cpu-limit 0 --ram-limit 0
```

---

## verify-hands.py

| Exit | Causa |
|------|-------|
| 0 | 0 FALSE |
| 1 | ≥1 FALSE |
| 124 | Timeout (suite, type_check) |
| 127 | Error ejecución |

### "terreno no encontrado"
```bash
# Igual que hands-run.py
```

### "suite_corrida: log ausente"
```bash
# Generar log antes
make test-domain > /tmp/test.log 2>&1
verify-hands.py --test-log /tmp/test.log
```

### "type_check falló (rc=124)"
- Timeout 180s en `cargo check`
- Fix: `cargo build` previo para calentar cache, o aumentar timeout en código

### "no_toca: base_commit no disponible"
- Ejecutar `merge` (tiene base_commit) no `verify` directo
- O pasar `--base-commit <sha>` manualmente

---

## Logs útiles
```bash
# Último run
ls -lt .goldfish/runs/*.json | head -5

# Ver estado run
hands-run.py status <tema>

# Ver evidencia tarea
cat .goldfish/runs/<tema>.evidencia.<id>.json | jq .

# Ver progreso JSONL
cat .goldfish/runs/<tema>/progreso.jsonl | jq .

# Ver logs subagente
cat .goldfish/runs/<tema>.evidencia.<tarea>.<n>.json | jq .
```