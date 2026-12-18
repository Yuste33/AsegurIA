import asyncio
import logging
import os
import pathlib
import sys
import warnings
from typing import AsyncGenerator

import truststore

# Usa el almacén de certificados nativo de Windows antes de importar clientes HTTP/SDKs
truststore.inject_into_ssl()

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import uvicorn
from dotenv import load_dotenv
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event
from google.genai import types
from langgraph.types import Command

from graph import graph

logging.disable(level=logging.WARNING)
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

load_dotenv()

PORT = 8002
HOST = os.environ.get("AGENT_HOST", "127.0.0.1")
PALABRAS_APROBAR = {"aprobar", "aprobado", "apruebo", "si", "sí", "s", "ok", "yes", "y"}


def _extraer_texto(ctx: InvocationContext) -> str:
    """Obtiene el texto del mensaje del usuario recibido por A2A."""
    if not ctx.user_content or not ctx.user_content.parts:
        return ""
    return "".join(part.text or "" for part in ctx.user_content.parts).strip()


class AsegurIAAgent(BaseAgent):
    """Adaptador ADK que expone el grafo LangGraph de AsegurIA sin modificar su lógica."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        texto = _extraer_texto(ctx)
        # La sesión A2A se usa como thread_id y session_id de Langfuse
        config = {
            "configurable": {"thread_id": ctx.session.id},
            "metadata": {"langfuse_session_id": ctx.session.id},
        }

        # Si el turno anterior quedó pausado en intervencion_humana, este mensaje es la decisión
        estado = await asyncio.to_thread(graph.get_state, config)
        if estado.interrupts:
            primera_palabra = texto.lower().split(" ")[0].strip(".,;:!¡¿?") if texto else ""
            decision = {
                "aprobado": primera_palabra in PALABRAS_APROBAR,
                "comentario": texto or "Sin comentario",
            }
            entrada = Command(resume=decision)
        else:
            entrada = {"messages": [{"role": "user", "content": texto}]}

        # graph.invoke es síncrono y usa asyncio.run internamente: se ejecuta en otro hilo
        resultado = await asyncio.to_thread(graph.invoke, entrada, config)

        if resultado.get("__interrupt__"):
            info = resultado["__interrupt__"][0].value
            respuesta = (
                "[REVISIÓN HUMANA REQUERIDA]\n"
                f"Contexto: {info}\n"
                "Responde 'aprobar' o 'rechazar' seguido de un comentario."
            )
        else:
            ultimo = resultado["messages"][-1]
            respuesta = ultimo.content if hasattr(ultimo, "content") else str(ultimo)

        yield Event(
            author=self.name,
            invocation_id=ctx.invocation_id,
            content=types.Content(role="model", parts=[types.Part(text=str(respuesta))]),
        )


aseguria_agent = AsegurIAAgent(
    name="AsegurIAAgent",
    description=(
        "AsegurIA de Seguros Horizonte: resuelve dudas de coberturas y exclusiones (RAG), "
        "consulta pólizas y siniestros y guía la apertura de nuevos siniestros."
    ),
)


def main() -> None:
    # Hace el agente compatible con A2A
    a2a_app = to_a2a(aseguria_agent, host=HOST, port=PORT)
    print("Running AsegurIA")
    uvicorn.run(a2a_app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
