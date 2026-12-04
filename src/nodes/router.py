import asyncio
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
from langchain_mcp_adapters.client import MultiServerMCPClient

from llm import get_llm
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

# Las tools viven en el servidor MCP (src/tools/tools.py), lanzado automáticamente por stdio.
TOOLS_SCRIPT = str(pathlib.Path(__file__).resolve().parents[1] / "tools" / "tools.py")
NOMBRES_TOOLS = {"consulta_documentacion", "consultar_poliza", "consultar_siniestro", "abrir_siniestro"}

_cliente_mcp = MultiServerMCPClient(
    {
        "asegurIA": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [TOOLS_SCRIPT],
        }
    }
)
_tools_mcp = None


async def _get_tools_mcp():
    """Obtiene y cachea la definición de las tools desde el servidor MCP por stdio."""
    global _tools_mcp
    if _tools_mcp is None:
        try:
            _tools_mcp = await _cliente_mcp.get_tools()
        except Exception as exc:
            raise RuntimeError(
                f"No se pudo iniciar o conectar con el servidor MCP por stdio ({TOOLS_SCRIPT})."
            ) from exc
    return _tools_mcp


def _extraer_resultado_tool(msg: ToolMessage):
    """Extrae el dict/list devuelto por una tool (MCP con bloques/artifact o JSON plano)."""
    artifact = getattr(msg, "artifact", None)
    if isinstance(artifact, dict) and "structured_content" in artifact:
        sc = artifact["structured_content"]
        # FastMCP envuelve retornos no-dict (p. ej. list[dict]) en {"result": ...}
        if isinstance(sc, dict) and list(sc.keys()) == ["result"]:
            return sc["result"]
        return sc

    contenido = msg.content
    if isinstance(contenido, list):
        textos = [
            b["text"]
            for b in contenido
            if isinstance(b, dict) and b.get("type") == "text" and "text" in b
        ]
        if not textos:
            return []
        contenido = "\n".join(textos)

    if isinstance(contenido, str):
        try:
            return json.loads(contenido)
        except json.JSONDecodeError:
            return contenido

    return contenido


async def _invocar(messages):
    tools = await _get_tools_mcp()
    # Se instancia el agente por turno para que el cliente async del LLM use siempre
    # el event loop actual de asyncio.run(), y checkpointer=False para no heredar
    # el SqliteSaver síncrono del grafo principal.
    agente = create_agent(
        model=get_llm(),
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        response_format=ToolStrategy(Clasificacion),
        checkpointer=False,
    )
    return await agente.ainvoke({"messages": messages})


def router(state: AgentState) -> dict:
    # Nodo síncrono (el grafo usa SqliteSaver síncrono); las tools MCP son async.
    resultado = asyncio.run(_invocar(state["messages"]))
    clasif: Clasificacion = resultado["structured_response"]

    tool_results = {}
    for msg in resultado["messages"]:
        if isinstance(msg, ToolMessage) and msg.name in NOMBRES_TOOLS:
            tool_results[msg.name] = _extraer_resultado_tool(msg)

    intent = "dentro_dominio" if tool_results else clasif.intent
    product_type = None if (intent == "fuera_dominio" or clasif.product_type == "ninguno") else clasif.product_type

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
