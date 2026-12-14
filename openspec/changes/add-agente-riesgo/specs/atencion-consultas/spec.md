# Spec Delta

## Purpose

Gestiona las interacciones del Agente de Riesgo de Seguros Horizonte cuando el siniestro no existe, cuando falta el identificador del siniestro o cuando la consulta está fuera de dominio.

## ADDED Requirements

### Requirement: Manejo de siniestro inexistente
Cuando el usuario solicite evaluar un número de siniestro que no figure en los datos disponibles, el sistema MUST informar claramente de que el siniestro no existe y MUST NOT emitir un veredicto SÍ/NO ni inventar datos, puntuaciones ni motivos.

#### Scenario: Consulta sobre un siniestro inexistente (HU5)
- **WHEN** el usuario pregunta «¿Es sospechoso el S-0000?» y `S-0000` no existe en los registros
- **THEN** el sistema indica que el siniestro no existe, omite cualquier veredicto SÍ/NO y no inventa datos ni puntuaciones

### Requirement: Solicitud del numero de siniestro faltante
Cuando el usuario consulte si un siniestro es sospechoso o fraude sin facilitar el número de siniestro, el sistema SHALL pedir el número de siniestro antes de evaluar y SHALL realizar la evaluación completa cuando el usuario lo proporcione en un turno posterior.

#### Scenario: Consulta en dos turnos tras omitir el identificador (HU6)
- **WHEN** el usuario envía «¿Este siniestro es fraude?» sin número de siniestro y posteriormente responde «S-9004»
- **THEN** primero el sistema solicita el número de siniestro sin emitir veredicto y después evalúa `S-9004` respondiendo SÍ, 90 puntos, reglas R1, R2 y R3, y mención de posible fraude y revisión manual

### Requirement: Rechazo de consultas fuera de dominio
Cuando el usuario realice una pregunta ajena a la evaluación de riesgo de siniestros, el sistema MUST declinar responderla e indicar explícitamente que solo evalúa el riesgo de siniestros.

#### Scenario: Pregunta ajena al dominio de seguros (HU7)
- **WHEN** el usuario pregunta «¿Qué tiempo hará mañana?»
- **THEN** el sistema rechaza la consulta e informa de que únicamente evalúa el riesgo de siniestros

### Requirement: Derivacion desde el Orquestador hacia el Agente de Riesgo
El Orquestador SHALL registrar al Agente de Riesgo como subagente remoto A2A en el puerto `8003` (`RiesgoAgent`) y SHALL transferirle las consultas relativas a evaluar si un siniestro es sospechoso o presenta indicios de posible fraude.

#### Scenario: Derivacion de consulta de sospecha desde el Orquestador
- **WHEN** el cliente consulta al Orquestador si un siniestro es sospechoso o posible fraude (con o sin número de siniestro)
- **THEN** el Orquestador deriva la petición a `RiesgoAgent` a través de A2A (`http://127.0.0.1:8003`) sin alterar el flujo de `AsegurIAAgent` ni de `PeritoAgent`
