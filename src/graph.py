import logging
from typing import Literal
from langgraph.graph import StateGraph, START, END

from state import AgentState
from nodes.router import router


def reglas_negocio(state: AgentState) -> dict:
    return {}


def respuesta(state: AgentState) -> dict:
    return {}


def decidir_ruta(state: AgentState) -> Literal["reglas_negocio", "respuesta"]:
    return "respuesta" if state.get("intent") == "fuera_dominio" else "reglas_negocio"


def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node("router", router)
    builder.add_node("reglas_negocio", reglas_negocio)
    builder.add_node("respuesta", respuesta)

    builder.add_edge(START, "router")
    builder.add_conditional_edges("router", decidir_ruta)
    builder.add_edge("reglas_negocio", "respuesta")
    builder.add_edge("respuesta", END)
    return builder.compile()


graph = build_graph()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    for frase in ["Quiero saber el estado de mi póliza P-10023", "¿Qué tiempo hace hoy?"]:
        res = graph.invoke({"messages": [{"role": "user", "content": frase}]})
        print(f"\n>>> {frase}\n    intent={res['intent']} | product_type={res['product_type']} | tools={list(res['tool_results'])}")
