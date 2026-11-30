from tools.tools import (
    abrir_siniestro,
    consulta_documentacion,
    consultar_poliza,
    consultar_siniestro,
)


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


# ---------- Paso 4: consulta_documentacion (RAG) ----------

def test_consulta_documentacion_auto_lunas():
    resultados = consulta_documentacion.invoke({"query": "rotura de lunas", "producto": "auto"})
    assert len(resultados) > 0
    assert all(r["producto"] == "auto" for r in resultados)
    assert any("lunas" in r["seccion"].lower() for r in resultados)
    assert resultados[0]["documento"]
    assert resultados[0]["contenido"]


def test_consulta_documentacion_salud_cirugia_estetica():
    resultados = consulta_documentacion.invoke({"query": "cirugía estética", "producto": "salud"})
    assert len(resultados) > 0
    assert all(r["producto"] == "salud" for r in resultados)
    assert any("exclusiones" in r["seccion"].lower() for r in resultados)


def test_consulta_documentacion_sin_producto():
    resultados = consulta_documentacion.invoke({"query": "cancelar póliza"})
    assert len(resultados) > 0
    assert resultados[0]["documento"]
    assert resultados[0]["seccion"]


# ----------- abrir_siniestro ----------

def test_abrir_siniestro_faltan_datos():
    resultado = abrir_siniestro.invoke({"descripcion": "Rotura de tubería"})
    assert resultado["success"] is False
    assert set(resultado["missing_fields"]) == {
        "numero_poliza",
        "fecha",
        "importe_estimado",
    }


def test_abrir_siniestro_valido():
    resultado = abrir_siniestro.invoke({
        "numero_poliza": "p-10087",
        "descripcion": "Rotura de tubería en la cocina",
        "fecha": "2026-01-15",
        "importe_estimado": 450.0,
    })
    assert resultado["success"] is True
    assert resultado["status"] == "pendiente_revision"
    assert resultado["data"]["numero_poliza"] == "P-10087"
    assert resultado["data"]["producto"] == "hogar"
    assert resultado["data"]["importe_estimado"] == 450.0


def test_abrir_siniestro_poliza_vencida():
    resultado = abrir_siniestro.invoke({
        "numero_poliza": "P-10201",
        "descripcion": "Golpe aparcando",
        "fecha": "2026-01-10",
        "importe_estimado": 300.0,
    })
    assert resultado["success"] is False
    assert any("vigente" in e.lower() for e in resultado["errors"])


def test_abrir_siniestro_acumula_errores():
    resultado = abrir_siniestro.invoke({
        "numero_poliza": "P-99999",
        "descripcion": "Daños varios",
        "fecha": "2099-01-01",
        "importe_estimado": -50.0,
    })
    assert resultado["success"] is False
    assert len(resultado["errors"]) == 3
