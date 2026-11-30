import logging
import pathlib
import sys

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from langgraph.types import interrupt

from state import AgentState

logger = logging.getLogger(__name__)


UMBRAL_IMPORTE = 3000.0

PATRONES_QUEJA: tuple[str, ...] = (
    "queja",
    "reclamación",
    "hoja de reclamaciones",
    "denuncia",
    "servicio de atención al cliente",
    "hablar con una persona",
    "hablar con un humano", 
    "agente humano", 
    "hablar con un agente"
)


# helpper
def _es_queja_o_peticion_humano(texto: str) -> bool:
    if not texto:
        return False
    texto = texto.lower()
    for patron in PATRONES_QUEJA:
        if patron in texto:
            return True
    return False


def _extraer_texto_ultimo_mensaje(state: AgentState) -> str:
    mensajes = state.get("messages") or []
    if not mensajes:
        return ""
    ultimo = mensajes[-1]
    if hasattr(ultimo, "content"):
        return str(ultimo.content)
    if isinstance(ultimo, dict):
        return str(ultimo.get("content", ""))
    return ""


def reglas_negocio(state: AgentState) -> dict:
    motivos: list[str] = []

    # importe estimado del siniestro > 3.000 €
    claim_data = state.get("claim_data")
    if isinstance(claim_data, dict):
        importe = claim_data.get("importe_estimado") or 0
        if importe > UMBRAL_IMPORTE:
            motivos.append(f"Importe estimado ({importe:.2f} €) supera el umbral de {UMBRAL_IMPORTE:.0f} €")

    # queja formal o petición explícita de agente humano
    texto_usuario = _extraer_texto_ultimo_mensaje(state)
    if _es_queja_o_peticion_humano(texto_usuario):
        motivos.append("Queja formal o solicitud de atención humana")

    # la búsqueda en documentación no encontró fragmentos relevantes
    tool_results = state.get("tool_results") or {}
    if "consulta_documentacion" in tool_results and not tool_results["consulta_documentacion"]:
        motivos.append("No se encontró información en la documentación disponible")

    requires_human = bool(motivos)
    logger.info("Reglas negocio -> requires_human=%s | motivos=%s", requires_human, motivos)
    return {"requires_human": requires_human}


def intervencion_humana(state: AgentState) -> dict:
    decision = interrupt({
        "mensaje": "Este caso requiere revisión humana. ¿Aprobar?",
        "claim_data": state.get("claim_data"),
        "ultimo_mensaje": _extraer_texto_ultimo_mensaje(state),
    })
    return {"human_decision": decision}


if __name__ == "__main__":
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Command

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    print("=== 1. Pruebas unitarias de reglas_negocio ===")
    casos = [
        (
            "Siniestro 8.000 € (debe derivar)",
            {"messages": [{"role": "user", "content": "Abrir siniestro"}], "claim_data": {"importe_estimado": 8000.0}},
        ),
        (
            "Siniestro 450 € (NO debe derivar)",
            {"messages": [{"role": "user", "content": "Abrir siniestro"}], "claim_data": {"importe_estimado": 450.0}},
        ),
        (
            "Queja formal (debe derivar)",
            {"messages": [{"role": "user", "content": "Quiero poner una reclamación formal"}]},
        ),
        (
            "RAG sin resultados (debe derivar)",
            {"messages": [{"role": "user", "content": "Pregunta rara"}], "tool_results": {"consulta_documentacion": []}},
        ),
    ]
    for nombre, estado in casos:
        salida = reglas_negocio(estado)
        print(f"  - {nombre} -> {salida}")

    print("\n=== 2. Prueba de interrupt + resume (Historia 4: 8.000 €) ===")
    mini = StateGraph(AgentState)
    mini.add_node("reglas_negocio", reglas_negocio)
    mini.add_node("intervencion_humana", intervencion_humana)
    mini.add_edge(START, "reglas_negocio")
    mini.add_conditional_edges(
        "reglas_negocio",
        lambda s: "intervencion_humana" if s.get("requires_human") else END,
    )
    mini.add_edge("intervencion_humana", END)
    mini_graph = mini.compile(checkpointer=MemorySaver())

    config = {"configurable": {"thread_id": "test-hitl-8000"}}
    estado_inicial = {
        "messages": [{"role": "user", "content": "Quiero abrir un siniestro de 8.000 euros"}],
        "claim_data": {
            "numero_poliza": "P-10023",
            "producto": "auto",
            "descripcion": "Colisión frontal",
            "fecha": "2026-01-15",
            "importe_estimado": 8000.0,
        },
    }

    pausado = mini_graph.invoke(estado_inicial, config=config)
    print(f"  Pausado -> requires_human={pausado.get('requires_human')} | __interrupt__={pausado.get('__interrupt__')}")

    reanudado = mini_graph.invoke(
        Command(resume={"aprobado": True, "comentario": "Aprobado por perito"}),
        config=config,
    )
    print(f"  Reanudado -> human_decision={reanudado.get('human_decision')}")



    