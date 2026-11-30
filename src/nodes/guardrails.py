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
