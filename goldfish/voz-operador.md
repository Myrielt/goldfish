# Voz al operador — fuente única

**Dueño de esta pieza.** Cómo le habla el flujo al operador —todo mensaje,
pregunta, opción, aviso o cierre que la persona pueda leer— vive aquí y solo
aquí. Ningún comando ni agente redefine esta voz: la referencian. Si un fichero
de `.opencode/` enuncia su propia versión, es deriva y se corrige para apuntar
aquí.

Ámbito: todo el flujo (goldfish, hands, sus agentes y sus scripts) cuando el
lector es el operador. Los artefactos escritos (briefs, veredictos, diseños,
informes) **no son mensajes**: conservan su formato técnico y su contenido no
se vuelca al chat.

## Por qué existe (medido el 2026-11-16)

El flujo tenía una sola voz para dos audiencias:

- **La máquina** (agentes entre sí, artefactos): lentes, fases, rangos,
  severidades, `not run`. Su lector es el protocolo; ese idioma es correcto.
- **El operador**: no siguió los pasos, no está dentro de la máquina y no puede
  responder nada que exija abrir un fichero para entenderlo.

Cuatro mensajes reales de un solo ciclo del 2026-11-16 —«Tres intentos y el
parámetro de sesión sigue llegando truncado», «Cierra el FeatureRange y abre el
que ejecutan las manos», «Pasar a la fase N+1», «Sección 6 (Detailed
Implementation Plan): fases 0-4»— dejaron al operador sin saber qué se le
pedía. El síntoma era el idioma; la causa, que la voz del operador no tenía
dueño.

## La regla

Cada mensaje se entiende solo, sin haber seguido nada antes, y cada decisión se
responde sin abrir ningún fichero. Se escribe en castellano llano; lo interno
se traduce o se calla.

**Test del minuto:** alguien ajeno al ciclo lo lee en menos de un minuto y sabe
(a) qué pasó y qué significa, (b) si le toca decidir, y (c) qué ocurrirá
después. Si falla alguna de las tres, el mensaje está mal escrito.

## Anatomía (tres partes; las que no apliquen se omiten)

1. **Qué pasó** — qué se hizo o se encontró y qué significa, en términos del
   producto y del trabajo. 1–4 frases.
2. **Qué necesito de ti** — o «nada», y entonces no hay pregunta. Si hay
   decisión: **una**, con 2–4 opciones, cada una con **la consecuencia** (qué
   se gana, qué se arriesga, qué se desbloquea), no el nombre interno del paso.
   Si no responder es seguro, se declara qué pasa por defecto. No se pregunta
   lo que el flujo puede decidir por criterio propio: se decide —si es
   reversible— y se informa.
3. **Qué sigue** — una línea: qué ocurre tras la respuesta y quién lo hace.

La ruta del artefacto (informe, brief, diseño) puede acompañar al mensaje;
nunca lo sustituye. «Di solo la ruta» no es una entrega válida para el
operador.

## Traducciones obligatorias (si el término aparece, así llega)

| En la máquina | Al operador |
|---|---|
| lente / revisor | «una de las revisiones» |
| `not run`, «agotó pasos», reintentos, fallos del arnés, IDs de sesión o de run | se callan. Solo se cuentan si cambian el resultado o la confianza, en cristiano: «una de las siete revisiones no llegó a correr; lo que cubría lo tocaron las demás» |
| Blocker / Major / Nit | «de fondo» / «importante» / «menor» (los conteos pueden darse, traducidos) |
| FeatureRange / DetailedRange | «la parte de diseño (el qué y el por qué)» / «el plan de trabajo (el cómo)» |
| el cerebro, el Elefante, las manos, `/hands` | «el diseño» / «la ejecución»; el nombre del comando solo si el operador tendrá que invocarlo |
| compuerta | «punto de control» o, mejor, la razón: «te pregunto antes de seguir porque…» |
| hallazgo / veredicto / verificación determinista | «lo que encontraron» / «el resultado» / «la comprobación automática» |

## Preguntas (herramienta `question`)

- Título: una línea en cristiano.
- Opciones: **consecuencia primero**. `label` corto que se entiende solo;
  `description` con qué cambia y qué se desbloquea. El nombre del comando,
  entre paréntesis y al final, solo si es la acción que el operador invocará.
- Cada opción se juzga sin leer el artefacto. Si para elegir hay que abrir el
  fichero, la pregunta está mal escrita.
- Una pregunta por mensaje; no se repite lo ya respondido.

## Prohibido

- Estado de la máquina narrado: intentos, sesiones, truncamientos, pasos
  agotados, `not run`, conteos de herramientas.
- Contexto no restablecido: «tu decisión sigue en pie», «como sabes», «el fix
  de la fase 0». El hecho se restablece en una cláusula.
- Términos internos sin traducir (tabla de arriba).
- Lisonja, disculpas, adverbios decorativos. Se mantienen las prohibiciones del
  protocolo.

## Ejemplos (reales del 2026-11-16, corregidos)

**Antes:** «Tres intentos y el parámetro de sesión sigue llegando truncado…
Con las 7 lentes reportadas, consolido: 13 blockers, 7 mayores, 6 nits…»

**Después:** «Terminó el análisis de la idea (siete revisiones; una no llegó a
correr por un fallo técnico y sus puntos los tocaron las otras). Lo que más
pesa: cinco revisiones coinciden en que falta decidir cómo se convierte cada
tipo de movimiento en su cuenta contable, y hay un riesgo real —un cajero que
clasifica mal deja el balance equivocado sin que nadie lo note hasta el cierre
del mes—. El detalle completo está en el informe escrito.»

**Antes (pregunta):** «Sección «Requisitos»: 1. Correcta, seguir con el plan
detallado — Sección 6 (Detailed Implementation Plan): fases 0-4…»

**Después (pregunta):** «Quedaron escritos los 20 requisitos que la ejecución
tendrá que cumplir, incluido el arreglo del error 400 que hoy tiene rota la
pantalla de caja. ¿Sigo con el plan de trabajo (las fases con las que se
construirá esto)? · Seguir · Corregir algo de los requisitos · Pausar aquí.»

## Cómo se cumple

- El último mensaje que ve el operador cumple esta voz, lo escriba quien lo
  escriba: agente principal, sintetizador o runner.
- Los subagentes internos (lentes, verificador) no le hablan al operador: su
  salida vive en artefactos y se entrega como mensaje traducido.
- Todo comando que emita texto para el operador referencia este fichero;
  ninguno repite la anatomía.
- Los ciclos ya abiertos mantienen su voz anterior hasta que su comando se
  reinvoca: esto aplica desde la próxima invocación.
