from src.tools.tools import consultar_poliza, consultar_siniestro


# ---------- Casos existentes ----------

def test_poliza_existente():
    resultado = consultar_poliza.invoke({"numero_poliza": "P-10023"})
    assert resultado["success"] is True
    assert resultado["data"]["titular"] == "Laura Gómez Pérez"
    assert resultado["data"]["producto"] == "auto"


def test_siniestro_existente():
    resultado = consultar_siniestro.invoke({"numero_siniestro": "S-5001"})
    assert resultado["success"] is True
    assert resultado["data"]["numero_poliza"] == "P-10023"
    assert resultado["data"]["estado"] == "cerrado_pagado"


def test_poliza_normalizada():
    resultado = consultar_poliza.invoke({"numero_poliza": " p-10023 "})
    assert resultado["success"] is True
    assert resultado["data"]["numero_poliza"] == "P-10023"


# ---------- Casos inexistentes: respuesta controlada, sin datos inventados ----------

def test_poliza_no_existente():
    resultado = consultar_poliza.invoke({"numero_poliza": "P-99999"})
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado


def test_siniestro_no_existente():
    resultado = consultar_siniestro.invoke({"numero_siniestro": "S-0000"})
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado


# ---------- Entrada vacía ----------

def test_poliza_vacia():
    resultado = consultar_poliza.invoke({"numero_poliza": ""})
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado


def test_siniestro_vacio():
    resultado = consultar_siniestro.invoke({"numero_siniestro": ""})
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado

    assert "data" not in resultado
    assert "message" in resultado