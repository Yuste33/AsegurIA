# Spec Delta

## Purpose

Define la evaluación determinista del riesgo de siniestros de Seguros Horizonte a partir del histórico previo de la misma póliza y las reglas de puntuación configuradas.

## ADDED Requirements

### Requirement: Evaluacion determinista de reglas de riesgo
El sistema MUST evaluar cada siniestro existente aplicando exclusivamente tres reglas deterministas sobre los siniestros de la misma póliza con fecha estrictamente anterior al siniestro evaluado: R1 (frecuencia: 3 o más siniestros en los 365 días anteriores, 40 puntos), R2 (importe alto: importe declarado superior a 3.000 €, 30 puntos) y R3 (repetición: otro siniestro del mismo tipo en los 180 días anteriores, 20 puntos).

#### Scenario: Siniestro que cumple todas las reglas (HU1)
- **WHEN** el usuario pregunta «¿Es sospechoso el siniestro S-9004?» y el siniestro supera 3.000 €, cuenta con 3 o más siniestros previos de su póliza en los 365 días anteriores y otro del mismo tipo en los 180 días anteriores
- **THEN** el sistema responde SÍ, indica una puntuación de 90 puntos y detalla que se cumplen las reglas R1, R2 y R3

#### Scenario: Siniestro sin reglas cumplidas (HU2)
- **WHEN** el usuario pregunta «¿Es sospechoso el S-9102?» y el siniestro no supera 3.000 € ni dispone de antecedentes previos que activen R1 o R3
- **THEN** el sistema responde NO, indica una puntuación de 0 puntos y explica que no se ha cumplido ninguna regla de riesgo

#### Scenario: Siniestro con una sola regla por debajo del umbral (HU3)
- **WHEN** el usuario pregunta «¿El S-9201 es sospechoso?» y el siniestro únicamente supera 3.000 € sin cumplir R1 ni R3
- **THEN** el sistema responde NO, indica una puntuación de 30 puntos y especifica que solo se cumple la regla R2

### Requirement: Umbral de sospecha y filtro temporal por poliza
El sistema SHALL clasificar un siniestro como sospechoso (SÍ) cuando la puntuación total sea igual o superior a 50 puntos, y como no sospechoso (NO) cuando sea inferior a 50 puntos, excluyendo del cálculo histórico el propio siniestro, siniestros de otras pólizas y siniestros con fecha igual o posterior.

#### Scenario: Puntuacion exacta en el umbral de sospecha (HU4)
- **WHEN** el usuario pregunta «¿Es sospechoso el S-9302?» y el siniestro cumple R2 (30 puntos) y R3 (20 puntos), sumando exactamente 50 puntos
- **THEN** el sistema responde SÍ, muestra una puntuación de 50 puntos y detalla las reglas R2 y R3 cumplidas

#### Scenario: Exclusion de siniestros posteriores o de otra poliza
- **WHEN** existen en los datos otros siniestros de distinta póliza o con fecha igual o posterior al siniestro evaluado
- **THEN** el sistema los excluye al computar las ventanas temporales de 365 días (R1) y 180 días (R3)

### Requirement: Consulta unificada en solo lectura de fuentes de siniestros
El sistema SHALL poder evaluar siniestros procedentes tanto del conjunto específico de riesgo (`siniestros_riesgo.json`) como del histórico general (`siniestros_historico.json`) y de los siniestros nuevos abiertos (`siniestros_nuevos.json`), unificando el histórico previo de la póliza en modo solo lectura y normalizando la tipología cuando un siniestro nuevo carezca del campo `tipo`.

#### Scenario: Evaluacion de siniestros historicos y nuevos de la misma poliza
- **WHEN** el usuario consulta por un siniestro registrado en `siniestros_historico.json` (como `S-5003`) o en `siniestros_nuevos.json` (como `S-2026-0001`)
- **THEN** el sistema localiza el siniestro, cruza en solo lectura los antecedentes previos de su misma póliza entre las tres fuentes y devuelve el veredicto SÍ/NO, la puntuación y las reglas cumplidas

### Requirement: Redaccion cautelosa y solo lectura
Cuando un siniestro resulte sospechoso, el sistema MUST expresar el resultado en términos de «posible fraude» y recomendar «revisión manual», sin afirmar fraude confirmado y sin modificar los registros de siniestros ni invocar otros agentes o peritaciones.

#### Scenario: Respuesta cautelosa ante indicios de riesgo
- **WHEN** la evaluación determinista devuelve veredicto sospechoso (SÍ) para un siniestro como S-9004 o S-9302
- **THEN** la respuesta incluye las expresiones «posible fraude» y «revisión manual», no afirma fraude confirmado y no altera los datos almacenados
