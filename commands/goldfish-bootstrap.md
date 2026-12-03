---
description: Auditar la documentación de un árbol de directorios: qué falta, qué miente y qué está obsoleto. Usa verify.py para medir y codebase-details para contrastar, en vez de generar contratos como hace egm-bootstrap. Adapta la idea de upstream al ciclo que ya tenemos.
argument-hint: <directorio> [--escribir] [--max-dirs N] [--incremental]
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
  escritura opcional de lo que falte.

## Entradas

- **`Path`** — raíz del árbol. Si no viene, pídela y termina el turno.
- **`Escribir`** — opcional. Si viene, además de auditar, **reescribe** los
  README que estén mal (ver Paso 5). Por defecto solo audita.
- **`MaxDirs`** — opcional, por defecto **15**. Tope de directorios con código
  auditados en esta ronda. Si el árbol tiene más, se auditan los primeros N por
  orden BFS y se informa cuántos quedaron pendientes.
- **`Incremental`** — opcional. Si viene, usa el cache `.goldfish/bootstrap-cache.json`
  para saltar directorios cuyo código no cambió desde la última auditoría
  (comparando `git status` + mtime de ficheros fuente). Útil en CI o árboles
  grandes.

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
   - **Generados**: dirs con salida de build (`dist/`, `build/`, `target/doc/`,
     `*.generated.*`) o docs autogeneradas (OpenAPI, GraphQL introspection).
     Se auditan aparte: su "verdad" es el generador, no el código a mano.

4. Ignora los directorios sin código y sin subdirectorios con código.
5. **Detecta monorepos**: si hay `package.json` con `workspaces`, `Cargo.toml`
   con `workspace`, `go.work`, `pom.xml` con `modules`, o `pyproject.toml` con
   `tool.hatch.projects`, marca cada paquete como unidad de auditoría
   independiente (tienen su propio README y tests).

## Paso 2 — Auditar cada directorio con código

Por cada directorio, en orden BFS:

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
4. **Comprueba cobertura inversa**: ¿el README menciona los símbolos públicos
   principales del directorio? Lo que el código expone y el README no dice
   es deriva inversa.
   - **Definición de "símbolo público principal"**: todo lo exportado desde el
     punto de entrada del directorio (`lib.rs`, `index.ts`, `main.go`, `__init__.py`,
     `mod.rs`, `package.json#exports`, etc.) y todo lo referenciado desde
     fuera del directorio (grepeo de `import … from "…/dir/` o `use crate::dir::`).
5. **Comprueba referencias cruzadas**: si el README enlaza a símbolos en
   otros directorios (p.ej. `../otro-modulo/README.md#funcion`), verifica que
   el símbolo existe en el destino. Enlace cruzado roto → hallazgo.

## Paso 3 — Consolidar

El sintetizador agrupa por directorio y por severidad:

- 🔴 **Blocker** — el README afirma algo que el código contradice (`FALSE`).
- 🟡 **Major** — falta un símbolo público importante; el README está obsoleto
  (`STALE`); el README existe pero no describe nada del directorio; enlace
  cruzado roto que era la única ruta al símbolo.
- 🟢 **Nit** — desajustes de formato, enlaces sueltos, orden; enlace cruzado
  roto con alternativa disponible.

## Paso 4 — Informe

Un artefacto: `goldfish_bootstrap_report.md`.

```markdown
# Cobertura documental

- Árbol: `<ruta>`
- Directorios con código: <n> (de <m> totales)
- Auditados en esta ronda: <n> (pendientes: <n>)
- Con README: <n> · Sin README: <n>
- README con afirmaciones falsas: <n>
- Cache incremental: <sí/no> (directorios saltados: <n>)

## Por directorio
| Directorio | README | Hallazgos | Bloqueantes | Símbolos públicos | Cubiertos |
|---|---|---|---|---|---|

## Hallazgos
| Severidad | Directorio | Qué pasa | Evidencia |
|---|---|---|---|

## Prioridad de escritura
| Orden | Directorio | Motivo (una línea) | Símbolos sin documentar |
|---|---|---|---|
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
6. **Actualiza el cache incremental** (`.goldfish/bootstrap-cache.json`) con
   el hash del directorio tras escritura exitosa.

## Paso 6 — Comprobación de enlaces

Para cada README escrito o existente, comprueba que sus enlaces relativos
apuntan a ficheros que existen. Enlace roto → hallazgo `🟢 Nit` (o `🟡 Major`
si el enlace era la única forma de llegar al símbolo).

Incluye enlaces a:
- Otros READMEs del árbol (`../otro/README.md`)
- Ficheros de código citados (`src/lib.rs#L42`)
- Documentación externa si el README la referencia (marca como `external`,
  no la verifiques aquí)

## Paso 7 — READMEs de índice / visión general

Si el árbol tiene un README en la raíz (o en `docs/`, `README.md` principal):
1. Audítalo igual que los demás, pero su "interfaz pública" son los
   **subdirectorios con código** que referencia.
2. Hallazgo `Major` si el README raíz lista un subdirectorio que no existe,
   o no lista uno que sí existe y tiene código.
3. Hallazgo `Nit` si el orden o la descripción no coincide con la realidad.

## Prohibiciones

Nada de lisonja. Ni adverbios decorativos. Ni disculpas. Crítica primero. Un
artefacto por entrega. No escribas código. No hagas commits: los cambios los revisa y versiona el
operador. Ni términos internos sin traducir en mensajes al operador: esa voz
la fija `~/.config/opencode/goldfish/voz-operador.md`.

## Notas de implementación

- **Ejecución paralela**: los directorios son independientes; usa subagentes
  `goldfish-codebase-details` en paralelo (máx. 4 a la vez) para no desbordar
  el buffer.
- **Cache incremental**: archivo `.goldfish/bootstrap-cache.json` con estructura:
  ```json
  { "dir/path": { "hash": "sha256-de-fuentes", "auditado": "2026-11-18T10:00:00Z", "hallazgos": 3 } }
  ```
  El hash cubre todos los ficheros fuente del directorio (extensiones del Paso 1).
  Si `git status` muestra cambios o el hash difiere, re-audita.
- **Salida de verify.py**: el código de salida 1 = hay `FALSE`. Úsalo como
  señal binaria en CI: `goldfish-bootstrap --max-dirs 0` (solo cache) + código
  de salida = gate rápido.
