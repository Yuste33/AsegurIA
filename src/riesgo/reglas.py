"""Motor determinista de evaluación de riesgo para Seguros Horizonte.

Las reglas de negocio y el umbral de sospecha residen únicamente en estas
constantes de código y nunca se delegan al criterio del LLM.
"""

from __future__ import annotations

import json
import pathlib
from datetime import date
from typing import Any

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
RUTA_DATOS = ROOT_DIR / "data" / "db" / "siniestros_riesgo.json"

UMBRAL = 50

REGLAS: dict[str, dict[str, Any]] = {
    "R1": {
        "nombre": "Frecuencia",
        "descripcion": "3 o más siniestros de la misma póliza en los 365 días anteriores",
        "puntos": 40,
        "ventana_dias": 365,
        "min_siniestros": 3,
    },
    "R2": {
        "nombre": "Importe alto",
        "descripcion": "Importe declarado superior a 3.000 €",
        "puntos": 30,
        "importe_limite": 3000.0,
    },
    "R3": {
        "nombre": "Repetición",
        "descripcion": "Otro siniestro del mismo tipo en los 180 días anteriores",
        "puntos": 20,
        "ventana_dias": 180,
    },
}


def _cargar_siniestros(ruta: pathlib.Path | None = None) -> list[dict[str, Any]]:
    """Carga el conjunto de siniestros de riesgo en modo solo lectura."""
    origen = ruta or RUTA_DATOS
    with origen.open("r", encoding="utf-8") as fichero:
        return json.load(fichero)


def _formatear_euros(importe: float) -> str:
    """Formatea un importe numérico al estilo español (ej. 4.500,00 €)."""
    return f"{importe:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".") + " €"


def _evaluar_en_registros(
    numero_siniestro: str,
    siniestros: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aplica las reglas deterministas de riesgo sobre una lista de siniestros."""
    codigo = (numero_siniestro or "").strip().upper()
    if not codigo:
        return {
            "encontrado": False,
            "error": "Debe indicarse un número de siniestro válido.",
        }

    siniestro = next(
        (s for s in siniestros if str(s.get("numero_siniestro", "")).strip().upper() == codigo),
        None,
    )
    if siniestro is None:
        return {
            "encontrado": False,
            "error": f"No existe ningún siniestro con el número {codigo}.",
        }

    poliza = siniestro["numero_poliza"]
    fecha_actual = date.fromisoformat(siniestro["fecha"])
    tipo_actual = siniestro["tipo"]
    importe_actual = float(siniestro["importe_estimado"])

    # Solo se comparan siniestros de la misma póliza con fecha estrictamente anterior
    previos_poliza = [
        h
        for h in siniestros
        if h["numero_poliza"] == poliza
        and str(h["numero_siniestro"]).strip().upper() != codigo
        and date.fromisoformat(h["fecha"]) < fecha_actual
    ]

    motivos: list[dict[str, Any]] = []
    puntuacion = 0

    # R1 — Frecuencia
    regla_r1 = REGLAS["R1"]
    previos_365 = [
        h
        for h in previos_poliza
        if 0 < (fecha_actual - date.fromisoformat(h["fecha"])).days <= regla_r1["ventana_dias"]
    ]
    if len(previos_365) >= regla_r1["min_siniestros"]:
        puntuacion += regla_r1["puntos"]
        motivos.append(
            {
                "codigo": "R1",
                "nombre": regla_r1["nombre"],
                "puntos": regla_r1["puntos"],
                "detalle": (
                    f"{len(previos_365)} siniestros previos de la póliza {poliza} "
                    f"en los {regla_r1['ventana_dias']} días anteriores"
                ),
            }
        )

    # R2 — Importe alto
    regla_r2 = REGLAS["R2"]
    if importe_actual > regla_r2["importe_limite"]:
        puntuacion += regla_r2["puntos"]
        motivos.append(
            {
                "codigo": "R2",
                "nombre": regla_r2["nombre"],
                "puntos": regla_r2["puntos"],
                "detalle": (
                    f"Importe declarado ({_formatear_euros(importe_actual)}) "
                    f"superior a {_formatear_euros(regla_r2['importe_limite'])}"
                ),
            }
        )

    # R3 — Repetición
    regla_r3 = REGLAS["R3"]
    previos_mismo_tipo_180 = [
        h
        for h in previos_poliza
        if h["tipo"] == tipo_actual
        and 0 < (fecha_actual - date.fromisoformat(h["fecha"])).days <= regla_r3["ventana_dias"]
    ]
    if previos_mismo_tipo_180:
        puntuacion += regla_r3["puntos"]
        motivos.append(
            {
                "codigo": "R3",
                "nombre": regla_r3["nombre"],
                "puntos": regla_r3["puntos"],
                "detalle": (
                    f"{len(previos_mismo_tipo_180)} siniestro(s) previo(s) del mismo tipo "
                    f"({tipo_actual}) en los {regla_r3['ventana_dias']} días anteriores"
                ),
            }
        )

    sospechoso = puntuacion >= UMBRAL
    return {
        "encontrado": True,
        "numero_siniestro": codigo,
        "numero_poliza": poliza,
        "sospechoso": sospechoso,
        "veredicto": "SÍ" if sospechoso else "NO",
        "puntuacion": puntuacion,
        "umbral": UMBRAL,
        "motivos": motivos,
    }


def evaluar_riesgo(numero_siniestro: str) -> dict[str, Any]:
    """Evalúa el riesgo de un siniestro usando reglas deterministas en código.

    Consulta el fichero de solo lectura ``data/db/siniestros_riesgo.json``,
    comprueba el siniestro y el histórico previo de su póliza, y calcula si es
    sospechoso de posible fraude junto con su puntuación y los motivos.

    Args:
        numero_siniestro: Identificador del siniestro a evaluar (por ejemplo,
            ``"S-9004"``).

    Returns:
        Diccionario con el resultado de la evaluación:
        - Si existe: ``encontrado=True``, ``numero_siniestro``, ``numero_poliza``,
          ``sospechoso`` (bool), ``veredicto`` (``"SÍ"`` o ``"NO"``),
          ``puntuacion`` (int), ``umbral`` (int) y ``motivos`` (lista de reglas
          cumplidas con código, nombre, puntos y detalle).
        - Si no existe o el identificador está vacío: ``encontrado=False`` y
          ``error`` descriptivo, sin ``sospechoso`` ni ``puntuacion``.
    """
    return _evaluar_en_registros(numero_siniestro, _cargar_siniestros())
