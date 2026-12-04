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

SERVER_SCRIPT = str(
    pathlib.Path(__file__).resolve().parents[1] / "mcp_server" / "mcp_server.py"
)
NOMBRES_TOOLS = {
    "consulta_documentacion",
    "consultar_poliza",
    "consultar_siniestro",
    "abrir_siniestro",
}

_cliente_mcp = MultiServerMCPClient(
    {
        "asegurIA": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [SERVER_SCRIPT],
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
                f"No se pudo iniciar o conectar con el servidor MCP por stdio ({SERVER_SCRIPT})."
            ) from exc
    return _tools_mcp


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
