from typing import Annotated, List, Literal, Optional

from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    # Historial de la conversación (solo mensajes del cliente y del asistente).
    # add_messages: los nodos devuelven SOLO los mensajes nuevos y se añaden al final.
    messages: Annotated[list, add_messages]

    # Clasificación del router (Paso 5)
    intent: Optional[Literal["dentro_dominio", "fuera_dominio"]]
    product_type: Optional[Literal["auto", "hogar", "salud"]]

    # Resultados de las tools del turno actual: {nombre_tool: salida}.
    # SIN reducer → se sustituye en cada turno (no arrastra datos de turnos anteriores).
    tool_results: Optional[dict]

    policy_number: Optional[str]
    claim_data: Optional[dict]
    requires_human: bool
    error: Optional[str]
    missing_fields: Optional[List[str]]
    human_decision:Optional[object]