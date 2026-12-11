import logging
import pathlib
import sys

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from langgraph.types import interrupt

from state import AgentState
from tools.tools import registrar_siniestro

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

    # Si no hace falta revisión humana, el siniestro validado se registra directamente
    if not requires_human and _es_borrador_pendiente(claim_data):
        return {"requires_human": False, "claim_data": registrar_siniestro(claim_data)}
    return {"requires_human": requires_human}


def _es_borrador_pendiente(claim_data) -> bool:
    """True si hay un borrador de siniestro validado que aún no tiene número asignado."""
    return isinstance(claim_data, dict) and not claim_data.get("numero_siniestro")


def intervencion_humana(state: AgentState) -> dict:
    decision = interrupt({
        "mensaje": "Este caso requiere revisión humana. ¿Aprobar?",
        "claim_data": state.get("claim_data"),
        "ultimo_mensaje": _extraer_texto_ultimo_mensaje(state),
    })

    # Solo se registra el siniestro si el agente humano lo aprueba
    claim_data = state.get("claim_data")
    aprobado = isinstance(decision, dict) and decision.get("aprobado")
    if aprobado and _es_borrador_pendiente(claim_data):
        return {"human_decision": decision, "claim_data": registrar_siniestro(claim_data)}
    return {"human_decision": decision}
