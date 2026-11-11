# Zoom Out Standard

## Principio central
Una especificación se revisa primero desde altura. Si no se entiende el problema
y el objetivo a 10.000 pies, el detalle de más abajo no salva el documento.

## 0. Suficiencia de contexto (prerequisito)
El documento debe bastar para entender objetivo y motivación sin preguntar nada.
Si no, es 🔴 Blocker antes de evaluar anything else.

## 1. Foco en el problema raíz
El diseño atiende la causa raíz, no un síntoma. Si parchea un síntoma o diverge de
la filosofía del proyecto, 🟡 Major.

## 2. Simplicidad y extensibilidad
- ¿Existe una solución más simple que cubra el 90% del problema? → 🟡 Major.
- ¿El diseño cierra puertas futuras innecesariamente? → 🟡 Major.
- ¿Introduce abstracciones para requisitos especulativos (YAGNI)? → 🟡 Major.

## 3. Control de altitude (anti-maleza)
En el rango de feature specification están prohibidos: pseudocódigo concreto,
funciones helper menores, variables de bucle, nombres de campo. Solo interfaces,
flujo de datos y componentes. Cada aparición es 🟢 Nit salvo que engulfa la
sección: entonces 🟡 Major.

## 4. Aprovechar lo existente
Toda utilidad, módulo o clase nueva propuesta debe buscarse en el repo antes de
darse por necesaria. Si existe equivalente → 🟡 Major con `file:line` del existente.

## Requisitos (ejemplos no exhaustivos)
Objetivo en una frase pegable en un ticket · Sin YoYAGNI · Sin optimización
prematura (caché, colas, particionado) sin bottleneck medido · Sin reinventar.
