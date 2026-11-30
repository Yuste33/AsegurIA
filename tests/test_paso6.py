"""Tests del Paso 6 — Criterio de aceptación de apertura de siniestro (Historias 3 y 7).

Comprueba a través del grafo que:
- Historia 3: ante "Se me ha roto una tubería en casa, ¿qué hago?", el agente
  consulta la documentación sobre daños por agua y llama a abrir_siniestro
  pidiendo los datos que faltan sin inventarlos.
- Historia 7: si falta un dato al abrir un siniestro, el estado devuelve
  missing_fields con el dato faltante; al aportarlo en el siguiente turno
  (con historial), se genera el borrador en claim_data con el producto de la póliza.
"""
from src.graph import graph


def test_historia_3_tuberia_rag_y_apertura():
    res = graph.invoke(
        {"messages": [{"role": "user", "content": "Se me ha roto una tubería en casa, ¿qué hago?"}]},
        config={"configurable": {"thread_id": "test-h3"}},
    )

    assert res["intent"] == "dentro_dominio"
    assert "consulta_documentacion" in res["tool_results"]
    assert "abrir_siniestro" in res["tool_results"]
    assert res["claim_data"] is None
    assert res["missing_fields"] is not None
    assert {"numero_poliza", "fecha", "importe_estimado"}.issubset(set(res["missing_fields"]))


def test_historia_7_datos_insuficientes_y_completado_en_siguiente_turno():
    # Turno 1: falta el importe estimado
    mensajes_t1 = [
        {
            "role": "user",
            "content": (
                "Quiero abrir un siniestro para la póliza P-10087: "
                "se me ha roto una tubería en la cocina el 2026-01-15."
            ),
        }
    ]
    res_t1 = graph.invoke(
        {"messages": mensajes_t1},
        config={"configurable": {"thread_id": "test-h7-t1"}},
    )

    assert res_t1["intent"] == "dentro_dominio"
    assert res_t1["claim_data"] is None
    assert res_t1["missing_fields"] == ["importe_estimado"]

    # Turno 2: el cliente aporta el dato que faltaba (con historial completo)
    mensajes_t2 = mensajes_t1 + [
        {
            "role": "assistant",
            "content": "Para continuar con la apertura del siniestro necesito el importe estimado en euros.",
        },
        {
            "role": "user",
            "content": "El importe estimado es de 450 euros.",
        },
    ]
    res_t2 = graph.invoke(
        {"messages": mensajes_t2},
        config={"configurable": {"thread_id": "test-h7-t2"}},
    )

    assert res_t2["intent"] == "dentro_dominio"
    assert res_t2["missing_fields"] is None
    assert res_t2["error"] is None
    assert res_t2["claim_data"] is not None
    assert res_t2["claim_data"]["numero_poliza"] == "P-10087"
    assert res_t2["claim_data"]["producto"] == "hogar"
    assert res_t2["claim_data"]["importe_estimado"] == 450.0
