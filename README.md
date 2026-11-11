# goldfish

**Revisión de documentos en tres pasadas: lo comprobable se mide, lo discutible
se refuta.**

Port propio del [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model)
de Google (Apache-2.0). El Elefante redacta arrastrando el contexto; los Peces
revisan con contexto fresco. Aquí, además, **lo que una máquina puede comprobar
lo comprueba una máquina**, y **ningún hallazgo llega sin haber sobrevivido a un
intento serio de refutarlo**.

## Mapa: una sola fuente, destinos derivados

Este repositorio es la **fuente única**. Todo lo demás son copias generadas por
`install.sh`, nunca editadas a mano. Para auditar la herramienta solo hay que
mirar aquí; `install.sh doctor` comprueba que las copias siguen siendo fieles.

```
/ruta/al/goldfish (fuente única)          destino que escribe install.sh
  agents/     (11 agentes)      →      <proyecto>/.opencode/agents/
  commands/   (5 comandos)      →      ~/.config/opencode/commands/   (global)
  verify.py                      →      <proyecto>/.goldfish/
  test_verify.py                 →      <proyecto>/.goldfish/
  acceptance.sh                  →      <proyecto>/.goldfish/
  standards/   (5 estándares)    →      <proyecto>/.goldfish/standards/
```

Los comandos viven en el directorio global para que valgan en todos los
proyectos; los agentes y la herramienta viven en cada proyecto porque OpenCode
los lee de ahí. Eso son **destinos**, no fuentes: ningún fichero de esos tres
árboles se edita jamás a mano.

## Piezas

| Pieza | Qué hace |
|---|---|
| `verify.py` | Verificación determinista: rutas citadas, variables de entorno, rutas HTTP, migraciones, recuentos de tests. Sin dependencias, corre en segundos, no gasta tokens. |
| `test_verify.py` | Red de tests con repo de juguete. Encontró 5 bugs reales que no se veían leyendo el código. |
| `acceptance.sh` | Suite de aceptación aislada. No envía mensajes a ningún modelo salvo `SEND_CHECK=1`. |
| `agents/` (11) | 8 lentes de contexto fresco + sintetizador + contrainterrogador + elefante. |
| `commands/` (7) | `/goldfish`, `/goldfish-resolve`, `/goldfish-drift`, `/goldfish-draft`, `/goldfish-brainstorm`, `/goldfish-loop`, `/goldfish-bootstrap`. |
| `standards/` (5) | Zoom Out, Feature Spec, Implementation Readiness, Re-Implementation, Heilmeier. |
| `install.sh` | Instala, desinstala y **verifica** (`doctor`) en los tres destinos. |

## Uso

```bash
# hechos, gratis, al instante
python3 verify.py <documento>
python3 verify.py --dir <directorio>      # deriva en lote

# el flujo completo (dentro de OpenCode, con los agentes instalados)
/goldfish <documento>        revisión: hechos + 5 fases + refutación
/goldfish-loop <documento>    ciclo de rondas hasta que el documento converja
/goldfish-drift <dir>        deriva doc ↔ código en lote
/goldfish-bootstrap <dir>    cobertura documental de un árbol de directorios
/goldfish-draft "<tema>"     redactar una especificación
/goldfish-resolve <informe>  resolver hallazgos
/goldfish-brainstorm <idea>  atacar la idea antes de escribirla
```

## Instalación

```bash
./install.sh /ruta/al/proyecto                # instalar
./install.sh /ruta/al/proyecto --uninstall    # desinstalar
./install.sh doctor                           # ¿sigue todo igual que la fuente?
./install.sh doctor /ruta/al/proyecto         # idem, solo ese proyecto
```

`doctor` compara por hash cada copia instalada contra este repo y además detecta
archivos **extra** (copias de una versión anterior que ya no existen aquí, como
un `README.md` dentro de `.goldfish/`). Sale con código 1 si hay deriva, así que
se puede enganchar a un hook.

`install.sh` no copia este README a los proyectos: el README de una herramienta
que vive en un solo sitio no se duplica. Efecto de la instalación en la próxima
sesión (OpenCode relee agentes, comandos y skills al guardar configuración, pero
el catálogo de subagentes se lee al arrancar).

## Lo que NO es

- No versión instalable de EGM: su superficie se reconstruye donde aporta y se
  descarta donde no. La comparativa está en `docs/PARIDAD_EGM.md`.
- No toca el código de tu proyecto: solo ficheros de agente, comando, script y
  documento.
- No es un plugin: no sufre el bug de recarga en caliente del loader de OpenCode.

## Lo que se aprendió construyéndolo

Cinco bugs que solo salieron **ejecutándolo**:

1. Un regex de migraciones que asumía un formato distinto al real: daba
   `VERIFIED` sobre una afirmación **falsa**. El error más caro posible.
2. `rg -l` devuelve ficheros cuyo **contenido** matchea, no ficheros cuyo
   **nombre** matchea: "¿dónde está este fichero?" nunca encontraba nada.
3. 72 falsos positivos en rutas: ids de modelo, identificadores de código y
   abreviaturas marcados como rutas. Un verificador chillón se ignora.
4. El check de rango de migraciones vivía detrás de un `return` que lo saltaba
   cuando no había base de datos.
5. El fixture de test escribía `Cargo.toml` antes de crear el directorio.

Por eso existen `test_verify.py` y `acceptance.sh`.

## Licencia

Apache-2.0. Port de `google/elephant-goldfish-model` (Apache-2.0), que a su vez
implementa el modelo de Dave Rensin. Las extensiones propias —la verificación
determinista y el contrainterrogatorio— son de este port.
