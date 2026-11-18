---
description: Detectar deriva entre documentos y código en un directorio entero. Reporta SOLO las diferencias, nunca lo que coincide. Portado fiel de egm-drift-report, con la fase determinista como prefiltro.
argument-hint: <directorio-de-documentos>
agent: goldfish-synthesizer
subtask: true
---

# /goldfish-drift — deriva doc ↔ código

Cuando el usuario pida detectar deriva entre una carpeta de diseños/READMEs y el
código, el objetivo es encontrar **todos** los puntos en los que el código divergió
de lo que los documentos describen.

## Paso 0 — Prefiltro determinista `[+]`

```bash
python3 ~/.config/opencode/goldfish/verify.py --dir <directorio> --json /tmp/drift.json
```

Esto ya mide, sin gastar tokens: rutas citadas que no existen, variables de
entorno no declaradas, conteos desactualizados, rutas HTTP ausentes, migraciones.
Su salida es la **primera capa** de la deriva. No la repitas con LLM.

## Paso 1 — Listar documentos

Enumera los `.md` del directorio. Si no te lo dieron, pregunta (una pregunta).

## Paso 2 — Por cada documento, en orden secuencial

1. **Contextualizar**: léelo. Extrae la intención, los cambios propuestos y los
   nombres concretos de fichero, símbolos y endpoints que menciona.
2. **Localizar la fuente**: busca esos ficheros/símbolos en el árbol. Si las rutas
   no son explícitas, usa búsqueda de código. Si no encuentras un símbolo que el
   documento da por existente, **eso es deriva**.
3. **Verificar**: lee el estado actual. Lee de verdad, no de memoria.
4. **Detectar deriva**, concretamente:
   * **Features ausentes**: lógica descrita en el doc, ausente en el código.
   * **Modelos incompletos**: structs/clases/tablas a las que les faltan campos
     que el diseño especifica.
   * **Atajos de lógica**: valores hardcodeados donde el plan pedía lógica.
   * **Divergencia arquitectónica**: patrón o librería distintos de los propuestos.
   * **Documento que miente**: afirma un estado que la realidad contradice.
5. **Filtrar**: reporta **solo** las diferencias. No describas lo que funciona. Si
   el código coincide con el documento, escribe "Sin deriva detectada".

## Paso 3 — Informe

Un único informe, formato estricto:

```markdown
## <NOMBRE_DEL_DOC>

- <lista de divergencias concretas, con file:line>
- o: Sin deriva detectada
```

Guárdalo como `{YYYY-MM-DD}_DRIFT_REPORT.md` en el directorio de trabajo (donde
está el documento que auditas), no en `/tmp`: es un artefacto para el operador.
La entrega al operador cumple `~/.config/opencode/goldfish/voz-operador.md`: la ruta del
informe y, en 2-3 líneas, qué deriva importa y qué decisión hay.

## Guías

* Sé riguroso. Si un documento nombra un objeto, campo o fichero que el código no
  tiene, es deriva reportable. Comprueba dos veces la cobertura.
* Lee con generosidad: mira el estado actual del código, no lo que recuerdas.
* Procesa los ficheros **en secuencia**, no en paralelo, para no desbordar el
  buffer de salida.
* Sin lisonja. Solo diferencias. La voz al operador, según
  `~/.config/opencode/goldfish/voz-operador.md`.
