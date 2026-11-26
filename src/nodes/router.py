import json
import logging
import pathlib
import sys
from typing import Literal, Optional

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import ToolMessage

from llm import get_llm
from state import AgentState
from tools.tools import consulta_documentacion, consultar_poliza, consultar_siniestro

logger = logging.getLogger(__name__)


class Clasificacion(BaseModel):
    intent: Literal["dentro_dominio", "fuera_dominio"] = Field(
        description="dentro_dominio para seguros, saludos, mensajes mixtos o incompletos; fuera_dominio para todo lo demás."
    )
    product_type: Literal["auto", "hogar", "salud", "ninguno"] = Field(
        default="ninguno",
        description="Producto mencionado o devuelto por una tool ('auto', 'hogar', 'salud'), o 'ninguno' si no aplica.",
    )


SYSTEM_PROMPT = """Eres el router de AsegurIA (Seguros Horizonte).

1. Primero ejecuta las tools necesarias si la consulta lo requiere:
   - consultar_poliza / consultar_siniestro: si el cliente da un número de póliza o siniestro.
   - consulta_documentacion: dudas sobre coberturas, exclusiones, carencias, franquicias o trámites (usa términos clave en query).
2. Después devuelve la clasificación (intent y product_type).

Reglas:
- No inventes datos ni llames a una tool si falta un dato obligatorio (como el número de póliza).
- No ocultes errores devueltos por las tools.
- Si es fuera_dominio, no ejecutes ninguna tool.
- Saludos, mensajes mixtos y consultas incompletas son siempre dentro_dominio.
"""

TOOLS = [consulta_documentacion, consultar_poliza, consultar_siniestro]
NOMBRES_TOOLS = {t.name for t in TOOLS}

agente = create_agent(
    model=get_llm(),
    tools=TOOLS,
    system_prompt=SYSTEM_PROMPT,
    response_format=ToolStrategy(Clasificacion),
)


def router(state: AgentState) -> dict:
    resultado = agente.invoke({"messages": state["messages"]})
    clasif: Clasificacion = resultado["structured_response"]

    tool_results = {}
    for msg in resultado["messages"]:
        if isinstance(msg, ToolMessage) and msg.name in NOMBRES_TOOLS:
            try:
                tool_results[msg.name] = json.loads(msg.content)
            except (json.JSONDecodeError, TypeError):
                tool_results[msg.name] = msg.content

    intent = "dentro_dominio" if tool_results else clasif.intent
    product_type = None if (intent == "fuera_dominio" or clasif.product_type == "ninguno") else clasif.product_type

    logger.info("Router -> intent=%s | product_type=%s | tools=%s", intent, product_type, list(tool_results))
    return {"intent": intent, "product_type": product_type, "tool_results": tool_results}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    frases = [
        "Quiero saber el estado de mi póliza P-10023",
        "¿Qué tiempo hace hoy?",
        "Hola, buenos días",
        "¿Mi seguro de auto cubre lunas? Y de paso, ¿quién ganó el partido?",
        "Quiero abrir un siniestro",
    ]
    for f in frases:
        salida = router({"messages": [{"role": "user", "content": f}]})
        print(f"\n>>> {f}\n    intent={salida['intent']} | product_type={salida['product_type']} | tools={list(salida['tool_results'])}")
