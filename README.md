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
  commands/   (9 comandos)     →      ~/.config/opencode/commands/
  agents/     (15 agentes)      →      ~/.config/opencode/agents/
  scripts/    (motor de /hands) →      ~/.config/opencode/scripts/
  goldfish/   (contratos)       →      ~/.config/opencode/goldfish/
  reference/  (catálogo)        →      ~/.config/opencode/reference/
  verify.py, test_verify.py, acceptance.sh,
  standards/, rules.universales.json
                                →      ~/.config/opencode/goldfish/
```

**Todo se instala en la configuración global de OpenCode.** Ningún proyecto
recibe copias del flujo: el proyecto solo aporta su trabajo y su estado
(`.goldfish/`: runs, worktrees, memoria). Esos tres árboles son **destinos**, no
fuentes: ningún fichero se edita jamás a mano. `install.sh doctor` comprueba que
las copias siguen siendo fieles y `install.sh check-project DIR` señala copias
del flujo que hayan quedado dentro de un proyecto.

## Piezas

| Pieza | Qué hace |
|---|---|
| `verify.py` | Verificación determinista: rutas citadas, variables de entorno, rutas HTTP, migraciones, recuentos de tests. Sin dependencias, corre en segundos, no gasta tokens. |
| `test_verify.py` | Red de tests con repo de juguete. Encontró 5 bugs reales que no se veían leyendo el código. |
| `acceptance.sh` | Suite de aceptación aislada. No envía mensajes a ningún modelo salvo `SEND_CHECK=1`. |
| `agents/` (11) | 8 lentes de contexto fresco + sintetizador + contrainterrogador + elefante. |
| `commands/` (8) | `/goldfish`, `/goldfish-verify`, `/goldfish-resolve`, `/goldfish-drift`, `/goldfish-draft`, `/goldfish-brainstorm`, `/goldfish-loop`, `/goldfish-bootstrap`. |
| `standards/` (5) | Zoom Out, Feature Spec, Implementation Readiness, Re-Implementation, Heilmeier. |
| `install.sh` | Instala, desinstala y **verifica** (`doctor`) en los tres destinos. |

## Reglas con peso

No todas las reglas del proyecto valen lo mismo. `goldfish` distingue tres
familias, y solo una es suya:

| Familia | Dónde vive | Ejemplo |
|---|---|---|
| **Universales** (las de la herramienta) | `commands/` | lo comprobable se mide · un revisor que falla es `not run` · no se aplica nada sin aprobación |
| **De proyecto** | `goldfish.rules.json` en tu repo | «el código de biblioteca usa `tracing::`» · «nunca commits sin aprobación» |
| **De criterio** | `standards/` | Zoom Out, Feature Spec, Disposición… |

Una regla de proyecto se declara con un **peso** —`blocking`, `major`, `nit`— y
el peso manda en el arbitraje:

* **`blocking`** — el árbitro **no puede DECLINE** el hallazgo. Solo PROPOSE FIX
  o ESCALATE. Ignorarla es una decisión que se registra con su razón, no un
  descarte silencioso.
* **`major` / `nit`** — discreción normal.

Y si la regla es determinista, **la máquina la mide** (`check`), en vez de
confiar en que alguien la recuerde. Copia `rules.example.json` como
`goldfish.rules.json` en la raíz de tu repo (versionado: las reglas que viven en
`.goldfish/` no se comparten, y `.goldfish/` es local).

```json
{
  "rules": [
    {
      "id": "logging-tracing",
      "weight": "blocking",
      "statement": "Todo el código de biblioteca usa tracing::. Sin println!.",
      "check": {
        "type": "forbidden",
        "pattern": "\\be?println!\\s*\\(",
        "paths": ["crates"],
        "exclude": ["**/tests/**"]
      },
      "exceptions": [
        {"path": "crates/api/src/logging.rs",
         "why": "el subscriber aún no está instalado: tracing no tiene a quién escribir"}
      ]
    }
  ]
}
```

Las **excepciones son parte de la regla**, no un parche: se declaran con su
`why`, y la máquina respeta la ruta pero el operador sigue viendo que ahí hay
una excepción y por qué existe. Una regla sin excepciones declaradas acaba
silenciada a mano, y una silenciada a mano es una regla muerta.

## Aprender del uso (verbosity → decisiones)

La revisión sin memoria vuelve a litigar cada vez lo mismo. El port aprende de su
propio uso:

1. **Diario** — `/goldfish-resolve` escribe una línea JSON por hallazgo en
   `.goldfish/journal.jsonl`: el patrón *normalizado* (qué se discute, no el dato
   de esta vez), su categoría y su estado.
2. **Destilado** — `python3 .goldfish/verify.py --learn` agrega el diario y
   escribe `.goldfish/learned.json`:
   * **asentados** — patrones contestados con prueba ≥2 veces: decididos, no se
     vuelven a litigar.
   * **promocionables** — patrones arreglados ≥3 veces: candidatos a **regla
     declarada** con peso (`goldfish.rules.json`).
   * **ruidosos** — patrones registrados ≥3 veces y nunca arreglados: candidatos a
     dejar de despachar.
3. **Consumo** — `/goldfish` y `/goldfish-loop` pasan los asentados y los ruidosos
   a las lentes: **menos hallazgos repetidos, menos tokens, veredictos más
     cortos**.

Los umbrales viven en `verify.py` (`UMBRAL_PROMOCION`, `UMBRAL_ASENTADO`,
`UMBRAL_RUIDO`), no en prosa.

Es aprender de específico a general por uso, que era el punto: lo que se repite
demuestra que era una regla que nadie había escrito.

## Trabajar aquí sin morderse

* **`cmd && nohup a & nohup b &` come el `cd`**: en bash, `A && B &` mete **toda**
  la lista en un subshell en background, así que el segundo `nohup` corre en el
  directorio de la sesión y falla con «No such file or directory». Pasó tres
  veces el 2026-11-11. Forma correcta:
  `nohup bash -c 'cd /ruta/al/goldfish && ./install.sh doctor' > log 2>&1 &`
* **Nada que tarde más de ~90 s en foreground**: la suite entera son ~2 min
  (incluye los 36 tests). Lánzala con `nohup` y lee el log.

## Requisito único del harness

El sintetizador lanza las lentes como subagente, así que OpenCode necesita
permitir **un nivel de anidación**:

```jsonc
// ~/.config/opencode/opencode.json  (config GLOBAL, no de cada proyecto)
{ "experimental": { "subagent_depth": 2 } }
```

Va en la global a propósito: es del harness, no del repo. Precedencia de
OpenCode —sistema > `.opencode/` > proyecto > global— así que un proyecto
**hereda** el 2 y solo lo declara si quiere otro valor. Un clon nuevo no
arrastra config local.

Dos detalles medidos:

- Con `subagent_depth: 1` (el default) el despacho falla con
  «Subagent depth limit reached (1)» y las siete lentes quedan `not run`.
- `experimental` **no se recarga al guardar** (sí lo hacen agentes, comandos,
  skills, MCP y plugins). Tras cambiarlo hace falta `opencode service restart`.

`install.sh` comprueba la profundidad al instalar y dice dónde ponerla.

## Flujo recomendado

### El camino normal (documento nuevo)

1. **`/goldfish-brainstorm "<idea>"`** — solo si la idea aún no está clara.
   Deja `concepts_brief.md`.
2. **`/goldfish-draft "<tema>"`** — redacta desde el código y para en cada
   sección. Deja `docs/designs/<tema>.md`.
3. **`/goldfish-verify docs/designs/<tema>.md`** — **gratis e instantáneo**.
   Mide si el documento dice la verdad y lo cuenta en claro: qué afirmaciones
   son falsas, cuáles están viejas, cuáles están verificadas. Sin terminal y
   sin gastar tokens. Es el paso que más valor da por euro: si el doc afirma
   algo falso, corrígelo *antes* de pagar la revisión.
4. **`/goldfish docs/designs/<tema>.md`** — la revisión completa: 5 fases con
   revisores en contexto fresco, más el contrainterrogatorio. Deja
   `goldfish_verdict.md` (supervivientes + refutados) y
   `goldfish_verify_report.json` (los hechos medidos).
5. **`/goldfish-resolve goldfish_verdict.md`** — arbitraje y aplicación de lo
   que apruebes. Deja `goldfish_review_report.md` con la justificación de cada
   decisión.
6. **Repite 4–5** hasta que no queden hallazgos. A mano, o con
   **`/goldfish-loop docs/designs/<tema>.md`**, que hace el ciclo por ti y se
   detiene cuando converge.

> `verify.py` también se puede lanzar a mano (`python3 .goldfish/verify.py
> <doc>`), pero es para scripts y CI. **El flujo del usuario no debería abrir
> una terminal**: para eso está `/goldfish-verify`.

### Qué usar según qué quieras

| Quiero… | Comando | Artefacto |
|---|---|---|
| Comprobar si un documento dice la verdad | `/goldfish-verify` | `goldfish_verify_report.json` |
| Atacar una idea antes de escribirla | `/goldfish-brainstorm` | `concepts_brief.md` |
| Redactar una especificación | `/goldfish-draft` | `docs/designs/<tema>.md` |
| Revisar un documento | `/goldfish` | `goldfish_verdict.md` |
| Aplicar y justificar hallazgos | `/goldfish-resolve` | `goldfish_review_report.md` |
| Afinar hasta que converja | `/goldfish-loop` | `goldfish_loop_report.md` |
| Detectar deriva docs↔código en un directorio | `/goldfish-drift` | `{YYYY-MM-DD}_DRIFT_REPORT.md` |
| Auditar qué directorios carecen de documentación | `/goldfish-bootstrap` | `goldfish_bootstrap_report.md` |

### La regla que ordena todo

**Primero los hechos, luego el criterio.** `verify.py` mide en segundos y no
cuesta tokens: si el doc afirma algo falso, ningún revisor con contexto fresco
va a dártelo mejor que la máquina. Los revisores aportan lo que la máquina no
puede ver (ambigüedades, supuestos no dichos, riesgos de diseño) y el
contrainterrogatorio descarta lo que no se sostiene. En ese orden, cada capa
paga.

### Dos avisos honestos

- **`/goldfish-loop` es un acelerador, no un adorno**: su convergencia (dos
  rondas limpias) aún no se ha probado de extremo a extremo — la única ronda
  ejecutada murió a mitad porque el proveedor `nvidia` fallaba. Si el proveedor
  está degradado, haz el ciclo 4–5 a mano.
- **Las lentes corren sobre modelos `nvidia`**. Cuando un proveedor degrada, el
  fallback medido es `opencode/deepseek-v4.1-flash-free`; los revisores que
  fallan quedan como `not run` en el informe, nunca como "no encontré nada".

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
