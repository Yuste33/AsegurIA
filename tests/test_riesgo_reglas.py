"""Pruebas unitarias del motor determinista de evaluación de riesgo."""

from src.riesgo.reglas import REGLAS, UMBRAL, _evaluar_en_registros, evaluar_riesgo


def test_constantes_y_docstring():
    assert UMBRAL == 50
    assert REGLAS["R1"]["puntos"] == 40
    assert REGLAS["R2"]["puntos"] == 30
    assert REGLAS["R3"]["puntos"] == 20
    assert evaluar_riesgo.__doc__ and len(evaluar_riesgo.__doc__.strip()) > 20


def test_hu1_s9004_todas_las_reglas():
    res = evaluar_riesgo("S-9004")
    assert res["encontrado"] is True
    assert res["sospechoso"] is True
    assert res["veredicto"] == "SÍ"
    assert res["puntuacion"] == 90
    codigos = [m["codigo"] for m in res["motivos"]]
    assert codigos == ["R1", "R2", "R3"]


def test_hu2_s9102_sin_reglas():
    res = evaluar_riesgo("S-9102")
    assert res["encontrado"] is True
    assert res["sospechoso"] is False
    assert res["veredicto"] == "NO"
    assert res["puntuacion"] == 0
    assert res["motivos"] == []


def test_hu3_s9201_solo_r2():
    res = evaluar_riesgo("S-9201")
    assert res["encontrado"] is True
    assert res["sospechoso"] is False
    assert res["veredicto"] == "NO"
    assert res["puntuacion"] == 30
    codigos = [m["codigo"] for m in res["motivos"]]
    assert codigos == ["R2"]


def test_hu4_s9302_umbral_exacto_50():
    res = evaluar_riesgo("S-9302")
    assert res["encontrado"] is True
    assert res["sospechoso"] is True
    assert res["veredicto"] == "SÍ"
    assert res["puntuacion"] == 50
    codigos = [m["codigo"] for m in res["motivos"]]
    assert codigos == ["R2", "R3"]


def test_hu5_s0000_inexistente():
    res = evaluar_riesgo("S-0000")
    assert res["encontrado"] is False
    assert "error" in res
    assert "S-0000" in res["error"]
    assert "sospechoso" not in res
    assert "puntuacion" not in res


def test_entrada_vacia_y_normalizacion():
    vacio = evaluar_riesgo("   ")
    assert vacio["encontrado"] is False
    assert "error" in vacio

    normalizado = evaluar_riesgo("  s-9004 ")
    assert normalizado["encontrado"] is True
    assert normalizado["puntuacion"] == 90


def test_excluye_posteriores_misma_fecha_y_otra_poliza():
    registros = [
        # Siniestro evaluado
        {
            "numero_siniestro": "S-TEST-1",
            "numero_poliza": "P-A",
            "fecha": "2025-03-01",
            "tipo": "robo",
            "descripcion": "Evaluado",
            "importe_estimado": 1000.0,
            "estado": "abierto",
        },
        # Misma fecha (NO debe contar)
        {
            "numero_siniestro": "S-TEST-2",
            "numero_poliza": "P-A",
            "fecha": "2025-03-01",
            "tipo": "robo",
            "descripcion": "Misma fecha",
            "importe_estimado": 500.0,
            "estado": "cerrado",
        },
        # Fecha posterior (NO debe contar)
        {
            "numero_siniestro": "S-TEST-3",
            "numero_poliza": "P-A",
            "fecha": "2025-04-01",
            "tipo": "robo",
            "descripcion": "Posterior",
            "importe_estimado": 500.0,
            "estado": "cerrado",
        },
        # Otra póliza en fecha anterior (NO debe contar)
        {
            "numero_siniestro": "S-TEST-4",
            "numero_poliza": "P-B",
            "fecha": "2025-02-01",
            "tipo": "robo",
            "descripcion": "Otra poliza",
            "importe_estimado": 500.0,
            "estado": "cerrado",
        },
        {
            "numero_siniestro": "S-TEST-5",
            "numero_poliza": "P-B",
            "fecha": "2025-01-15",
            "tipo": "robo",
            "descripcion": "Otra poliza 2",
            "importe_estimado": 500.0,
            "estado": "cerrado",
        },
        {
            "numero_siniestro": "S-TEST-6",
            "numero_poliza": "P-B",
            "fecha": "2025-01-01",
            "tipo": "robo",
            "descripcion": "Otra poliza 3",
            "importe_estimado": 500.0,
            "estado": "cerrado",
        },
    ]
    res = _evaluar_en_registros("S-TEST-1", registros)
    assert res["encontrado"] is True
    assert res["sospechoso"] is False
    assert res["puntuacion"] == 0
    assert res["motivos"] == []


def test_evalua_siniestro_historico():
    res_5003 = evaluar_riesgo("S-5003")
    assert res_5003["encontrado"] is True
    assert res_5003["origen"] == "siniestros_historico.json"
    assert res_5003["sospechoso"] is False
    assert res_5003["veredicto"] == "NO"
    assert res_5003["puntuacion"] == 30
    assert [m["codigo"] for m in res_5003["motivos"]] == ["R2"]

    res_5001 = evaluar_riesgo("S-5001")
    assert res_5001["encontrado"] is True
    assert res_5001["origen"] == "siniestros_historico.json"
    assert res_5001["puntuacion"] == 0


def test_evalua_siniestro_nuevo_sin_campo_tipo():
    res_nuevo = evaluar_riesgo("S-2026-0001")
    assert res_nuevo["encontrado"] is True
    assert res_nuevo["origen"] == "siniestros_nuevos.json"
    assert res_nuevo["numero_poliza"] == "P-10023"
    assert res_nuevo["sospechoso"] is False
    assert res_nuevo["puntuacion"] == 0


def test_cruce_historico_y_nuevo_infiriendo_tipo():
    registros = [
        # Registro con formato de siniestros_historico.json
        {
            "numero_siniestro": "S-5001",
            "numero_poliza": "P-10023",
            "fecha": "2024-06-12",
            "tipo": "danos_propios",
            "descripcion": "Colisión con otro vehículo en rotonda",
            "importe_estimado": 1200.0,
            "estado": "cerrado_pagado",
        },
        # Registro con formato de siniestros_nuevos.json (sin campo 'tipo')
        {
            "numero_siniestro": "S-2026-0099",
            "numero_poliza": "P-10023",
            "producto": "auto",
            "fecha": "2024-10-01",
            "descripcion": "Choque frontal en autopista",
            "importe_estimado": 3500.0,
            "estado": "abierto",
        },
    ]
    res = _evaluar_en_registros("S-2026-0099", registros)
    assert res["encontrado"] is True
    assert res["sospechoso"] is True
    assert res["veredicto"] == "SÍ"
    assert res["puntuacion"] == 50
    assert [m["codigo"] for m in res["motivos"]] == ["R2", "R3"]


def test_orquestador_registra_subagente_riesgo():
    from src.orquestador.orquestador import orquestador_agent

    nombres = [sub.name for sub in orquestador_agent.sub_agents]
    assert nombres == ["AsegurIAAgent", "PeritoAgent", "RiesgoAgent"]


