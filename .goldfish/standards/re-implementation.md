# Re-Implementation Standard

## Principio central
Alguien sin contexto debe poder reimplementar lo descrito sin adivinar.

## La Regla de Suposición Cero
Nada se da por sabido. Estructuras de datos, contratos, formato de errores y
límites van explícitos. Suposición no dicha → 🟡 Major.

## Alcance del detalle
Suficiente para reimplementar, no más. Estructuras de datos y contratos explícitos;
lógica de negocio describible; nada de pseudocódigo de relleno.

## Requisitos (ejemplos no exhaustivos)
- Tipos y formas de datos nombrados.
- Contratos de error explícitos.
- Límites y unidades dichos (ms, bytes, moneda).
- Casos borde enumerados, no implícitos.
