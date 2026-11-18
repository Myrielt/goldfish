---
description: Auditar la documentación de un árbol de directorios: qué falta, qué miente y qué está obsoleto. Usa verify.py para medir y codebase-details para contrastar, en vez de generar contratos como hace egm-bootstrap. Adapta la idea de upstream al ciclo que ya tenemos.
argument-hint: <directorio> [--escribir] [--max-dirs N]
subtask: false
---

# /goldfish-bootstrap — auditar la documentación de un árbol

**Esto no genera contratos.** Upstream (`egm-bootstrap`) genera README de
"Peanuts" y "Hay" por todo el árbol. Nosotros no lo hacemos: nuestro
`verify.py` + `goldfish-codebase-details` ya miden lo que el código dice, y
generar README sintéticos sobre un árbol real produce documentación que describe
la estructura en vez de los contratos, y hay que mantenerla.

Lo que sí hacemos es **auditar la documentación que ya existe** y decir qué
falta, qué miente y qué está viejo. Es la misma pregunta que
`/goldfish-drift` pero con alcance de árbol y con un veredicto por directorio.

## Diferencia con `/goldfish-drift`

- `/goldfish-drift <dir>` audita **documentos contra código** y produce un
  informe de diferencias. Es el detector.
- `/goldfish-bootstrap <dir>` audita **el árbol entero**: qué directorios con
  código carecen de documentación, qué README existen pero están incompletos, y
  qué afirmaciones del árbol no cuadran. Es el diagnóstico de cobertura, con
  optionally escritura de lo que falte.

## Entradas

- **`Path`** — raíz del árbol. Si no viene, pídela y termina el turno.
- **`Escribir`** — opcional. Si viene, además de auditar, **reescribe** los
  README que estén mal (ver Paso 5). Por defecto solo audita.
- **`MaxDirs`** — opcional, por defecto **15**. Tope de directorios por ronda.

## Compuerta de seguridad

Si el árbol tiene **más de 15 directorios con código**, **para y pregunta**
antes de seguir. Una pregunta, con opciones: `seguir con el árbol completo` /
`limitar a <N> directorios` / `cancelar`. Las opciones van en la voz al
operador (`~/.config/opencode/goldfish/voz-operador.md`), con la consecuencia de cada
una.

No es un capricho: por encima de ese tamaño el trabajo se reparte entre
subagentes y cada uno ve una parte. El operador tiene que saber que eso va a
pasar.

## Paso 1 — Mapear el árbol

Recorre **por niveles (BFS)**, nunca con un `find` recursivo: en un árbol
grande, el `find` desborda la salida y pierdes el mapa.

1. Un directorio por visita. Ignora: `.git`, `node_modules`, `target`, `dist`,
   `build`, `venv`, `__pycache__`, `.venv`, y cualquier directorio oculto salvo
   `.opencode`.
2. Lee `.gitignore` si existe y salta lo que ignore.
3. Clasifica cada directorio:
   - **Con código**: tiene ficheros fuente directamente (extensiones
     reconocibles: `.rs .py .ts .tsx .js .jsx .go .java .kt .rb .php .c .cpp
     .h .hpp .sql .proto .graphql .tf .swift`).
   - **Sin código**: es un contenedor. Hereda el contrato de sus hijos.
   - **Solo tests**: dirs tipo `tests/`, `testing/`, `testdata/` o donde solo
     haya ficheros `*_test.*`, `*Test.*`, `test_*.*`, `*.spec.*`. Se documentan
     aparte o se saltan; pregunta si hay duda.

4. Ignora los directorios sin código y sin subdirectorios con código.

## Paso 2 — Auditar cada directorio con código

Por cada directorio, en orden:

1. **¿Existe README?** Si no → hallazgo `falta README`. No lo escribas todavía
   ( Paso 5 ).
2. **Si existe**: léelo y extrae sus afirmaciones verificables (ficheros,
   símbolos, endpoints, tablas, números, comandos).
3. **Contrasta contra la realidad** con dos fuentes:
   - `verify.py` en modo documento, contra el README de ese directorio:
     ```bash
     python3 <verify.py> "<dir>/README.md" --json /tmp/gf_boot.json
     ```
     (<verify.py> se resuelve como en el paso 1 de /goldfish-verify: el del
     port, no una copia local.)
     Las filas `FALSE` y `STALE` son hallazgos medidos.
   - `goldfish-codebase-details` sobre el README y el directorio: extrae los
     símbolos públicos reales (ficheros, funciones, structs, rutas, tablas) con
     `file:line`, y contrasta. Este revisor **no opina**: verifica.
4. **Comprueba cobertura**: ¿el README menciona los símbolos públicos
   principales del directorio? Lo que el código expone y el README no dice
   es deriva, en sentido inverso al habitual.

## Paso 3 — Consolidar

El sintetizador agrupa por directorio y por severidad:

- 🔴 **Blocker** — el README afirma algo que el código contradice (`FALSE`).
- 🟡 **Major** — falta un símbolo público importante; el README está obsoleto
  (`STALE`); el README existe pero no describe nada del directorio.
- 🟢 **Nit** — desajustes de formato, enlaces sueltos, orden.

## Paso 4 — Informe

Un artefacto: `goldfish_bootstrap_report.md`.

```markdown
# Cobertura documental

- Árbol: `<ruta>`
- Directorios con código: <n> (de <m> totales)
- Con README: <n> · Sin README: <n>
- README con afirmaciones falsas: <n>

## Por directorio
| Directorio | README | Hallazgos | Bloqueantes |
|---|---|---|---|

## Hallazgos
| Severidad | Directorio | Qué pasa | Evidencia |
|---|---|---|---|

## Prioridad de escritura
(orden de directorios por los que más merece la pena escribir un README,
con el motivo en una línea)
```

La entrega al operador cumple `~/.config/opencode/goldfish/voz-operador.md`: ruta del
informe y traducción en 3-5 líneas.

## Paso 5 — Escribir lo que falta (solo con `--escribir`)

Para cada directorio **sin README**, y solo si el operador lo aprueba:

1. Redacta el README **desde el código**, no desde el nombre del directorio.
   Antes, `goldfish-codebase-details` te da la lista real de símbolos con
   `file:line`.
2. Estructura mínima, sin adornos:
   ```markdown
   # <nombre del componente>

   ## Qué hace
   (una frase)

   ## Interfaz pública
   | Símbolo | Tipo | Dónde | Qué garantiza |
   |---|---|---|---|

   ## Invariantes
   (lo que el código garantiza, con cita `file:line`)

   ## Efectos secundarios
   (lo que muta: base de datos, ficheros, colas. Con cita.)

   ## Verificación
   (el comando de test del repo: `cargo test`, `pytest`, `npm test`…)
   ```
3. **Sin afirmaciones que el código no respalde.** Cada fila de la tabla
   lleva su `file:line`. Si no lo puedes citar, no lo escribas.
4. **No toques un README existente** salvo que su afirmación sea falsa: en ese
   caso, corrige la afirmación y anótalo en el informe. Si el README lo escribió
   una persona y contradice al código, eso es una decisión del operador, no
   tuya: marca el hallazgo y **no lo sobrescribas** sin que lo apruebe
   explícitamente.
5. **Después de escribir**, pasa el README nuevo por `verify.py`. Si sale
   `FALSE`, el README que acabas de escribir es falso: corrígelo antes de
   seguir. Un README generado que miente es peor que no tener README.

## Paso 6 — Comprobación de enlaces

Para cada README escrito o existente, comprueba que sus enlaces relativos
apuntan a ficheros que existen. Enlace roto → hallazgo `🟢 Nit` (o `🟡 Major`
si el enlace era la única forma de llegar al símbolo).

## Prohibiciones

Nada de lisonja. Ni adverbios decorativos. Ni disculpas. Crítica primero. Un
artefacto por entrega. No escribas código. No hagas commits: los cambios los revisa y versiona el
operador. Ni términos internos sin traducir en mensajes al operador: esa voz
la fija `~/.config/opencode/goldfish/voz-operador.md`.
