import os
from dotenv import load_dotenv
import uvicorn

from typing import Literal
from pydantic import BaseModel, Field
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent
import truststore
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)

truststore.inject_into_ssl()

load_dotenv()

PORT = 8000
HOST = os.environ.get("AGENT_HOST", "127.0.0.1")

class Clasificacion(BaseModel):
    intent: Literal["dentro_dominio", "fuera_dominio"] = Field(
        description="dentro_dominio para seguros, saludos, mensajes mixtos o incompletos; fuera_dominio para todo lo demás."
    )
    product_type: Literal["auto", "hogar", "salud", "ninguno"] = Field(
        default="ninguno",
        description="Producto mencionado o devuelto por una tool ('auto', 'hogar', 'salud'), o 'ninguno' si no aplica.",
    )

SYSTEM_PROMPT = """Eres el Orquestador de Seguros horizonte.
Tu trabajo es determinar a qué agente (AsegurIA o Perito) se debe enviar la consulta del cliente, y devolver la clasificación (intent y product_type).
Si la consulta requiere ejecutar alguna tool, debes invocar al agente correspondiente (AsegurIA o Perito) para que ejecute la tool y devuelva el resultado.

Reglas:
- No ocultes errores.
- Si es fuera_dominio, hazselo saber al usuario y di que tu no cubres ese tipo de consultas.
- Saludos, mensajes mixtos y consultas incompletas son siempre dentro_dominio.
"""

perito_remoto = RemoteA2aAgent(
    name="PeritoAgent",
    description="Perito de Seguros Horizonte: asigna peritos, consulta peritaciones, analiza fotos, valora daños y emite informes.",
    agent_card=f"http://127.0.0.1:8001{AGENT_CARD_WELL_KNOWN_PATH}",
)


orquestador_agent = LlmAgent(
    model="gemini-3.5-flash-lite",
    name="Orquestador",
    description="Orquestador de Seguros Horizonte que deriva consultas al agente adecuado.",
    instruction=SYSTEM_PROMPT,
    sub_agents=[perito_remoto]
)

root_agent = orquestador_agent

def main() -> None:
    # Make your agent A2A-compatible
    a2a_app = to_a2a(orquestador_agent, host=HOST, port=PORT)
    print("Running orquestador")
    uvicorn.run(a2a_app, host=HOST, port=PORT)

    
if __name__ == "__main__":
    main()