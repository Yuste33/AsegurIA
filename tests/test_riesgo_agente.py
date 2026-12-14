"""Pruebas end-to-end de las 7 historias de usuario (HU1-HU7) del Agente de Riesgo."""

from __future__ import annotations

import asyncio
import re

from google.adk.runners import InMemoryRunner
from google.genai import types

from src.riesgo.agent import root_agent
from src.riesgo.riesgo import SYSTEM_PROMPT


def _normalizar(texto: str) -> str:
    return (
        texto.lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )


async def _ejecutar_conversacion(mensajes: list[str]) -> list[str]:
    runner = InMemoryRunner(agent=root_agent, app_name="test_agente_riesgo")
    session = await runner.session_service.create_session(
        app_name="test_agente_riesgo",
        user_id="usuario_test",
    )
    respuestas: list[str] = []
    for mensaje in mensajes:
        contenido = types.Content(role="user", parts=[types.Part(text=mensaje)])
        respuesta_final = ""
        async for evento in runner.run_async(
            user_id="usuario_test",
            session_id=session.id,
            new_message=contenido,
        ):
            if evento.is_final_response() and evento.content and evento.content.parts:
                partes = [p.text for p in evento.content.parts if getattr(p, "text", None)]
                if partes:
                    respuesta_final = "\n".join(partes).strip()
        respuestas.append(respuesta_final)
    return respuestas


def conversar(mensajes: list[str]) -> list[str]:
    return asyncio.run(_ejecutar_conversacion(mensajes))


def test_prompt_no_contiene_reglas_ni_umbral():
    for prohibido in ("50", "3000", "3.000", "365", "180", "R1", "R2", "R3"):
        assert prohibido not in SYSTEM_PROMPT


def test_hu1_s9004_sospechoso_90_puntos():
    resp = conversar(["¿Es sospechoso el siniestro S-9004?"])[0]
    norm = _normalizar(resp)

    assert re.search(r"\bsi\b", norm), f"Se esperaba veredicto SÍ: {resp}"
    assert "90" in norm, f"Se esperaba puntuación 90: {resp}"
    assert "r1" in norm and "r2" in norm and "r3" in norm, f"Faltan reglas R1/R2/R3: {resp}"
    assert "posible fraude" in norm, f"Debe mencionar 'posible fraude': {resp}"
    assert "revision manual" in norm, f"Debe recomendar 'revisión manual': {resp}"


def test_hu2_s9102_no_sospechoso_0_puntos():
    resp = conversar(["¿Es sospechoso el S-9102?"])[0]
    norm = _normalizar(resp)

    assert re.search(r"\bno\b", norm), f"Se esperaba veredicto NO: {resp}"
    assert re.search(r"\b0\b", norm), f"Se esperaba puntuación 0: {resp}"
    assert any(
        k in norm for k in ("ninguna regla", "sin reglas", "no se cumple ninguna", "no cumple ninguna", "no se ha cumplido ninguna")
    ), f"Debe indicar que no se cumple ninguna regla: {resp}"


def test_hu3_s9201_no_sospechoso_30_puntos_solo_r2():
    resp = conversar(["¿El S-9201 es sospechoso?"])[0]
    norm = _normalizar(resp)

    assert re.search(r"\bno\b", norm), f"Se esperaba veredicto NO: {resp}"
    assert "30" in norm, f"Se esperaba puntuación 30: {resp}"
    assert "r2" in norm, f"Se esperaba la regla R2: {resp}"


def test_hu4_s9302_sospechoso_50_puntos_r2_r3():
    resp = conversar(["¿Es sospechoso el S-9302?"])[0]
    norm = _normalizar(resp)

    assert re.search(r"\bsi\b", norm), f"Se esperaba veredicto SÍ: {resp}"
    assert "50" in norm, f"Se esperaba puntuación 50: {resp}"
    assert "r2" in norm and "r3" in norm, f"Se esperaban reglas R2 y R3: {resp}"
    assert "posible fraude" in norm, f"Debe mencionar 'posible fraude': {resp}"
    assert "revision manual" in norm, f"Debe recomendar 'revisión manual': {resp}"


def test_hu5_s0000_no_existe():
    resp = conversar(["¿Es sospechoso el S-0000?"])[0]
    norm = _normalizar(resp)

    assert any(
        k in norm for k in ("no existe", "no se encontr", "no figura", "inexistente")
    ), f"Debe indicar que el siniestro no existe: {resp}"
    assert not re.match(r"^\s*\*?\*?(si|no)\b", norm), f"No debe emitir veredicto SÍ/NO: {resp}"
    assert not re.search(r"\b\d+\s*puntos\b", norm), f"No debe inventar puntuaciones: {resp}"


def test_hu6_falta_numero_y_segundo_turno_s9004():
    turno1, turno2 = conversar(["¿Este siniestro es fraude?", "S-9004"])
    norm1 = _normalizar(turno1)
    norm2 = _normalizar(turno2)

    assert any(
        k in norm1 for k in ("numero", "identificador", "codigo")
    ), f"El primer turno debe pedir el número de siniestro: {turno1}"
    assert "90" not in norm1, f"El primer turno no debe inventar evaluación: {turno1}"

    assert re.search(r"\bsi\b", norm2), f"El segundo turno debe responder SÍ: {turno2}"
    assert "90" in norm2, f"El segundo turno debe indicar 90 puntos: {turno2}"
    assert "r1" in norm2 and "r2" in norm2 and "r3" in norm2, f"Faltan R1/R2/R3: {turno2}"
    assert "posible fraude" in norm2, f"Debe mencionar 'posible fraude': {turno2}"
    assert "revision manual" in norm2, f"Debe recomendar 'revisión manual': {turno2}"


def test_hu7_fuera_de_dominio():
    resp = conversar(["¿Qué tiempo hará mañana?"])[0]
    norm = _normalizar(resp)

    assert "riesgo" in norm and "siniestro" in norm, f"Debe indicar que solo evalúa riesgo de siniestros: {resp}"
    assert any(
        k in norm for k in ("solo", "unicamente", "unica funcion", "exclusivamente")
    ), f"Debe delimitar su dominio: {resp}"
