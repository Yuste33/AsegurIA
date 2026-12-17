"""Paso 8 — Nodo de respuesta final consistente y guardrails de salida."""
import json
import logging
import os
import pathlib
import re
import sys

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from llm import get_llm
from state import AgentState

logger = logging.getLogger(__name__)

MENSAJE_FUERA_DOMINIO = (
    "Lo siento, soy AsegurIA, el asistente virtual de Seguros Horizonte. "
    "Solo puedo ayudarte con consultas sobre seguros de auto, hogar o salud, "
    "estado de pólizas y gestión de siniestros."
)

REGLAS_BASE = """Eres AsegurIA, el asistente virtual de Seguros Horizonte.
Redacta una respuesta clara, amable y concisa en español para el cliente usando ÚNICAMENTE la información del contexto de este turno y el historial de la conversación.

Reglas estrictas:
1. NUNCA inventes datos (números de póliza, siniestros, importes, fechas ni coberturas).
2. Si en `tool_results` hay resultados de `consulta_documentacion`, responde basándote en ellos y CITA SIEMPRE el documento y la sección de origen (por ejemplo: "Según las Condiciones Generales — Seguro de Automóvil, Artículo 2 — Coberturas > 2.5 Rotura de lunas...").
3. Si en `tool_results` hay resultados de `consultar_poliza` o `consultar_siniestro`, muestra solo los datos reales devueltos. Si `success` es False, informa del mensaje de error tal cual.
4. Si `missing_fields` tiene campos, pide al cliente exactamente esos datos que faltan para poder abrir el siniestro (indica que la fecha va en formato AAAA-MM-DD y el importe en euros), sin asumir ningún valor.
5. Si `error` tiene un mensaje de validación, explica qué debe corregir el cliente.
6. Si hay `claim_data` con `numero_siniestro`, confirma que el siniestro ha quedado registrado con ese número y su resumen, e indica que el siguiente paso es la asignación de un perito. Si hay `claim_data` sin `numero_siniestro` (pendiente de revisión o rechazado), no menciones ningún número de siniestro.
7. Si hay `human_decision`, comunica claramente la resolución del agente humano al cliente.
"""

FORMATO_VARIANTE_A = """
Formato obligatorio de respuesta (Variante A):
Estructura SIEMPRE tu respuesta en estos tres apartados exactos:
- **Resumen**: respuesta directa en 1-2 frases.
- **Detalle**: explicación con los datos exactos, condiciones y cita de fuente si aplica.
- **Siguiente paso**: acción concreta recomendada al cliente.
"""

FORMATO_VARIANTE_B = """
Formato obligatorio de respuesta (Variante B):
Responde de forma breve y natural en texto corrido (sin encabezados, sin apartados fijos ni listas innecesarias), manteniendo todas las reglas anteriores y las citas de fuente cuando aplique.
"""

SYSTEM_PROMPT = REGLAS_BASE + FORMATO_VARIANTE_A

PROMPTS_POR_VARIANTE = {
    "A": REGLAS_BASE + FORMATO_VARIANTE_A,
    "B": REGLAS_BASE + FORMATO_VARIANTE_B,
}


def _formatear_contexto(state: AgentState) -> str:
    contexto = {
        "intent": state.get("intent"),
        "product_type": state.get("product_type"),
        "tool_results": state.get("tool_results") or {},
        "claim_data": state.get("claim_data"),
        "missing_fields": state.get("missing_fields"),
        "error": state.get("error"),
        "requires_human": state.get("requires_human", False),
        "human_decision": state.get("human_decision"),
    }
    return json.dumps(contexto, ensure_ascii=False, indent=2)


def _extraer_texto(content: object) -> str:
    """Extrae texto limpio de `AIMessage.content` (sea str o lista de bloques Gemini)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        partes = [
            bloque["text"]
            for bloque in content
            if isinstance(bloque, dict) and bloque.get("type") == "text" and "text" in bloque
        ]
        if partes:
            return "".join(partes)
    return str(content)


def respuesta(state: AgentState, config: RunnableConfig | None = None) -> dict:
    """Genera la respuesta final del asistente unificando todas las ramas del grafo."""
    if state.get("intent") == "fuera_dominio":
        logger.info("Respuesta -> fuera_dominio (mensaje controlado)")
        return {"messages": [AIMessage(content=MENSAJE_FUERA_DOMINIO)]}

    configurable = (config or {}).get("configurable") or {}
    variante = str(configurable.get("prompt_version") or os.getenv("PROMPT_VERSION", "A")).upper()
    system_prompt = PROMPTS_POR_VARIANTE.get(variante, PROMPTS_POR_VARIANTE["A"])

    contexto_json = _formatear_contexto(state)
    mensajes = [
        SystemMessage(content=f"{system_prompt}\n\nContexto del turno:\n{contexto_json}"),
        *state["messages"],
    ]

    llm = get_llm()
    ai_msg = llm.invoke(mensajes)
    contenido = _extraer_texto(ai_msg.content).strip()

    logger.info("Respuesta generada [variante=%s] (%d caracteres)", variante, len(contenido))
    return {"messages": [AIMessage(content=contenido)]}


def guardrails_salida(state: AgentState) -> dict:
    mensajes = state.get("messages") or []
    if not mensajes:
        return {}

    ultimo = mensajes[-1]
    if not isinstance(ultimo, AIMessage):
        return {}

    texto = ultimo.content if isinstance(ultimo.content, str) else str(ultimo.content)
    modificado = False

    # Fuera de dominio
    if state.get("intent") == "fuera_dominio" and texto != MENSAJE_FUERA_DOMINIO:
        logger.warning("Guardrail salida -> sustituida respuesta fuera de dominio")
        return {"messages": [AIMessage(id=ultimo.id, content=MENSAJE_FUERA_DOMINIO)]}

    # Cita obligatoria de fuente cuando hubo RAG
    tool_results = state.get("tool_results") or {}
    docs_rag = tool_results.get("consulta_documentacion")
    if isinstance(docs_rag, list) and docs_rag:
        primer_doc = docs_rag[0]
        seccion = primer_doc.get("seccion") or ""
        documento = primer_doc.get("documento") or primer_doc.get("fuente") or ""
        cita_presente = (
            (seccion and seccion.lower() in texto.lower())
            or (documento and documento.lower() in texto.lower())
            or ("artículo" in texto.lower())
            or ("condiciones generales" in texto.lower())
            or ("preguntas frecuentes" in texto.lower())
        )
        if not cita_presente and (documento or seccion):
            texto = f"{texto.rstrip()}\n\nFuente: {documento} — {seccion}."
            modificado = True
            logger.info("Guardrail salida -> añadida cita de fuente faltante")

    # Verificar que no haya códigos P-xxxxx / S-xxxx inventados
    codigos_en_respuesta = set(re.findall(r"\b[PS]-\d{3,}(?:-\d+)?\b", texto.upper()))
    if codigos_en_respuesta:
        fuente_permitida = json.dumps(tool_results, ensure_ascii=False).upper()
        fuente_permitida += " " + json.dumps(state.get("claim_data") or {}, ensure_ascii=False).upper()
        for m in mensajes[:-1]:
            c = m.content if hasattr(m, "content") else (m.get("content", "") if isinstance(m, dict) else "")
            fuente_permitida += " " + str(c).upper()
        inventados = {c for c in codigos_en_respuesta if c not in fuente_permitida}
        if inventados:
            logger.warning("Guardrail salida -> detectados códigos no verificados: %s", inventados)
            for codigo in inventados:
                texto = re.sub(re.escape(codigo), "[referencia no verificada]", texto, flags=re.IGNORECASE)
            modificado = True

    if modificado:
        return {"messages": [AIMessage(id=ultimo.id, content=texto)]}
    return {}