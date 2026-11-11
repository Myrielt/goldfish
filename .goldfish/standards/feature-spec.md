# Feature Specification Standard

## Principio central
Una especificación defiende el *por qué* antes del *cómo*. El *cómo* vive en el
rango de plan detallado.

## La Regla de las Alternativas
Toda decisión de diseño nombra al menos una alternativa real y por qué se
descartó. "Elegimos X" sin alternativas → 🟡 Major.

## Riesgos y límites
Qué se sabe que el diseño **no** cubre. Los límites van dichos, no implícitos.
Límite no dicho → 🟡 Major.

## Requisitos (ejemplos no exhaustivos)
Concretos y verificables. "Será rápido" no es un requisito; "responde en <200 ms
p95 con 50 usuarios concurrentes" sí. Requisito no verificable → 🟡 Major.

## Foco en el problema
La sección de objetivos responde al problema raíz en una frase que se pueda
imprimir. Si parchea un síntima → 🟡 Major.
