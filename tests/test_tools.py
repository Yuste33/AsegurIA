import shutil

import pytest

import tools.tools as tools_mod
from tools.tools import (
    abrir_siniestro,
    asignar_perito,
    consulta_documentacion,
    consultar_peritacion,
    consultar_poliza,
    consultar_siniestro,
    registrar_siniestro,
)


@pytest.fixture
def db_temporal(tmp_path, monkeypatch):
    """Copia data/db a un directorio temporal para no modificar los JSON reales."""
    destino = tmp_path / "db"
    shutil.copytree(tools_mod.DB_DIR, destino)
    monkeypatch.setattr(tools_mod, "DB_DIR", destino)
    return destino


BORRADOR_HOGAR = {
    "numero_poliza": "P-10087",
    "producto": "hogar",
    "descripcion": "Rotura de tubería en la cocina",
    "fecha": "2026-01-15",
    "importe_estimado": 450.0,
}


# ---------- Casos existentes ----------

def test_poliza_existente():
    resultado = consultar_poliza(numero_poliza="P-10023")
    assert resultado["success"] is True
    assert resultado["data"]["titular"] == "Laura Gómez Pérez"
    assert resultado["data"]["producto"] == "auto"


def test_siniestro_existente():
    resultado = consultar_siniestro(numero_siniestro="S-5001")
    assert resultado["success"] is True
    assert resultado["data"]["numero_poliza"] == "P-10023"
    assert resultado["data"]["estado"] == "cerrado_pagado"


def test_poliza_normalizada():
    resultado = consultar_poliza(numero_poliza=" p-10023 ")
    assert resultado["success"] is True
    assert resultado["data"]["numero_poliza"] == "P-10023"


# ---------- Casos inexistentes: respuesta controlada, sin datos inventados ----------

def test_poliza_no_existente():
    resultado = consultar_poliza(numero_poliza="P-99999")
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado


def test_siniestro_no_existente():
    resultado = consultar_siniestro(numero_siniestro="S-0000")
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado


# ---------- Entrada vacía ----------

def test_poliza_vacia():
    resultado = consultar_poliza(numero_poliza="")
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado


def test_siniestro_vacio():
    resultado = consultar_siniestro(numero_siniestro="")
    assert resultado["success"] is False
    assert "data" not in resultado
    assert "message" in resultado


# ---------- Paso 4: consulta_documentacion (RAG) ----------

def test_consulta_documentacion_auto_lunas():
    resultados = consulta_documentacion(query="rotura de lunas", producto="auto")
    assert len(resultados) > 0
    assert all(r["producto"] == "auto" for r in resultados)
    assert any("lunas" in r["seccion"].lower() for r in resultados)
    assert resultados[0]["documento"]
    assert resultados[0]["contenido"]


def test_consulta_documentacion_salud_cirugia_estetica():
    resultados = consulta_documentacion(query="cirugía estética", producto="salud")
    assert len(resultados) > 0
    assert all(r["producto"] == "salud" for r in resultados)
    assert any("exclusiones" in r["seccion"].lower() for r in resultados)


def test_consulta_documentacion_sin_producto():
    resultados = consulta_documentacion(query="cancelar póliza")
    assert len(resultados) > 0
    assert resultados[0]["documento"]
    assert resultados[0]["seccion"]


# ----------- abrir_siniestro ----------

def test_abrir_siniestro_faltan_datos():
    resultado = abrir_siniestro(descripcion="Rotura de tubería")
    assert resultado["success"] is False
    assert set(resultado["missing_fields"]) == {
        "numero_poliza",
        "fecha",
        "importe_estimado",
    }


def test_abrir_siniestro_valido():
    resultado = abrir_siniestro(
        numero_poliza="p-10087",
        descripcion="Rotura de tubería en la cocina",
        fecha="2026-01-15",
        importe_estimado=450.0,
    )
    assert resultado["success"] is True
    assert resultado["status"] == "pendiente_revision"
    assert resultado["data"]["numero_poliza"] == "P-10087"
    assert resultado["data"]["producto"] == "hogar"
    assert resultado["data"]["importe_estimado"] == 450.0


def test_abrir_siniestro_poliza_vencida():
    resultado = abrir_siniestro(
        numero_poliza="P-10201",
        descripcion="Golpe aparcando",
        fecha="2026-01-10",
        importe_estimado=300.0,
    )
    assert resultado["success"] is False
    assert any("vigente" in e.lower() for e in resultado["errors"])


def test_abrir_siniestro_acumula_errores():
    resultado = abrir_siniestro(
        numero_poliza="P-99999",
        descripcion="Daños varios",
        fecha="2099-01-01",
        importe_estimado=-50.0,
    )
    assert resultado["success"] is False
    assert len(resultado["errors"]) == 3


# ----------- registrar_siniestro (persistencia en siniestros_nuevos.json) ----------

def test_registrar_siniestro_guarda_y_se_puede_consultar(db_temporal):
    siniestro = registrar_siniestro(BORRADOR_HOGAR)
    assert siniestro["numero_siniestro"].startswith("S-")
    assert siniestro["estado"] == "abierto"

    consulta = consultar_siniestro(siniestro["numero_siniestro"])
    assert consulta["success"] is True
    assert consulta["data"]["numero_poliza"] == "P-10087"


def test_registrar_siniestro_numeracion_correlativa_y_sin_duplicados(db_temporal):
    primero = registrar_siniestro(BORRADOR_HOGAR)
    repetido = registrar_siniestro(dict(BORRADOR_HOGAR))
    segundo = registrar_siniestro({**BORRADOR_HOGAR, "importe_estimado": 800.0})

    assert repetido["numero_siniestro"] == primero["numero_siniestro"]
    n1 = int(primero["numero_siniestro"].rsplit("-", 1)[1])
    n2 = int(segundo["numero_siniestro"].rsplit("-", 1)[1])
    assert n2 == n1 + 1


# ----------- asignar_perito ----------

def test_asignar_perito_a_siniestro_nuevo(db_temporal):
    siniestro = registrar_siniestro(BORRADOR_HOGAR)
    resultado = asignar_perito(numero_siniestro=siniestro["numero_siniestro"])

    assert resultado["success"] is True
    assert resultado["perito"]["especialidad"] == "hogar"

    peritacion = consultar_peritacion(numero_siniestro=siniestro["numero_siniestro"])
    assert peritacion["success"] is True
    assert peritacion["peritacion"]["estado"] == "pendiente_visita"
    assert peritacion["peritacion"]["id_peritacion"] == resultado["id_peritacion"]


def test_asignar_perito_no_duplica_peritacion_en_curso(db_temporal):
    siniestro = registrar_siniestro(BORRADOR_HOGAR)
    asignar_perito(numero_siniestro=siniestro["numero_siniestro"])
    segundo = asignar_perito(numero_siniestro=siniestro["numero_siniestro"])
    assert segundo["success"] is False
    assert "en curso" in segundo["message"]


def test_asignar_perito_siniestro_historico_por_dia(db_temporal):
    # S-5005 (salud) no tiene peritación; el producto se obtiene de la póliza
    resultado = asignar_perito(numero_siniestro="S-5005", dia="viernes")
    assert resultado["success"] is True
    assert resultado["perito"]["especialidad"] == "salud"
    assert "viernes" in resultado["perito"]["horario"]


def test_asignar_perito_siniestro_inexistente(db_temporal):
    resultado = asignar_perito(numero_siniestro="S-0000")
    assert resultado["success"] is False


def test_peritaciones_apuntan_a_siniestros_existentes():
    numeros = {s["numero_siniestro"] for s in tools_mod._todos_los_siniestros()}
    for p in tools_mod._cargar_json(tools_mod.PERITACIONES):
        assert p["numero_siniestro"] in numeros, p["id_peritacion"]
