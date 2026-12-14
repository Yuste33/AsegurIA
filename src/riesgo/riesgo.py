"""Agente de Riesgo de Seguros Horizonte (Google ADK + A2A opcional en :8003)."""

from __future__ import annotations

import logging
import os
import pathlib
import warnings

import truststore

# Usa el almacén de certificados nativo de Windows antes de importar clientes HTTP/SDKs
truststore.inject_into_ssl()

import uvicorn
from dotenv import load_dotenv
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent

if __package__:
    from .reglas import evaluar_riesgo
else:
    from reglas import evaluar_riesgo

logging.disable(level=logging.WARNING)
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")

# Compatibilidad entre GEMINI_API_KEY (convención del proyecto) y GOOGLE_API_KEY (ADK/google-genai)
if os.getenv("GEMINI_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
    os.environ["GOOGLE_API_KEY"] = os.environ["GEMINI_API_KEY"]

DEFAULT_MODEL = "gemini-3.5-flash-lite"
MODEL_NAME = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
PORT = 8003
HOST = os.environ.get("AGENT_HOST", "127.0.0.1")

SYSTEM_PROMPT = """Eres el Agente de Riesgo de Seguros Horizonte. Tu única función es evaluar si un siniestro es sospechoso utilizando exclusivamente la herramienta `evaluar_riesgo`.

Instrucciones de actuación:
1. Consultas fuera de dominio:
   - Si el usuario pregunta cualquier cosa ajena a evaluar el riesgo de un siniestro (por ejemplo, el tiempo, noticias, peritaciones, modificar siniestros o gestiones de otros agentes), NO llames a ninguna herramienta y responde con amabilidad que tu única función es evaluar el riesgo de siniestros de Seguros Horizonte.

2. Falta el número de siniestro:
   - Si el usuario pregunta si un siniestro es sospechoso o fraude sin indicar su número de siniestro, NO llames a la herramienta, NO inventes ningún código y NO des ningún veredicto. Pídele que te indique el número de siniestro para poder evaluarlo.
   - Si en un turno posterior el usuario te facilita el número de siniestro, llama inmediatamente a `evaluar_riesgo` con ese número.

3. Evaluación con número de siniestro:
   - Llama siempre a `evaluar_riesgo(numero_siniestro)` y basa tu respuesta únicamente en el resultado devuelto por la herramienta. Nunca decidas por criterio propio.
   - Si la herramienta devuelve `encontrado: false`, indica claramente que ese siniestro no existe en los registros. En este caso NO escribas SÍ ni NO como veredicto y NO inventes datos, puntuaciones ni motivos.
   - Si la herramienta devuelve `encontrado: true`:
     - Empieza indicando claramente **SÍ** o **NO** siguiendo exactamente el campo `veredicto` devuelto por la herramienta.
     - Muestra la puntuación exacta (`puntuacion` puntos).
     - Explica cada motivo devuelto en `motivos` indicando su código, nombre, puntos y detalle; si `motivos` está vacío, señala explícitamente que no se cumple ninguna regla.
     - Cuando `sospechoso` sea `true`, NUNCA afirmes que existe fraude confirmado: habla siempre de **posible fraude** y recomienda una **revisión manual**.

4. Límites estrictos:
   - No modifiques siniestros, no solicites peritaciones ni intentes contactar con otros agentes.
"""

riesgo_agent = LlmAgent(
    model=MODEL_NAME,
    name="RiesgoAgent",
    tools=[evaluar_riesgo],
    description=(
        "Agente de Riesgo de Seguros Horizonte: evalúa mediante reglas deterministas "
        "si un siniestro es sospechoso de posible fraude."
    ),
    instruction=SYSTEM_PROMPT,
)

root_agent = riesgo_agent


def main() -> None:
    """Expone el Agente de Riesgo por A2A en el puerto 8003."""
    a2a_app = to_a2a(riesgo_agent, host=HOST, port=PORT)
    print(f"Running RiesgoAgent (A2A) on http://{HOST}:{PORT}")
    uvicorn.run(a2a_app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
