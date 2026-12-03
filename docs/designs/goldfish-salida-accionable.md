# Salida del protocolo Goldfish comprensible y accionable

## Problema y objetivo

**Problema:** los informes que el protocolo Goldfish entrega al operador no se
pueden usar sin abrir el repositorio. Medido sobre el veredicto de la ronda 4:
dos de cada tres hallazgos no se parafrasean sin el repo, porque la plantilla
pide Discrepancia y Fundamento y no pide el efecto concreto ni el verbo de
acción; y las referencias que el informe usa para orientar al lector apuntan a
ficheros cuyo estado nadie verifica. A eso se suma que el contrato de salida
está copiado en diez ficheros de lente con topes divergentes (de 45 a 80
palabras y de 500 a 1.200 tokens por informe) y ninguno manda, así que cambiar
«el formato» exige diez ediciones a ciegas; y que la memoria de patrones
(`learned.json`, 42 eventos) vive en un directoro ignorado por git, sin ningún
consumidor: un clon nuevo repite los 23 hallazgos ya contestados.

**Objetivo: que cada hallazgo que llegue al operador se pueda parafrasear sin
abrir el repo y termine en una acción con dueño; y que la memoria de patrones
sobreviva al clone.** Alcance acordado con el operador del proyecto el
2026-11-12: la capa de salida del protocolo —plantilla de hallazgo,
sintetizador, puerta de redundancia y las cifras que el protocolo declara sobre
sí mismo—. No se tocan el juicio de las lentes, la mecánica del loop
(`loop_state.json`) ni el interior de `verify.py`, salvo la fila que carga un
fichero de reglas ausente del disco.

**Fuera de alcance:** cambiar qué buscan las lentes; reducir el número de
lentes; la política de anclado universal a `file:line` en documentos sin código;
emitir informes como parche; y el tope de pasos de las lentes, que es un
problema de rango y no de formato.

## Alternativas consideradas

**1. Rediseño completo del protocolo: formato nuevo, sintetizador nuevo, lentes
nuevas.** Se descarta por falta de línea base. Los 42 eventos de `learned.json`
miden solapamiento de hallazgos, no ofuscación: 23 de ellos son hallazgos ya
contestados. El material cubre un documento y dos rondas. No hay medición de
cuántos informes salieron ofuscados, así que no hay forma de saber si el
rediseño estuvo bien.

**2. Añadir los campos que faltan a la plantilla de cada lente.** Se descarta
porque multiplica el defecto que pretende corregir: hoy el contrato está copiado
en diez ficheros con techos divergentes y ninguno es canónico. Añadir campos
así deja once definiciones que habrá que mantener sincronizadas a mano.

**3. Contrato único versionado, campos obligatorios con efecto y acción, y
consumidor real para la memoria de patrones.** Es la elegida. Su virtud es que
cada pieza ya existe escrita en algún sitio —la plantilla del sintetizador, el
techo por informe, el manejo de revisor fallido— y lo que falta es un dueño, no
un invento. Su límite, dicho de entrada: no garantiza que los informes se
entiendan, solo que traigan lo necesario para entenderse; la ofuscación como
síntoma no tiene medición propia y este diseño no la añade.

**4. Emitir cada hallazgo como parche —texto viejo, texto nuevo— y descartar lo
que no renderice como diff.** Queda anotada como alternativa viva y no evaluada
contra la elegida. Si se adopta después, sustituye la prosa del hallazgo sin
tocar el contrato; si se descarta, queda como tensión declarada.
