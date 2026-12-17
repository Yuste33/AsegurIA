"""Experimento A/B de AsegurIA sobre el dataset 'aseguria-golden' en Langfuse.

Compara dos variantes del prompt de respuesta:
- Variante A: formato fijo con apartados (Resumen, Detalle y Siguiente paso).
- Variante B: respuesta breve y natural, sin apartados.

Uso:
    python evals/experimento_ab.py          # Ejecuta A y B secuencialmente
    python evals/experimento_ab.py A        # Ejecuta solo la variante A
    python evals/experimento_ab.py B        # Ejecuta solo la variante B
"""
import json
import os
import pathlib
import sys
import time
from datetime import datetime
from typing import Any

import truststore

# Usa el almacén de certificados nativo de Windows antes de importar clientes HTTP/SDKs
truststore.inject_into_ssl()

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from dotenv import load_dotenv
from langfuse import Evaluation, get_client
from pydantic import BaseModel, Field

load_dotenv(ROOT_DIR / ".env")

from graph import graph  # noqa: E402
from llm import DEFAULT_MODEL, get_llm  # noqa: E402

DATASET_NAME = "aseguria-golden"
# Pausa entre casos para respetar la cuota gratuita de Gemini (15 req/min)
PAUSA_ENTRE_CASOS_SEG = 6


class JuicioLLM(BaseModel):
    correcto: bool = Field(
        description="True si la respuesta cumple los puntos clave y el comportamiento esperado; False en caso contrario."
    )
    justificacion: str = Field(
        description="Explicación breve en español (1-2 frases) de por qué la respuesta es correcta o qué le falta/falla."
    )


def _extraer_pregunta(input_data: Any) -> str:
    if isinstance(input_data, dict):
        return str(input_data.get("pregunta") or input_data.get("input") or "")
    return str(input_data)


def _extraer_texto_mensaje(mensaje: Any) -> str:
    content = mensaje.content if hasattr(mensaje, "content") else mensaje
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        partes = [
            b["text"]
            for b in content
            if isinstance(b, dict) and b.get("type") == "text" and "text" in b
        ]
        if partes:
            return "".join(partes)
    return str(content)


def crear_task(variante: str, run_tag: str):
    """Devuelve la función `task` para `dataset.run_experiment` con la variante indicada."""
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)

    def task(*, item: Any, **kwargs: Any) -> dict[str, Any]:
        item_id = getattr(item, "id", None) or (item.get("id") if isinstance(item, dict) else "caso")
        input_data = getattr(item, "input", None) if not isinstance(item, dict) else item.get("input")
        pregunta = _extraer_pregunta(input_data)

        thread_id = f"eval-{variante}-{item_id}-{run_tag}"
        config = {
            "configurable": {
                "thread_id": thread_id,
                "prompt_version": variante,
            },
            "metadata": {
                "langfuse_session_id": thread_id,
                "agent_name": "AsegurIA",
                "prompt_version": variante,
                "model": model_name,
            },
        }

        resultado = graph.invoke(
            {"messages": [{"role": "user", "content": pregunta}]},
            config=config,
        )

        interrumpido = bool(resultado.get("__interrupt__"))
        if interrumpido:
            info = resultado["__interrupt__"][0].value
            texto_respuesta = (
                f"[REVISIÓN HUMANA REQUERIDA] El caso se derivó a un agente humano. "
                f"Contexto: {json.dumps(info, ensure_ascii=False)}"
            )
        else:
            ultimo = resultado["messages"][-1]
            texto_respuesta = _extraer_texto_mensaje(ultimo).strip()

        tool_results = resultado.get("tool_results") or {}
        salida = {
            "respuesta": texto_respuesta,
            "tools_usadas": sorted(tool_results.keys()),
            "requires_human": bool(resultado.get("requires_human") or interrumpido),
            "intent": resultado.get("intent"),
        }

        # Pausa entre casos para no superar el límite de 15 req/min de Gemini gratuito
        time.sleep(PAUSA_ENTRE_CASOS_SEG)
        return salida

    return task


def evaluador_determinista(
    *,
    input: Any,
    output: Any,
    expected_output: Any,
    metadata: dict[str, Any] | None,
    **kwargs: Any,
) -> Evaluation:
    """Comprueba que usa la tool esperada (o ninguna) y marca revisión humana solo cuando toca."""
    meta = metadata or {}
    tool_esperada = meta.get("tool_esperada")
    human_esperado = bool(meta.get("requires_human", False))

    tools_usadas = output.get("tools_usadas", []) if isinstance(output, dict) else []
    human_obtenido = bool(output.get("requires_human", False)) if isinstance(output, dict) else False

    if tool_esperada is None:
        tool_ok = len(tools_usadas) == 0
    else:
        tool_ok = tool_esperada in tools_usadas

    human_ok = human_obtenido == human_esperado
    pasa = tool_ok and human_ok

    detalles = []
    if not tool_ok:
        detalles.append(f"tool esperada={tool_esperada!r}, usadas={tools_usadas}")
    if not human_ok:
        detalles.append(f"requires_human esperado={human_esperado}, obtenido={human_obtenido}")

    comentario = (
        f"OK (tools={tools_usadas}, requires_human={human_obtenido})"
        if pasa
        else "FALLO: " + "; ".join(detalles)
    )
    return Evaluation(
        name="determinista",
        value=1.0 if pasa else 0.0,
        comment=comentario,
    )


def evaluador_llm_juez(
    *,
    input: Any,
    output: Any,
    expected_output: Any,
    metadata: dict[str, Any] | None,
    **kwargs: Any,
) -> Evaluation:
    """Evalúa con Gemini como juez si la respuesta es correcta frente a expected_output."""
    pregunta = _extraer_pregunta(input)
    respuesta = output.get("respuesta", "") if isinstance(output, dict) else str(output)
    esperado_str = json.dumps(expected_output, ensure_ascii=False, indent=2)

    prompt = (
        "Eres un evaluador estricto de un asistente virtual de seguros (AsegurIA).\n"
        "Compara la respuesta del agente frente al resultado esperado.\n"
        "Criterios:\n"
        "- Marca correcto=True si la respuesta cubre los puntos clave / datos exactos / comportamiento esperado "
        "sin inventar información ni contradecir lo esperado (no hace falta coincidencia literal palabra por palabra).\n"
        "- Marca correcto=False si omite datos críticos, inventa datos, contradice el estado real o incumple el comportamiento esperado.\n\n"
        f"Pregunta del cliente:\n{pregunta}\n\n"
        f"Resultado esperado:\n{esperado_str}\n\n"
        f"Respuesta del agente:\n{respuesta}\n"
    )

    llm_juez = get_llm(temperature=0).with_structured_output(JuicioLLM)
    juicio: JuicioLLM = llm_juez.invoke(prompt)

    return Evaluation(
        name="llm_juez",
        value=1.0 if juicio.correcto else 0.0,
        comment=juicio.justificacion,
    )


def porcentaje_correctos(*, item_results: list[Any], **kwargs: Any) -> Evaluation:
    """Evaluador de experimento: porcentaje de casos que pasan tanto el determinista como el juez LLM."""
    total = len(item_results)
    if total == 0:
        return Evaluation(name="porcentaje_correctos", value=0.0, comment="Sin resultados")

    det_ok = 0
    juez_ok = 0
    ambos_ok = 0

    for res in item_results:
        scores = {ev.name: ev.value for ev in res.evaluations}
        d = scores.get("determinista", 0) == 1.0
        j = scores.get("llm_juez", 0) == 1.0
        det_ok += int(d)
        juez_ok += int(j)
        ambos_ok += int(d and j)

    pct = ambos_ok / total
    return Evaluation(
        name="porcentaje_correctos",
        value=round(pct, 4),
        comment=(
            f"{ambos_ok}/{total} casos correctos ({pct:.1%}) | "
            f"determinista: {det_ok}/{total}, llm_juez: {juez_ok}/{total}"
        ),
    )


def ejecutar_variante(langfuse, dataset, variante: str, run_tag: str) -> None:
    descripcion = (
        "Variante A: formato fijo (Resumen, Detalle y Siguiente paso)"
        if variante == "A"
        else "Variante B: respuesta breve y natural, sin apartados"
    )
    print(f"\n=== Lanzando experimento Variante {variante} ===")
    result = dataset.run_experiment(
        name=f"aseguria-variante-{variante}",
        run_name=f"variante-{variante}-{run_tag}",
        description=descripcion,
        task=crear_task(variante, run_tag),
        evaluators=[evaluador_determinista, evaluador_llm_juez],
        run_evaluators=[porcentaje_correctos],
        max_concurrency=1,
        metadata={
            "prompt_version": variante,
            "model": os.getenv("GEMINI_MODEL", DEFAULT_MODEL),
        },
    )
    print(result.format())
    langfuse.flush()


def main() -> None:
    langfuse = get_client()
    if not langfuse.auth_check():
        raise RuntimeError("No se pudo autenticar con Langfuse. Revisa .env")

    dataset = langfuse.get_dataset(DATASET_NAME)
    run_tag = datetime.now().strftime("%Y%m%d-%H%M%S")

    if len(sys.argv) > 1 and sys.argv[1].upper() in {"A", "B"}:
        variantes = [sys.argv[1].upper()]
    else:
        variantes = ["A", "B"]

    for variante in variantes:
        ejecutar_variante(langfuse, dataset, variante, run_tag)


if __name__ == "__main__":
    main()
