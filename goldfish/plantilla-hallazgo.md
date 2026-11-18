# Contrato de hallazgo — fuente única

**Dueño de este contrato.** Los campos obligatorios y los topes de un hallazgo
Goldfish viven **aquí y solo aquí**. Ninguna lente, ningún sintetizador y ningún
informe los repite ni los cambia: si un fichero de `.opencode/agents/` enuncia
un techo propio, es deriva y debe corregirse para apuntar a este fichero.

Ámbito: todo informe que el protocolo Goldfish produzca —revisión de una pasada,
ronda de `/goldfish-loop`, veredicto o brief de concepto— y el artefacto de
ejecución de `/hands`, que usa estos mismos campos y topes sin redefinirlos.
La cara visible de todo esto —mensajes y preguntas al operador— la fija
`.opencode/goldfish/voz-operador.md`.

## Campos obligatorios por hallazgo

| Campo | Qué pone | Por qué existe |
| --- | --- | --- |
| **Severidad** | 🔴 Blocker · 🟡 Major · 🟢 Nit | ordena la lectura |
| **Ámbito** | sección o rango del documento, con `file:line` si el hallazgo es de código | sin ámbito no hay dónde mirar |
| **Discrepancia** | la brecha concreta, en una frase | lo que está mal |
| **Fundamento** | la razón objetiva, con la prueba (`file:line`, comando, medición) | por qué es cierto |
| **Efecto** | **qué se rompe o qué no se puede hacer** si no se corrige | es el campo que faltaba: sin él, dos de cada tres hallazgos no se parafrasean sin abrir el repo |
| **Acción** | el verbo con dueño: *sustituir X por Y*, *añadir la fila*, *decidir entre A y B* | es el campo que convierte el informe en trabajo |

Los dos últimos son obligatorios desde 2026-11-12. Un hallazgo sin Efecto o sin
Acción se devuelve al revisor: el sintetizador no lo emite.

## Topes

- **60 palabras por hallazgo**, contando Discrepancia, Fundamento, Efecto y
  Acción.
- **1.000 tokens por informe**, con la tabla de revisores y el desglose por
  severidad incluidos.
- Sin hallazgos, una línea que lo diga. Nunca relleno.

## Reglas de higiene (se mantienen)

- Revisor fallido, caducado o sin informe ≠ cero hallazgos: estado `not run`.
- Deduplicar por (ámbito, idea): un hallazgo que ven dos lentes es **uno** con
  dos lentes.
- Agrupar por severidad, Blocker primero.
- Un fichero ausente del disco es FANTASMA y se marca; un fichero que sí existe
  no se puede presentar como inexistente. Antes de escribir «no existe», `ls`.
- Una ronda que rompa una invariante del Norte lo declara con su **peso de
  deriva** —invariantes violadas, cada una nombrada con el cambio y la ronda— y
  el ciclo para hasta que el operador resuelva. Mutar la intención en silencio
  es defecto del ciclo, igual que la compactación muda: el cambio puede hacerse,
  no puede esconderse.

## Puerta de redundancia (qué se consulta antes de emitir)

`.opencode/goldfish/learned.json`, versionado y consumido por el sintetizador
antes de emitir. Un hallazgo cuyo (ámbito, patrón) esté **asentado** no se
reabre: se lista al final como «ya decidido» con una línea. Un hallazgo cuyo
patrón esté **promocionable** (≥3 aplicaciones) se marca para el operador.
`learned.json` lo regenera `python3 .goldfish/verify.py --learn` sobre
`.opencode/goldfish/journal.jsonl`, y esa escritura queda copiada en
`.goldfish/` para el ciclo en curso.
