import os
import logging
import pathlib
import sqlite3
from typing import Literal

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import StateGraph, START, END

from state import AgentState
from nodes.router import router
from nodes.guardrails import reglas_negocio, intervencion_humana
from nodes.respuesta import respuesta, guardrails_salida
import truststore
truststore.inject_into_ssl()

from dotenv import load_dotenv
from langfuse import get_client
from langfuse.langchain import CallbackHandler

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

langfuse = get_client()
langfuse_handler = CallbackHandler()

CHECKPOINT_DB = ROOT_DIR / "checkpoints.db"


def create_sqlite_checkpointer(db_path: pathlib.Path = CHECKPOINT_DB) -> SqliteSaver:
    """Crea un checkpointer SQLite persistente en disco para la memoria entre turnos."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    return SqliteSaver(conn)


def decidir_ruta(state: AgentState) -> Literal["reglas_negocio", "respuesta"]:
    return "respuesta" if state.get("intent") == "fuera_dominio" else "reglas_negocio"


def decidir_humano(state: AgentState) -> Literal["intervencion_humana", "respuesta"]:
    return "intervencion_humana" if state.get("requires_human") else "respuesta"


def build_graph(checkpointer=None):
    builder = StateGraph(AgentState)
    builder.add_node("router", router)
    builder.add_node("reglas_negocio", reglas_negocio)
    builder.add_node("intervencion_humana", intervencion_humana)
    builder.add_node("respuesta", respuesta)
    builder.add_node("guardrails_salida", guardrails_salida)

    builder.add_edge(START, "router")
    builder.add_conditional_edges("router", decidir_ruta)
    builder.add_conditional_edges("reglas_negocio", decidir_humano)
    builder.add_edge("intervencion_humana", "respuesta")
    builder.add_edge("respuesta", "guardrails_salida")
    builder.add_edge("guardrails_salida", END)
    compiled = builder.compile(checkpointer=checkpointer or create_sqlite_checkpointer())
    return compiled.with_config(
    {
        "callbacks": [langfuse_handler],
        "metadata": {
            "agent_name": "AsegurIA",
            "prompt_version": "A",
            "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        },
    }
)

graph = build_graph()