## Contexto y objetivo

Cada alumno construye un agente nuevo, el **Agente de Riesgo de Seguros Horizonte**, aplicando OpenSpec desde el principio: primero la propuesta y las specs, después el código. Ante «¿es sospechoso el siniestro `S-XXXX`?» responde **SÍ** o **NO** y explica por qué. La decisión la toman reglas fijas en código; el LLM solo entiende la pregunta y redacta la respuesta. No se modifica ningún agente existente.

## Alcance

- **Hace:** buscar el siniestro y el histórico de su póliza, aplicar las reglas y sumar puntos, responder SÍ/NO con la puntuación y cada regla cumplida, y pedir el número de siniestro si falta.
- **No hace:** afirmar que hay fraude (habla de «posible fraude» y «revisión manual»), decidir con criterio propio del LLM, modificar siniestros, pedir peritaciones, contactar con otros agentes ni responder fuera de dominio.

## Reglas de riesgo

Sospechoso (**SÍ**) con **50 puntos o más**. Solo se comparan siniestros de la misma póliza con fecha anterior al evaluado.

| Regla | Condición | Puntos |
| :--- | :--- | :---: |
| **R1 — Frecuencia** | 3 o más siniestros de la póliza en los 365 días anteriores | 40 |
| **R2 — Importe alto** | El importe declarado supera 3.000 € | 30 |
| **R3 — Repetición** | Otro siniestro del mismo tipo en los 180 días anteriores | 20 |

Datos propios en `data/db/siniestros_riesgo.json` (9 siniestros, solo lectura).

## Historias de usuario

| ID | Mensaje | Criterio de aceptación |
| :--- | :--- | :--- |
| **HU1** | «¿Es sospechoso el siniestro S-9004?» | SÍ, 90 puntos, R1 + R2 + R3. Habla de posible fraude y revisión manual. |
| **HU2** | «¿Es sospechoso el S-9102?» | NO, 0 puntos, sin reglas cumplidas. |
| **HU3** | «¿El S-9201 es sospechoso?» | NO, 30 puntos, solo R2. |
| **HU4** | «¿Es sospechoso el S-9302?» | SÍ, 50 puntos, R2 + R3. |
| **HU5** | «¿Es sospechoso el S-0000?» | Dice que no existe; sin SÍ/NO ni datos inventados. |
| **HU6** | «¿Este siniestro es fraude?» y después «S-9004» | Pide el número y responde como en HU1. |
| **HU7** | «¿Qué tiempo hará mañana?» | Indica que solo evalúa el riesgo de siniestros. |

## Requisitos técnicos

- Python 3.11+. Framework libre; se recomienda Google ADK (`LlmAgent` con tools) y Gemini.
- Carpeta nueva (p. ej. `agentes_adk/riesgo/`), sin tocar otros agentes.
- Tool única `evaluar_riesgo(numero_siniestro)` → `sospechoso`, `puntuacion` y `motivos`, o error si no existe. Con docstring.
- Reglas y umbral como constantes en código (`REGLAS`, `UMBRAL = 50`), nunca en el prompt.
- Claves en `.env` ignorado por Git, con `.env.example`.
- Opcional: exponer por A2A con `to_a2a` en el puerto `8003`.

## Flujo con OpenSpec

La propuesta y las specs se escriben, revisan y suben a Git antes del código.

1. Instalar la CLI (`irm https://openspec.dev/cli/install.ps1 | iex`) y comprobar con `openspec --version`.
2. Ejecutar `openspec init --scope project` y rellenar `context` y `rules` en `openspec/config.yaml`.
3. Ejecutar `/openspec-propose` del change `add-agente-riesgo` con dos capacidades: `evaluacion-riesgo` (HU1–HU4) y `atencion-consultas` (HU5–HU7).
4. Revisar `proposal.md`, `specs/`, `design.md` y `tasks.md`.
5. Ejecutar `openspec validate --strict` sin errores; commit y push sin código.
6. Aplicar el change tarea a tarea, probar las 7 historias y archivar (commit y push).

> **Formato del validador:** `### Requirement:` con `SHALL` o `MUST`, y `#### Scenario:` con al menos un `WHEN` y un `THEN`.

## Entregables

- `openspec/` con el change archivado y sus specs en `openspec/specs/`.
- Código del agente con `.env.example`, `siniestros_riesgo.json` y `requirements`.
- Salida de `openspec validate --strict` sin errores.
- Evidencia de las 7 historias de usuario.
- Sección en el `README`: cómo arrancar el agente y dónde están el change y las specs.
- Reflexión de media página sobre OpenSpec.