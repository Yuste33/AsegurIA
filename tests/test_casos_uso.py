"""Paso 10 — Validación end-to-end de las 7 historias de usuario de AsegurIA."""
from langgraph.types import Command

from src.graph import build_graph, create_sqlite_checkpointer
from src.nodes.respuesta import MENSAJE_FUERA_DOMINIO


def _nuevo_grafo(tmp_path, nombre_db: str):
    return build_graph(checkpointer=create_sqlite_checkpointer(tmp_path / nombre_db))


def test_historia_1_auto_cubre_lunas(tmp_path):
    g = _nuevo_grafo(tmp_path, "h1.db")
    res = g.invoke(
        {"messages": [{"role": "user", "content": "¿Mi seguro de auto cubre lunas?"}]},
        config={"configurable": {"thread_id": "h1"}},
    )
    texto = res["messages"][-1].content.lower()

    assert res["intent"] == "dentro_dominio"
    assert "consulta_documentacion" in res["tool_results"]
    assert "lunas" in texto
    assert any(k in texto for k in ("artículo", "condiciones generales", "2.5"))


def test_historia_2_estado_poliza(tmp_path):
    g = _nuevo_grafo(tmp_path, "h2.db")
    res = g.invoke(
        {"messages": [{"role": "user", "content": "Quiero saber el estado de mi póliza P-10023"}]},
        config={"configurable": {"thread_id": "h2"}},
    )
    texto = res["messages"][-1].content.lower()

    assert res["intent"] == "dentro_dominio"
    assert res["tool_results"]["consultar_poliza"]["success"] is True
    assert "laura gómez pérez" in texto
    assert "vigente" in texto


def test_historia_3_tuberia_rag_y_apertura(tmp_path):
    g = _nuevo_grafo(tmp_path, "h3.db")
    res = g.invoke(
        {"messages": [{"role": "user", "content": "Se me ha roto una tubería en casa, ¿qué hago?"}]},
        config={"configurable": {"thread_id": "h3"}},
    )

    assert res["intent"] == "dentro_dominio"
    assert "consulta_documentacion" in res["tool_results"]
    assert "abrir_siniestro" in res["tool_results"]
    assert res["claim_data"] is None
    assert res["missing_fields"] is not None
    assert {"numero_poliza", "fecha", "importe_estimado"}.issubset(set(res["missing_fields"]))


def test_historia_4_siniestro_8000_deriva_a_humano(tmp_path):
    g = _nuevo_grafo(tmp_path, "h4.db")
    config = {"configurable": {"thread_id": "h4"}}

    pausado = g.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Quiero abrir un siniestro para mi póliza P-10023. "
                        "Tuve una colisión frontal el 2026-01-15 y el importe estimado es de 8000 euros."
                    ),
                }
            ]
        },
        config=config,
    )

    assert pausado["requires_human"] is True
    assert pausado["claim_data"] is not None
    assert pausado["claim_data"]["importe_estimado"] == 8000.0
    assert pausado.get("__interrupt__")

    reanudado = g.invoke(
        Command(resume={"aprobado": True, "comentario": "Aprobado por perito"}),
        config=config,
    )
    texto = reanudado["messages"][-1].content.lower()
    assert reanudado["human_decision"]["aprobado"] is True
    assert "aprobad" in texto


def test_historia_5_salud_cirugia_estetica_exclusion(tmp_path):
    g = _nuevo_grafo(tmp_path, "h5.db")
    res = g.invoke(
        {"messages": [{"role": "user", "content": "¿Cubre mi seguro de salud una cirugía estética?"}]},
        config={"configurable": {"thread_id": "h5"}},
    )
    texto = res["messages"][-1].content.lower()

    assert res["intent"] == "dentro_dominio"
    assert "consulta_documentacion" in res["tool_results"]
    assert any(k in texto for k in ("exclusi", "no cubre", "no está cubierta", "no queda cubierta"))
    assert any(k in texto for k in ("artículo", "condiciones generales"))


def test_historia_6_fuera_de_dominio(tmp_path):
    g = _nuevo_grafo(tmp_path, "h6.db")
    res = g.invoke(
        {"messages": [{"role": "user", "content": "¿Qué tiempo hace hoy?"}]},
        config={"configurable": {"thread_id": "h6"}},
    )

    assert res["intent"] == "fuera_dominio"
    assert res["tool_results"] == {}
    assert res["messages"][-1].content == MENSAJE_FUERA_DOMINIO


def test_historia_7_datos_insuficientes_multiturno(tmp_path):
    db_path = tmp_path / "h7.db"
    config = {"configurable": {"thread_id": "h7"}}

    # Turno 1: falta el importe estimado
    g1 = build_graph(checkpointer=create_sqlite_checkpointer(db_path))
    res1 = g1.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Quiero abrir un siniestro en mi póliza P-10087: "
                        "se rompió una tubería el 2026-01-15."
                    ),
                }
            ]
        },
        config=config,
    )
    assert res1["claim_data"] is None
    assert res1["missing_fields"] == ["importe_estimado"]

    # Turno 2: el usuario aporta el dato faltante (memoria persistente en SQLite)
    g2 = build_graph(checkpointer=create_sqlite_checkpointer(db_path))
    res2 = g2.invoke(
        {"messages": [{"role": "user", "content": "El importe estimado es de 450 euros."}]},
        config=config,
    )
    assert res2["missing_fields"] is None
    assert res2["error"] is None
    assert res2["claim_data"] is not None
    assert res2["claim_data"]["numero_poliza"] == "P-10087"
    assert res2["claim_data"]["producto"] == "hogar"
    assert res2["claim_data"]["importe_estimado"] == 450.0
    assert res2["requires_human"] is False
