from src.graph import build_graph, create_sqlite_checkpointer


def test_memoria_multiturno_persistente_sqlite(tmp_path):
    db_path = tmp_path / "memoria_test.db"
    config = {"configurable": {"thread_id": "cliente-p10087"}}

    # Turno 1: solo número de póliza y descripción (faltan fecha e importe)
    g1 = build_graph(checkpointer=create_sqlite_checkpointer(db_path))
    res1 = g1.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Hola, quiero abrir un siniestro en mi póliza P-10087 porque se ha roto una tubería en la cocina.",
                }
            ]
        },
        config=config,
    )
    assert res1["claim_data"] is None
    assert res1["missing_fields"] is not None
    assert "numero_poliza" not in res1["missing_fields"]
    assert {"fecha", "importe_estimado"}.issubset(set(res1["missing_fields"]))

    # Turno 2: recreamos el grafo desde cero apuntando al mismo SQLite -> debe recordar póliza y descripción
    g2 = build_graph(checkpointer=create_sqlite_checkpointer(db_path))
    res2 = g2.invoke(
        {"messages": [{"role": "user", "content": "Ocurrió el 2026-01-15."}]},
        config=config,
    )
    assert res2["claim_data"] is None
    assert res2["missing_fields"] == ["importe_estimado"]

    # Turno 3: aportamos solo el importe -> debe completar el siniestro recordando los 3 datos anteriores
    g3 = build_graph(checkpointer=create_sqlite_checkpointer(db_path))
    res3 = g3.invoke(
        {"messages": [{"role": "user", "content": "El presupuesto estimado es de 450 euros."}]},
        config=config,
    )
    assert res3["missing_fields"] is None
    assert res3["error"] is None
    assert res3["claim_data"] is not None
    assert res3["claim_data"]["numero_poliza"] == "P-10087"
    assert res3["claim_data"]["producto"] == "hogar"
    assert res3["claim_data"]["fecha"] == "2026-01-15"
    assert res3["claim_data"]["importe_estimado"] == 450.0
    assert res3["requires_human"] is False
    # Comprobamos también que la respuesta final del asistente se generó en el historial
    assert len(res3["messages"]) >= 6
