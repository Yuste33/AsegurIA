from langgraph.graph import StateGraph, START, END

from state import AgentState


def echo_node(state: AgentState) -> dict:
    """Lee el último mensaje del usuario y añade una respuesta fija."""
    ultimo = state["messages"][-1]["content"]
    respuesta = {"role": "assistant", "content": f"Has dicho: {ultimo}"}
    # 'messages' no tiene reducer, así que devolvemos la lista completa
    return {"messages": state["messages"] + [respuesta]}


def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node("echo", echo_node)
    builder.add_edge(START, "echo")
    builder.add_edge("echo", END)
    return builder.compile()


graph = build_graph()


if __name__ == "__main__":
    estado_inicial: AgentState = {
        "messages": [{"role": "user", "content": "¿Mi seguro de auto cubre lunas?"}],
        "intent": None,
        "product_type": None,
        "policy_number": None,
        "claim_data": None,
        "retrieved_docs": None,
        "requires_human": False,
        "error": None,
        "missing_fields": None
    }
    
    estado_final = graph.invoke(estado_inicial)
    for m in estado_final["messages"]:
        print(f"{m['role']}: {m['content']}")
    print("\nEstado final:", estado_final)
