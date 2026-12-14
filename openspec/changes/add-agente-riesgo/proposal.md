# Proposal

## Why

Seguros Horizonte necesita evaluar si un siniestro presenta indicios de riesgo de forma objetiva, reproducible y explicable, sin delegar la decisión al criterio subjetivo de un LLM. Este cambio introduce el **Agente de Riesgo de Seguros Horizonte** como un agente independiente especificado primero con OpenSpec, separando las reglas deterministas de puntuación (en código) de la comprensión y redacción conversacional (en el LLM).

## What Changes

### En alcance
- Crear el nuevo **Agente de Riesgo** en una carpeta propia (`src/riesgo/`) usando Google ADK (`LlmAgent` + Gemini), ejecutable tanto de forma independiente en ADK Web (`root_agent`) como expuesto por A2A mediante `to_a2a` en el puerto `8003`, e integrarlo como subagente remoto (`RemoteA2aAgent`) dentro del **Orquestador** (`src/orquestador/orquestador.py`).
- Implementar la tool única `evaluar_riesgo(numero_siniestro)` con docstring, basada en constantes en código (`REGLAS` y `UMBRAL = 50`), que consulta únicamente siniestros de la misma póliza con fecha estrictamente anterior al siniestro evaluado:
  - **R1 — Frecuencia (40 puntos):** 3 o más siniestros de la misma póliza en los 365 días anteriores.
  - **R2 — Importe alto (30 puntos):** importe declarado superior a 3.000 €.
  - **R3 — Repetición (20 puntos):** otro siniestro del mismo tipo en la misma póliza en los 180 días anteriores.
- Crear el fichero de datos propio en modo solo lectura `data/db/siniestros_riesgo.json` con 9 siniestros diseñados para cubrir exactamente las historias de usuario HU1–HU4, y consultar además en modo solo lectura `data/db/siniestros_historico.json` y `data/db/siniestros_nuevos.json` para poder evaluar tanto los siniestros de prueba como el histórico y los nuevos siniestros abiertos por AsegurIA.
- Gestionar los casos de interacción conversacional: informar cuando un siniestro no existe sin emitir SÍ/NO ni inventar datos, solicitar el número de siniestro cuando falte y retomar la evaluación al recibirlo, y rechazar consultas fuera de dominio.
- Añadir `.env.example` (manteniendo `.env` ignorado por Git), pruebas automatizadas para las 7 historias de usuario (HU1–HU7) y documentación de uso en `README.md`.

### Fuera de alcance
- Modificar la lógica interna de AsegurIA, del Perito, del grafo de LangGraph o de los servidores MCP existentes.
- Afirmar que existe fraude confirmado (el agente solo puede hablar de «posible fraude» y recomendar «revisión manual»).
- Permitir que el LLM decida el riesgo por criterio propio o alojar reglas/umbral en el prompt.
- Modificar registros de siniestros, solicitar peritaciones o responder preguntas ajenas a la evaluación de riesgo de siniestros.

## Capabilities

### New Capabilities
- `evaluacion-riesgo`: Evalúa un siniestro existente aplicando las reglas deterministas R1, R2 y R3 sobre su póliza y emite una respuesta estructurada con veredicto SÍ/NO (umbral 50 puntos), puntuación total, desglose de reglas cumplidas y aviso de posible fraude con recomendación de revisión manual cuando es sospechoso (HU1–HU4).
- `atencion-consultas`: Gestiona las consultas cuando el siniestro no existe en el dataset, cuando el usuario omite el número de siniestro y lo facilita en un turno posterior, o cuando formula una pregunta fuera de dominio (HU5–HU7).

### Modified Capabilities
<!-- Ninguna: no se modifican capacidades ni agentes existentes. -->

## Impact

- **Código nuevo y actualizado:** `src/riesgo/` (constantes y motor determinista de reglas, tool `evaluar_riesgo`, definición de `LlmAgent`, `agent.py` para ADK Web y arranque A2A en puerto `8003`) y registro del subagente remoto `RiesgoAgent` (`:8003`) en `src/orquestador/orquestador.py`.
- **Datos:** `data/db/siniestros_riesgo.json` nuevo (9 siniestros) y lectura en modo solo lectura de `siniestros_historico.json` y `siniestros_nuevos.json`.
- **Configuración, tests y documentación:** `.env.example`, suite de pruebas en `tests/` cubriendo HU1–HU7, históricos, nuevos e integración con el Orquestador, y actualización del grafo Mermaid y guía en `README.md`.
- **Dependencias:** se reutilizan las dependencias ya presentes en `requirements.txt` (Google ADK, `uvicorn`, `python-dotenv`, `truststore`, `pytest`).
- **Agentes especialistas existentes:** `src/aseguria/`, `src/perito/`, `src/nodes/`, `src/tools/`, `src/mcp_server/` y `src/mcp_client/` permanecen intactos.
