# Tasks

## 1. Datos y configuración de entorno

- [x] 1.1 Crear `data/db/siniestros_riesgo.json` con los 9 siniestros en modo solo lectura definidos en `design.md` (`S-9001` a `S-9004`, `S-9101` a `S-9102`, `S-9201`, `S-9301` a `S-9302`) y verificar que el JSON es válido y contiene exactamente 9 registros con los campos requeridos.
- [x] 1.2 Crear `.env.example` en la raíz del proyecto con las variables `GEMINI_API_KEY` y `GEMINI_MODEL` sin valores reales, y verificar que `.gitignore` mantiene `.env` ignorado por Git (`git check-ignore .env`).

## 2. Motor determinista de reglas y tool `evaluar_riesgo`

- [x] 2.1 Crear `src/riesgo/__init__.py` y `src/riesgo/reglas.py` con las constantes `UMBRAL = 50` y `REGLAS` (`R1`, `R2`, `R3`) y la función tool `evaluar_riesgo(numero_siniestro: str) -> dict` con docstring, unificando en solo lectura `siniestros_riesgo.json`, `siniestros_historico.json` y `siniestros_nuevos.json`, filtrando exclusivamente siniestros previos de la misma póliza y devolviendo `encontrado: False` con mensaje de error si no existe.
- [x] 2.2 Crear `tests/test_riesgo_reglas.py` cubriendo `evaluar_riesgo` para `S-9004` (SÍ, 90 pts, R1+R2+R3), `S-9102` (NO, 0 pts), `S-9201` (NO, 30 pts, R2), `S-9302` (SÍ, 50 pts, R2+R3), siniestros de `siniestros_historico.json` y `siniestros_nuevos.json` (incluyendo registros sin campo `tipo`), `S-0000` (inexistente), entrada vacía y exclusión de siniestros posteriores o de otra póliza; verificar con `.venv\Scripts\python.exe -m pytest tests/test_riesgo_reglas.py -v`.

## 3. Agente de Riesgo (Google ADK y exposición A2A)

- [x] 3.1 Crear `src/riesgo/riesgo.py` y `src/riesgo/agent.py` con `truststore.inject_into_ssl()`, carga de `.env`, `SYSTEM_PROMPT` sin reglas ni umbral (exigiendo «posible fraude» y «revisión manual», petición del número si falta y rechazo fuera de dominio), `LlmAgent` con la tool única `evaluar_riesgo`, `root_agent` para ADK Web y arranque A2A con `to_a2a` en el puerto `8003`; verificar la importación limpia de `src.riesgo.agent.root_agent` y que el prompt no contiene las constantes de reglas ni el umbral.
- [x] 3.2 Crear `tests/test_riesgo_agente.py` con pruebas automatizadas de conversación para las 7 historias de usuario (HU1–HU7), incluyendo el flujo de dos turnos de HU6 y las comprobaciones de redacción («posible fraude», «revisión manual», ausencia de SÍ/NO en HU5 y rechazo en HU7); verificar con `.venv\Scripts\python.exe -m pytest tests/test_riesgo_agente.py -v`.
- [x] 3.3 Integrar `RiesgoAgent` (`http://127.0.0.1:8003`) como `RemoteA2aAgent` en `src/orquestador/orquestador.py` y actualizar `README.md` (grafo Mermaid de arquitectura, sistema multiagente A2A y guía de ejecución independiente y orquestada), verificando que `Orquestador` registra los tres subagentes (`AsegurIAAgent`, `PeritoAgent`, `RiesgoAgent`).

## 4. Verificación integral

- [x] 4.1 Ejecutar la suite de pruebas completa del Agente de Riesgo (`.venv\Scripts\python.exe -m pytest tests/test_riesgo_reglas.py tests/test_riesgo_agente.py -v`) y guardar evidencia verificable de las 7 historias de usuario (HU1–HU7).
- [x] 4.2 Verificar con `git status` y `git diff` que los agentes especialistas existentes (`src/aseguria/`, `src/perito/`, `src/nodes/`, `src/tools/`, `src/mcp_server/`, `src/mcp_client/`) y sus datos previos permanecen intactos y que los JSON de siniestros no se alteran tras las ejecuciones.

## Workflow follow-up

- Archivar el change `add-agente-riesgo` tras completar la implementación y verificación (`openspec archive`), migrando las specs a `openspec/specs/`.
- Validar el estado archivado con `openspec validate --strict` y actualizar el `README.md` si cambia la ruta final del change archivado.
- Redactar la reflexión de media página sobre el uso de OpenSpec solicitada en los entregables.
