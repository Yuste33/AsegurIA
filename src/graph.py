import logging
from typing import Literal
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, START, END

from state import AgentState
from nodes.router import router
from nodes.guardrails import reglas_negocio, intervencion_humana
from nodes.respuesta import respuesta, guardrails_salida


def decidir_ruta(state: AgentState) -> Literal["reglas_negocio", "respuesta"]:
    return "respuesta" if state.get("intent") == "fuera_dominio" else "reglas_negocio"


def decidir_humano(state: AgentState) -> Literal["intervencion_humana", "respuesta"]:
    return "intervencion_humana" if state.get("requires_human") else "respuesta"


def build_graph():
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
    return builder.compile(checkpointer=MemorySaver())


graph = build_graph()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    frases = [
        "¿Mi seguro de auto cubre lunas?",
        "Quiero saber el estado de mi póliza P-10023",
        "¿Qué tiempo hace hoy?",
    ]
    for i, frase in enumerate(frases, start=1):
        config = {"configurable": {"thread_id": f"demo-{i}"}}
        res = graph.invoke({"messages": [{"role": "user", "content": frase}]}, config=config)
        respuesta_final = res["messages"][-1].content
        print(
            f"\n>>> {frase}\n"
            f"    intent={res['intent']} | product_type={res['product_type']} | "
            f"requires_human={res.get('requires_human')} | tools={list(res['tool_results'])}\n"
            f"    AsegurIA: {respuesta_final}"
        )
