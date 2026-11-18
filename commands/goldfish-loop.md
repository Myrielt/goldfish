---
description: Iterar revisión y corrección hasta que el documento converja. Cada ronda vuelve a revisar con revisores frescos, aplica solo lo que el operador aprueba, y se detiene por convergencia, tope o churn. Adapta a nuestro ciclo el driver de iteración de EGM (egm-review-loop), usando verify.py como indicador de verdad.
argument-hint: <ruta-del-documento> [--max-rondas N] [--context "fichero,directorio"]
subtask: false
---

# /goldfish-loop — afinar un documento hasta que converja

Una pasada de `/goldfish` da una foto. Este comando da la película: repite
revisión y corrección hasta que el documento deja de encontrar fallos que
importan.

Cada ronda es **revisión fresca** (revisores sin historial de la ronda anterior,
para que no se repitan ni se confirmen entre ellos), **aplicación de lo
aprobado**, y **re-verificación contra la máquina**.

## Diferencia con `/goldfish`

`/goldfish` = una pasada con 5 fases, tope de 1 re-auditoría por fase.
`/goldfish-loop` = el ciclo completo: revisión → resolución → ronda siguiente,
hasta converger. Un `/goldfish` limpio no garantiza que el documento esté
convergido: los revisores de una ronda pueden no haber tocado un ángulo que otro
revisor de la ronda siguiente sí verá.

## Entradas

- **`TargetFile`** — el documento a afinar. Si no viene, pídelo y termina el turno.
- **`MaxRondas`** — opcional, por defecto **5**. Tope duro.
- **`GoldfishContext`** — opcional, lista de lectura para la línea base.

## Estado del ciclo

Un único fichero de estado, escrito al inicio y reescrito en cada ronda:

```
.goldfish/loop_state.json
```

Contiene: `ronda_actual`, `max_rondas`, `rango_objetivo`, `hallazgos_settled`,
`fixes_aplicados`, `historial` (por ronda: revisores ejecutados, hallazgos por
severidad, `limpia: sí/no`) y `fase: review|resolve|espera`.

Este fichero es la **memoria del ciclo**. Sin él, una ronda no sabe qué se
resolvió antes y reabre lo ya arreglado.

## Paso 1 — Preparar

1. Si no hay `TargetFile`, pídelo en texto plano (una pregunta) y termina.
2. Crea `.goldfish/` si no existe (no ensucies el árbol del proyecto con
   artefactos sueltos).
3. **Re-resolución incondicional del rango**: lee el documento y localiza el
   bloque objetivo. Si el documento tiene `## Detailed Implementation Plan`, el
   rango objetivo por defecto es el bloque completo; si el operador pidió
   "solo el plan", es el `DetailedRange`. **Repite esto antes de cada ronda**:
   entre rondas el documento cambia y las líneas se desplazan. Nunca uses
   números de línea cacheados de la ronda anterior.
4. Si `GoldfishContext` no viene dado, usa los ficheros enlazados del documento
   (relativos, dentro del árbol del proyecto) y pregunta solo por los que
   queden fuera o sean URL.

## Paso 2 — Ronda de revisión

En cada ronda, despacha revisores frescos con el mismo protocolo de `/goldfish`
(fases 5–9: zoom-out, comprensión, crítica, zoom-out intermedio, disposición),
**más el contrainterrogatorio** al final.

Tres reglas de reparto, heredadas de `/goldfish`:

- Fase 0 — `verify.py` antes de nada. Sus filas `FALSE`/`STALE`/`VERIFIED` son
  hechos: **no se reabren** en fases siguientes.
- Fase 6 (comprensión) **sin sintetizador**: el parafraseo debe llegar íntegro.
- Un revisor que caduca, falla o no devuelve informe → reintento **una vez**;
  si vuelve a fallar, estado `not run`. Nunca cuentes "revisó y no encontró nada".

**Sobre los revisores de la ronda anterior**: no les pases sus hallazgos previos.
Si un revisor sabe qué encontró la otra vez, deja de buscar y empieza a
defender. Solo recibe el documento, el rango y el contexto.

El revisor `goldfish-codebase-details` es el que contrasta las afirmaciones
con el código real (`file:line`). Es el único que puede cerrar una afirmación
`UNVERIFIABLE` de la Fase 0: si dice que el símbolo no existe, cierra.

**Artefacto de la ronda**: tras el contrainterrogatorio, escribe
`goldfish_verdict.md` con el mismo formato que la Fase 11 de `/goldfish`:
hechos medidos + supervivientes numerados + refutados con su razón. Es lo que
consume `/goldfish-resolve`. Sin ese fichero, la ronda no puede pasar a la
fase de resolución en otra sesión.

## Paso 3 — Consolidar y contrastar con el estado

El sintetizador produce `consolidated_review_report.md` de la ronda. Antes de
resolver, contrasta cada hallazgo contra `loop_state.json`:

| Situación | Qué hacer |
|---|---|
| Mismo ámbito y misma idea que un hallazgo **settled** | No lo reabras. Queda en la lista de settled. |
| Mismo ámbito que un **fix ya aplicado** en una ronda anterior | Es **churn**: el arreglo no cuajó o alguien lo reintrodujo. Se reabre y se avisa. |
| Hallazgo nuevo | Entra en la lista de la ronda. |

Añade a `hallazgos_settled` todo hallazgo que el operador decida no tocar
(contestado, escalado o declinado). Un settled no se vuelve a discutir.

## Paso 4 — Resolver

Ejecuta el protocolo de `/goldfish-resolve` **dentro de esta ronda**:

- Clasifica cada hallazgo: `CONTEST` · `ESCALATE` · `PROPOSE FIX` · `DECLINE`.
- **Una compuerta de aprobación por ronda**: el operador ve la lista de
  `PROPOSE FIX` de la ronda y aprueba cuáles se aplican. Una pregunta, con la
  opción de aprobar todos.
- Aplica los aprobados **uno a uno**, y después de cada uno **vuelve a
  verificar**:

  ```bash
  python3 ~/.config/opencode/goldfish/verify.py "$TargetFile" --json /tmp/goldfish_loop.json
  ```

  Si el contador de `FALSE` **no baja**, el arreglo no es un arreglo: revierte
  ese cambio antes de seguir con el siguiente. Nunca acumules estado roto.

- Actualiza `fixes_aplicados` con (ámbito, descripción corta, ronda).

## Paso 5 — Evaluar la ronda

Con la lista de esta ronda y el estado, decide:

- **Limpia**: ningún revisor/reportó un Blocker ni un Major que no esté
  settled. Los Nit no bloquean. Si algún revisor quedó `not run`, la ronda
  **no** es limpia (no sabemos qué no vio).
- **Convergida**: **dos rondas limpias consecutivas**. Una sola ronda limpia
  no cuenta: el siguiente revisor puede encontrar otro hueco.
- **Churn**: hay un hallazgo nuevo en el ámbito de un fix ya aplicado. Se
  reabre y se avisa al operador.

## Paso 6 — Decidir

| Situación | Acción |
|---|---|
| Convergida (2 limpias) | Termina. Escribe el informe final. |
| Ronda sucia y `ronda_actual < MaxRondas` | Pide confirmación: `otra ronda` / `aceptar y seguir` / `volver a redactar`. |
| Se alcanza `MaxRondas` | Termina con los hallazgos abiertos listados por severidad. Pregunta: `aceptar y seguir` / `una ronda más` / `volver a redactar`. |
| Churn detectado | Termina la ronda y **avisa**: el arreglo anterior no cuajó. Pregunta qué hacer. |

Las opciones de esas confirmaciones se redactan en la voz al operador
(`~/.config/opencode/goldfish/voz-operador.md`): la consecuencia de cada una primero.

**Turn-taking**: al terminar una ronda, **para**. No empieces la siguiente sin
que el operador lo pida. Preguntar al final de cada ronda es lo que hace que
el ciclo sea supervisable; un loop que se auto-continúa hasta "converger" se
pasa de listo. El mensaje de fin de ronda cumple la voz al operador: qué vio
la ronda (traducido), qué se aplicó y la decisión.

## Paso 7 — Informe final

Un artefacto: `docs/auditorias/goldfish-loop-<tema>-<fecha>.md` (la convención
de AGENTS.md; `goldfish_loop_report.md` en el directorio de trabajo queda como
copia de la ronda, no como el informe). Ese fichero es además la **evidencia de
aprobación** que consume `/hands`: las manos arrancan con
`--approved docs/auditorias/goldfish-loop-<tema>-<fecha>.md`, y sin ese
artefacto no hay puerta registrada.

```markdown
# Resultado del ciclo

- Documento: `<ruta>`
- Rondas: <n> (máx. <MaxRondas>)
- Estado: convergido | tope alcanzado | churn | halting del operador

## Por ronda
| Ronda | Revisores | Blocker | Major | Nit | Limpia | Cambios aplicados |
|---|---|---|---|---|---|---|

## Hallazgos abiertos
| Severidad | Ámbito | Qué falta | Por qué sigue abierto |
|---|---|---|---|

## Hallazgos refutados
(los que el contrainterrogatorio derribó, con la razón)

## Aceptados como riesgo
(los settled: decididos no tocar)
```

Cierra con el delta medido: `FALSE: <inicial> → <final>`.

## Cierre — estado del flujo

El informe del ciclo es el último artefacto, no el último acto. Corre
`git status --short` y `git log --oneline @{u}..`: si el working tree está sucio,
el ciclo no cierra limpio. Commitea lo del ciclo (aprobación genérica del
operador, 2026-11-13). Si tocaste el kit (`~/goldfish`), reinstala con
`~/goldfish/install.sh` y comprueba con `doctor`. El push se reporta y espera:
nunca es automático.

## Prohibiciones

Nada de lisonja. Ni adverbios decorativos. Ni disculpas. Crítica primero. Un
artefacto por entrega, nunca un volcado al chat. No apliques nada sin la
aprobación del operador. Ni vocabulario interno sin traducir en mensajes al
operador: esa voz la fija `~/.config/opencode/goldfish/voz-operador.md`.
