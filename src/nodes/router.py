import logging
import pathlib
import sys
from typing import Literal

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from pydantic import BaseModel, Field
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import ToolMessage

from mcp_client.mcp_client import (
    NOMBRES_TOOLS,
    extraer_resultado_tool,
    invocar_agente_mcp,
)
from state import AgentState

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
   - consulta_documentacion: dudas sobre coberturas, exclusiones, carencias, franquicias, plazos o qué hacer ante un daño/trámite (usa términos clave en query).
   - abrir_siniestro: si el cliente quiere abrir un siniestro o declara que ha sufrido un daño/incidente (p. ej. "se me ha roto una tubería en casa"). Si además pregunta qué hacer o si está cubierto, llama también a consulta_documentacion.
2. Después devuelve la clasificación (intent y product_type).

Reglas:
- No inventes datos ni llames a consultar_poliza / consultar_siniestro si falta un dato obligatorio (como el número de póliza o siniestro).
- No ocultes errores devueltos por las tools.
- Si es fuera_dominio, no ejecutes ninguna tool.
- Saludos, mensajes mixtos y consultas incompletas son siempre dentro_dominio.

Excepción para abrir_siniestro:
- A diferencia de las demás tools, SÍ debes llamar a abrir_siniestro en cuanto el cliente quiera abrir o declarar un siniestro, aunque falten datos.
- Pasa TODOS los datos que el cliente ya haya dado explícitamente en el historial (numero_poliza, descripcion de lo ocurrido si menciona el daño/incidente, fecha concreta y/o importe_estimado), sin omitir ninguno de los que sí dio y sin inventar ni asumir ninguno que falte (en particular, NUNCA pongas la fecha de hoy ni "hoy" si el cliente no dio una fecha concreta; deja en None lo que falte). Llámala una sola vez por turno; si devuelve missing_fields, no la vuelvas a llamar.
"""


def router(state: AgentState) -> dict:
    resultado = invocar_agente_mcp(
        messages=state["messages"],
        system_prompt=SYSTEM_PROMPT,
        response_format=ToolStrategy(Clasificacion),
    )
    clasif: Clasificacion = resultado["structured_response"]

    tool_results = {}
    for msg in resultado["messages"]:
        if isinstance(msg, ToolMessage) and msg.name in NOMBRES_TOOLS:
            tool_results[msg.name] = extraer_resultado_tool(msg)

    intent = "dentro_dominio" if tool_results else clasif.intent
    product_type = (
        None
        if (intent == "fuera_dominio" or clasif.product_type == "ninguno")
        else clasif.product_type
    )

    claim_data = None
    missing_fields = None
    error = None

    res_siniestro = tool_results.get("abrir_siniestro")
    if isinstance(res_siniestro, dict):
        if res_siniestro.get("success"):
            claim_data = res_siniestro.get("data")
            if not product_type and isinstance(claim_data, dict):
                product_type = claim_data.get("producto")
        elif res_siniestro.get("missing_fields"):
            missing_fields = res_siniestro["missing_fields"]
        elif res_siniestro.get("errors"):
            error = res_siniestro.get("message")

    logger.info(
        "Router -> intent=%s | product_type=%s | tools=%s | missing=%s | claim=%s",
        intent,
        product_type,
        list(tool_results),
        missing_fields,
        bool(claim_data),
    )
    return {
        "intent": intent,
        "product_type": product_type,
        "tool_results": tool_results,
        "claim_data": claim_data,
        "missing_fields": missing_fields,
        "error": error,
    }
