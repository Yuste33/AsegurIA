from typing import TypedDict, Optional, List

class AgentState(TypedDict):
    messages: List[dict]
    intent: Optional[str]          # "consulta_cobertura" | "consulta_poliza" |
                                    # "consulta_siniestro" | "abrir_siniestro" |
                                    # "fuera_dominio"
    product_type: Optional[str]    # "auto" | "hogar" | "salud"
    policy_number: Optional[str]
    claim_data: Optional[dict]
    retrieved_docs: Optional[List[str]]
    requires_human: bool
    error: Optional[str]
    missing_fields: Optional[List[str]]