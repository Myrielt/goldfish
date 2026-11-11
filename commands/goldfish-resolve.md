---
description: Resolver los hallazgos de una revisión. Cada hallazgo se clasifica en CONTEST, ESCALATE, PROPOSE FIX o DECLINE, se aplican solo los aprobados por el operador y se re-verifica. Cierra el ciclo que EGM llama egm-resolve.
argument-hint: <hallazgos.md | consolidated_review_report.md>
subtask: false
---

# /goldfish-resolve — cerrar el ciclo

Toma los hallazgos de una revisión y los convierte en acciones. Corre en el
contexto del Elefante (quien escribió el documento), no en uno fresco.

## Entradas

- `TargetFile` — el documento revisado (si no viene, pregunta).
- `FindingsList` — los hallazgos consolidados (si no viene, pregunta la ruta).

## Paso 1 — Clasificar cada hallazgo

Exactamente una categoría por hallazgo:

* **CONTEST** — la crítica es inexacta o se basa en un malentendido del código.
  Exige evidencia que el revisor pudiera leer: un fichero y un símbolo, o una
  decisión registrada en el documento.
* **ESCALATE** — la crítica es inexacta pero la evidencia está fuera de todo
  fichero que el revisor pudiera leer (una convención de equipo, una decisión
  verbal). Dilo. No lo arregles. Entrégaselo al usuario.
* **PROPOSE FIX** — la crítica es válida. Define el reemplazo textual exacto o el
  ajuste estructural.
* **DECLINE** — es un Nit. Regístralo, no lo arregles. (Puedes usar PROPOSE FIX
  para un Nit si el arreglo lo merece.)

## Reglas de clasificación (no negociables)

* **Una contestación debe ser comprobable.** "Era intencional" no es evidencia. Si
  no puedes citar evidencia que el revisor pudiera leer, usa ESCALATE o PROPOSE
  FIX.
* **No añadas contexto para complacer a un revisor.** Añádelo cuando un lector
  humano lo necesite. Si solo lo necesita un subagente de contexto cero, usa
  ESCALATE.
* **No contests un hueco de comprensión.** Si un lector fresco no siguió el
  documento, el documento le falta contexto.
* **No cambies una severidad.** Si crees que un Blocker es un Nit, contéstalo con
  la razón.
* **Tú escribiste el documento.** Que quieras contestar no es prueba de que el
  revisor se equivoque.

## Paso 2 — Comprueba contra la máquina

Antes de proponer nada, compara los hallazgos con las filas `FALSE`/`VERIFIED`
del informe determinista. Un hallazgo que las contradice está mal: se contesta
con la fila como prueba.

## Paso 3 — Aplicar, uno a uno, verificando

Por cada `PROPOSE FIX` aprobado:

1. Aplica el cambio.
2. **Vuelve a verificar inmediatamente**:
   `python3 <repo>/.goldfish/verify.py "$TargetFile" --json /tmp/g.json`
   El contador de `FALSE` debe bajar. Si no baja, el arreglo no es un arreglo.
3. Nunca acumules estado roto: un arreglo que no baja el contador se revierte
   antes de seguir.

## Paso 4 — Informe

Escribe `goldfish_review_report.md`:

```markdown
| Hallazgo | Severidad | Categoría | Evidencia | Estado |
|---|---|---|---|---|
| … | 🟡 Major | PROPOSE FIX | crates/x.rs:120 | aplicado |
| … | 🔴 Blocker | CONTEST | fichero:símbolo | rechazado por el autor |
| … | 🟢 Nit | DECLINE | — | registrado |
| … | 🟡 Major | ESCALATE | fuera del repo | pendiente de decisión humana |
```

Cierra con el delta: `FALSE: N → M`.

## Prohibiciones

Sin lisonja. Sin disculpas. Sin "(Recomendado)". Crítica primero. Un artefacto por
entrega.
