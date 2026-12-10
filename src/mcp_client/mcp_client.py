import asyncio
import json
import pathlib
import sys

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient

from llm import get_llm

# Los servidores MCP se levantan aparte (uno por terminal), ver mcp_server.py
URL_ASEGURIA = "http://127.0.0.1:8010/mcp"
URL_PERITO = "http://127.0.0.1:8011/mcp"
NOMBRES_TOOLS = {
    "consulta_documentacion",
    "consultar_poliza",
    "consultar_siniestro",
    "abrir_siniestro",
}
NOMBRE_PERITO_TOOLS = {
    "asignar_perito",
    "analizar_fotos",
    "valorar_dano",
    "emitir_informe",
    "consultar_peritacion",
}

_cliente_mcp = MultiServerMCPClient(
    {
        "asegurIA": {
            "transport": "streamable_http",
            "url": URL_ASEGURIA,
        }
    }
)


_cliente_perito = MultiServerMCPClient(
    {
        "perito": {
            "transport": "streamable_http",
            "url": URL_PERITO,
        }
    }
)

_tools_mcp = None
_tools_perito = None

async def _get_tools_mcp():
    """Obtiene y cachea las tools del servidor MCP de AsegurIA (HTTP)."""
    global _tools_mcp
    if _tools_mcp is None:
        try:
            _tools_mcp = await _cliente_mcp.get_tools()
        except Exception as exc:
            raise RuntimeError(
                f"No se pudo conectar con el servidor MCP de AsegurIA ({URL_ASEGURIA}). "
                "¿Está levantado?"
            ) from exc
    return _tools_mcp


async def _get_tools_perito():
    """Obtiene y cachea las tools del servidor MCP del perito (HTTP)."""
    global _tools_perito
    if _tools_perito is None:
        try:
            _tools_perito = await _cliente_perito.get_tools()
        except Exception as exc:
            raise RuntimeError(
                f"No se pudo conectar con el servidor MCP del perito ({URL_PERITO}). "
                "¿Está levantado?"
            ) from exc
    return _tools_perito


def extraer_resultado_tool(msg: ToolMessage):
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


async def _invocar_agente_mcp_async(messages, system_prompt: str, response_format):
    """Ejecuta el agente ReAct con las tools MCP mediante ainvoke."""
    tools = await _get_tools_mcp()
    # Se instancia el agente por turno para que el cliente async del LLM use siempre
    # el event loop actual de asyncio.run(), y checkpointer=False para no heredar
    # el SqliteSaver síncrono del grafo principal.
    agente = create_agent(
        model=get_llm(),
        tools=tools,
        system_prompt=system_prompt,
        response_format=response_format,
        checkpointer=False,
    )
    return await agente.ainvoke({"messages": messages})


def invocar_agente_mcp(messages, system_prompt: str, response_format):
    """Fachada síncrona para invocar el agente MCP (encapsula asyncio.run y ainvoke)."""
    return asyncio.run(
        _invocar_agente_mcp_async(messages, system_prompt, response_format)
    )
