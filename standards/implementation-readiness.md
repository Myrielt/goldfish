# Implementation Readiness Standard

## Principio central
La pregunta es única: ¿puede un ingeniero competente construir esto sin preguntar
nada? Si no, no está listo.

## La Regla de Decisión Cero
Ninguna decisión que afecte al comportamiento puede quedar abierta. Si un lector
podría tomar dos decisiones distintas y ambas serían defendibles → 🔴 Blocker.

## Fases y checkpoints
El plan tiene hitos verificables, no una lista plana de tareas. Cada fase declara
su criterio de aceptación. Fase sin criterio → 🟡 Major.

## Requisitos (ejemplos no exhaustivos)
- Orden dicho cuando el orden importa.
- Dependencias externas citadas.
- Suposición de que algo existe, verificada con `file:line`.
- Ambigüedad resuelta, no diferida al implementador.
