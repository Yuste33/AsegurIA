# Design

## Context

El proyecto ya cuenta con agentes Google ADK bajo `src/` (`src/orquestador/`, `src/perito/`, `src/aseguria/`) que utilizan `LlmAgent`, `gemini-3.5-flash-lite`, `truststore.inject_into_ssl()`, carga de variables con `python-dotenv` y exposición A2A con `to_a2a` (puertos `8000`, `8001` y `8002`). Véase `proposal.md` para la motivación y `specs/` para el contrato funcional de `evaluacion-riesgo` y `atencion-consultas`.

La restricción clave de diseño es mantener el Agente de Riesgo totalmente desacoplado de los agentes, servidores MCP y bases de datos existentes, asegurando que toda decisión de riesgo sea 100 % determinista en código y nunca dependa del LLM.

## Goals / Non-Goals

**Goals:**
- Aislar el agente nuevo en `src/riesgo/` con motor determinista puro, tool única `evaluar_riesgo(numero_siniestro)` y agente ADK (`LlmAgent`).
- Permitir tanto ejecución independiente con `adk web src` (`root_agent` en `riesgo`) como exposición por A2A en el puerto `8003` (`to_a2a`) integrada como `RemoteA2aAgent` dentro de `src/orquestador/orquestador.py`.
- Proveer el dataset de solo lectura `data/db/siniestros_riesgo.json` (9 siniestros) y unificarlo en lectura con `siniestros_historico.json` y `siniestros_nuevos.json`.
- Facilitar pruebas unitarias deterministas (sin LLM) y pruebas de aceptación de las 7 historias de usuario (HU1–HU7).

**Non-Goals:**
- Modificar la lógica interna de AsegurIA (`src/aseguria/`, `src/nodes/`) o del Perito (`src/perito/`) ni exponer `evaluar_riesgo` en los servidores FastMCP existentes.
- Modificar registros JSON, persistir resultados de riesgo o disparar peritaciones.
- Añadir dependencias externas nuevas fuera de `requirements.txt`.

## Decisions

### 1. Estructura de módulos en `src/riesgo/`
Se organiza el paquete en tres archivos con responsabilidades separadas:
- `src/riesgo/reglas.py`: lectura unificada en modo solo lectura de `data/db/siniestros_riesgo.json`, `data/db/siniestros_historico.json` y `data/db/siniestros_nuevos.json`, constantes `UMBRAL` y `REGLAS`, normalización de tipología para registros nuevos sin campo `tipo`, lógica pura de cálculo temporal y la tool `evaluar_riesgo(numero_siniestro: str) -> dict`.
- `src/riesgo/riesgo.py`: inicialización SSL (`truststore.inject_into_ssl()`), carga de `.env`, `SYSTEM_PROMPT`, instancia `riesgo_agent` (`LlmAgent` con `tools=[evaluar_riesgo]`), alias `root_agent` y arranque A2A en `PORT = 8003` mediante `to_a2a`.
- `src/riesgo/agent.py`: expone `root_agent` (igual que `src/orquestador/agent.py`) para que `adk web src` descubra el agente `riesgo` automáticamente.
- `src/riesgo/__init__.py`: marca el paquete Python.

*Alternativa considerada:* crear una carpeta raíz `agentes_adk/riesgo/`. Se descartó para mantener coherencia con el resto del proyecto y aprovechar `adk web src` sin duplicar convenciones.

### 2. Constantes deterministas en código (`REGLAS` y `UMBRAL`)
Las reglas y el umbral viven únicamente como constantes en `src/riesgo/reglas.py` y **nunca** se escriben en el `SYSTEM_PROMPT`:

```python
UMBRAL = 50

REGLAS = {
    "R1": {
        "nombre": "Frecuencia",
        "descripcion": "3 o más siniestros de la misma póliza en los 365 días anteriores",
        "puntos": 40,
        "ventana_dias": 365,
        "min_siniestros": 3,
    },
    "R2": {
        "nombre": "Importe alto",
        "descripcion": "Importe declarado superior a 3.000 €",
        "puntos": 30,
        "importe_limite": 3000.0,
    },
    "R3": {
        "nombre": "Repetición",
        "descripcion": "Otro siniestro del mismo tipo en los 180 días anteriores",
        "puntos": 20,
        "ventana_dias": 180,
    },
}
```

Criterio temporal exacto para antecedentes de un siniestro `s` con fecha `fecha_s`:
- Se filtran los registros `h` de `data/db/siniestros_riesgo.json` con `h["numero_poliza"] == s["numero_poliza"]`, `h["numero_siniestro"] != s["numero_siniestro"]` y fecha `fecha_h < fecha_s`.
- **R1:** cuenta `h` tal que `0 < (fecha_s - fecha_h).days <= 365`. Se cumple si el recuento es `>= 3`.
- **R2:** se cumple si `float(s["importe_estimado"]) > 3000.0`.
- **R3:** se cumple si existe al menos un `h` con `h["tipo"] == s["tipo"]` y `0 < (fecha_s - fecha_h).days <= 180`.
- **Decisión:** `sospechoso = puntuacion >= UMBRAL`.

*Alternativa considerada:* evaluar reglas mediante instrucciones en el prompt del LLM. Se descartó porque rompe el requisito de determinismo y auditabilidad.

### 3. Contrato de la tool única `evaluar_riesgo(numero_siniestro: str) -> dict`
La tool incluye docstring completo para que ADK/Gemini conozca cuándo invocarla y cómo interpretar su salida. Normaliza la entrada con `.strip().upper()`.

- **Siniestro encontrado:**
```json
{
  "encontrado": true,
  "numero_siniestro": "S-9004",
  "numero_poliza": "P-9001",
  "sospechoso": true,
  "veredicto": "SÍ",
  "puntuacion": 90,
  "umbral": 50,
  "motivos": [
    {
      "codigo": "R1",
      "nombre": "Frecuencia",
      "puntos": 40,
      "detalle": "3 siniestros previos de la póliza en los 365 días anteriores"
    },
    {
      "codigo": "R2",
      "nombre": "Importe alto",
      "puntos": 30,
      "detalle": "Importe declarado (4.500,00 €) superior a 3.000 €"
    },
    {
      "codigo": "R3",
      "nombre": "Repetición",
      "puntos": 20,
      "detalle": "1 siniestro previo del mismo tipo (danos_propios) en los 180 días anteriores"
    }
  ]
}
```
- **Siniestro inexistente o vacío:**
```json
{
  "encontrado": false,
  "error": "No existe ningún siniestro con el número S-0000."
}
```

Devolver `"encontrado": false` sin campos `sospechoso` ni `puntuacion` evita que el LLM interprete un error como veredicto `NO` (HU5).

### 4. Fuentes de datos unificadas en solo lectura y dataset `siniestros_riesgo.json`
El motor carga y unifica en memoria (solo lectura, deduplicando por `numero_siniestro` en este orden de prioridad):
1. `data/db/siniestros_riesgo.json` (9 siniestros propios para HU1–HU4).
2. `data/db/siniestros_historico.json` (histórico general de pólizas como `S-5001`..`S-5005`).
3. `data/db/siniestros_nuevos.json` (siniestros abiertos desde AsegurIA, ej. `S-2026-0001`).

Como los registros creados en `siniestros_nuevos.json` por AsegurIA almacenan `producto` y `descripcion` pero no incluyen el campo `tipo`, se aplica un helper determinista `_obtener_tipo(registro)`: si existe `tipo`, lo usa tal cual; si falta, infiere la categoría canónica (`lunas`, `robo`, `danos_agua`, `danos_propios`, `asistencia`, `urgencias`) a partir de palabras clave de `descripcion`, con fallback a `producto`.

El dataset `data/db/siniestros_riesgo.json` mantiene el esquema de `siniestros_historico.json` (`numero_siniestro`, `numero_poliza`, `fecha`, `tipo`, `descripcion`, `importe_estimado`, `estado`):

| Siniestro | Póliza | Fecha | Tipo | Importe (€) | Caso cubierto |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `S-9001` | `P-9001` | `2024-08-15` | `lunas` | 400.00 | Antecedente 1 de `S-9004` (R1) |
| `S-9002` | `P-9001` | `2024-11-20` | `asistencia` | 250.00 | Antecedente 2 de `S-9004` (R1) |
| `S-9003` | `P-9001` | `2025-02-10` | `danos_propios` | 1200.00 | Antecedente 3 de `S-9004` (R1 + R3) |
| `S-9004` | `P-9001` | `2025-05-10` | `danos_propios` | 4500.00 | **HU1 / HU6:** SÍ, 90 pts (R1 + R2 + R3) |
| `S-9101` | `P-9101` | `2024-06-01` | `lunas` | 300.00 | Antecedente sin efecto para `S-9102` |
| `S-9102` | `P-9101` | `2025-03-15` | `danos_agua` | 850.00 | **HU2:** NO, 0 pts (ninguna regla) |
| `S-9201` | `P-9201` | `2025-04-05` | `robo` | 3800.00 | **HU3:** NO, 30 pts (solo R2) |
| `S-9301` | `P-9301` | `2025-01-20` | `danos_agua` | 1500.00 | Antecedente de `S-9302` (R3) |
| `S-9302` | `P-9301` | `2025-04-12` | `danos_agua` | 4200.00 | **HU4:** SÍ, 50 pts (R2 + R3) |

### 5. Convivencia ADK Web, servidor A2A (`:8003`), integración en Orquestador y `.env`
- `src/riesgo/riesgo.py` lee `GEMINI_MODEL` (por defecto `gemini-3.5-flash-lite`) y `GEMINI_API_KEY` (con fallback a `GOOGLE_API_KEY` mediante asignación segura sin exponer claves).
- `adk web src` descubre `riesgo` directamente (`src/riesgo/__init__.py` y `src/riesgo/agent.py` → `root_agent`) para pruebas autónomas sin levantar otros procesos.
- `.venv\Scripts\python.exe src\riesgo\riesgo.py` levanta el servidor A2A en `http://127.0.0.1:8003` (`/.well-known/agent-card.json`) sin colisionar con `8000` (Orquestador), `8001` (Perito) ni `8002` (AsegurIA).
- `src/orquestador/orquestador.py` declara `riesgo_remoto = RemoteA2aAgent(name="RiesgoAgent", ..., agent_card="http://127.0.0.1:8003/.well-known/agent-card.json")`, lo añade a `sub_agents` y actualiza su `SYSTEM_PROMPT` para derivar a `RiesgoAgent` las consultas sobre sospecha o posible fraude de siniestros.
- Se añade `.env.example` en la raíz con las variables de entorno de ejemplo sin valores reales.

### 6. Prompt del agente (sin reglas ni umbral)
El `SYSTEM_PROMPT` de `riesgo_agent` únicamente define:
- Rol: Agente de Riesgo de Seguros Horizonte, dedicado exclusivamente a evaluar el riesgo de siniestros.
- Uso obligatorio de `evaluar_riesgo(numero_siniestro)` cuando el usuario aporte un número de siniestro.
- Comportamiento ante datos faltantes (pedir el número sin inventar nada ni llamar a la tool), ante `encontrado: false` (indicar que no existe sin dar SÍ/NO ni inventar datos) y ante consultas fuera de dominio (indicar que solo evalúa el riesgo de siniestros).
- Estilo de redacción: responder claramente SÍ o NO según `veredicto`, reportar `puntuacion` y cada motivo devuelto, y cuando `sospechoso` sea `true` hablar siempre de «posible fraude» y recomendar «revisión manual», nunca afirmar fraude confirmado.

## Risks / Trade-offs

- **[Inconsistencia de variable de entorno en Google ADK (`GOOGLE_API_KEY` vs `GEMINI_API_KEY`)]** → El proyecto usa `GEMINI_API_KEY` en `.env`, mientras que `google-genai`/`google-adk` puede leer cualquiera de las dos según versión; en `src/riesgo/riesgo.py` se garantiza fallback seguro (`setdefault`) sin modificar `.env`, y se documenta en `.env.example`.
- **[Variabilidad en la redacción del LLM al explicar motivos o el aviso de «posible fraude»]** → Se redactan instrucciones claras en el `SYSTEM_PROMPT`, se devuelven campos explícitos (`veredicto`, `puntuacion`, `motivos`) desde la tool y se validan las 7 historias de usuario mediante tests automatizados.
- **[Dependencia de certificados corporativos en Windows al invocar Gemini]** → Se inyecta `truststore.inject_into_ssl()` al inicio de `src/riesgo/riesgo.py`, siguiendo exactamente el patrón ya probado en `src/perito/perito.py` y `src/llm.py`.
