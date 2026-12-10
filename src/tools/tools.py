from typing import Annotated, Literal #import para que la llm pueda inferir el tipo de dato de la variable producto en la función consulta_documentacion
import json
import pathlib
import sys

SRC_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ingest import get_vectorstore
from datetime import date, datetime
from pydantic import Field


DB_DIR = pathlib.Path(__file__).resolve().parents[2] / "data" / "db"

# Helper para no repetir código: abre un JSON y devuelve la lista
def _cargar_json(nombre_fichero: str) -> list[dict]:
    """Abre un JSON y devuelve la lista de registros"""

    with open(DB_DIR / nombre_fichero, "r", encoding="utf-8") as f:
        return json.load(f)

# Helper genérico de búsqueda
def _buscar(registros: list[dict], campo: str, valor: str) -> dict | None:
    for registro in registros:
        if registro.get(campo) == valor:
            return registro
    return None

def _buscar_poliza(numero_poliza: str) -> dict | None:
    polizas = _cargar_json("polizas_clientes.json")
    return _buscar(polizas, "numero_poliza", numero_poliza.strip().upper())


def consultar_poliza(numero_poliza: str) -> dict:
    """Consulta la información de una póliza por su número."""

    # si viene vacío → respuesta controlada de error
    if not numero_poliza or not numero_poliza.strip():
        return {"success": False, "message": "Número de póliza no proporcionado"}

    poliza = _buscar_poliza(numero_poliza)

    # si no está → respuesta controlada "no encontrada"
    if not poliza:
        return {"success": False, "message": "Póliza no encontrada"}

    # si está → respuesta de éxito con los datos reales
    return {"success": True, "data": poliza}

def consultar_siniestro(numero_siniestro: str) -> dict:
    """Consulta la información de un siniestro por su número."""
    
    numero_siniestro = numero_siniestro.strip().upper()
    
    if not numero_siniestro:
        return {"success": False, "message": "Número de siniestro no proporcionado"}
    
    siniestros = _cargar_json("siniestros_historico.json")
    siniestro = _buscar(siniestros, "numero_siniestro", numero_siniestro)
    
    if not siniestro:
        return {"success": False, "message": "Siniestro no encontrado"}

    return {"success": True, "data": siniestro}


# Tool para consultar documentación oficial de Seguros Horizonte (condiciones generales y FAQs) del paso 4. Usa RAG (retrieval-augmented generation) con Chroma y embeddings de Gemini.
def consulta_documentacion(
    query: str, producto: Literal["auto", "hogar", "salud"] | None = None
) -> list[dict]:

    """Busca en la documentación oficial de Seguros Horizonte (condiciones generales y FAQs).

    Úsala para dudas sobre coberturas, exclusiones, carencias, franquicias, plazos o trámites.
    NO la uses para consultar datos de una póliza o de un siniestro concretos
    (para eso usa consultar_poliza o consultar_siniestro).

    Args:
        query: Términos clave con lo esencial de la duda (ej. "rotura de lunas",
            "cirugía estética", "daños por agua"), no la frase literal del cliente.
        producto: Opcional. Limita la búsqueda a "auto", "hogar" o "salud".
            Si se omite (None), busca en toda la documentación (incluidas FAQs).
    """
    vectorstore = get_vectorstore()
    # filtro para limitar la búsqueda a un producto concreto, si se proporciona
    filtro = {"producto": producto} if producto else None
    # realiza la búsqueda de los 3 chunks más relevantes según el query y el filtro
    vectores = vectorstore.similarity_search(query, k=3, filter=filtro)

    resultados = []
    for vector in vectores:
        resultados.append({
            "documento": vector.metadata.get("documento"),
            "fuente": vector.metadata.get("fuente"),
            "producto": vector.metadata.get("producto"),
            "seccion": vector.metadata.get("seccion"),
            "contenido": vector.page_content,
        })

    return resultados

# Tool para abrir un siniestro y que pida al usuario los datos que falten

def abrir_siniestro(
    numero_poliza: Annotated[str | None, Field(description='Número de póliza del cliente (ej. "P-10023").')] = None,
    descripcion: Annotated[str | None, Field(description='Descripción breve del daño o incidente ocurrido (ej. "rotura de tubería", "colisión frontal"). Rellénala siempre que el cliente cuente qué ha pasado.')] = None,
    fecha: Annotated[str | None, Field(description='Fecha exacta del siniestro en formato AAAA-MM-DD (no futura). Solo rellénala si el cliente dio una fecha concreta; NUNCA asumas "hoy".')] = None,
    importe_estimado: Annotated[float | None, Field(description='Importe estimado del daño en euros (mayor que 0).')] = None,
) -> dict:
    """Valida y prepara un borrador de siniestro nuevo (no lo registra definitivamente).

    Llama a esta tool en cuanto el cliente quiera abrir o declarar un siniestro,
    pasando únicamente los datos que el cliente ya haya proporcionado (sin inventar
    ninguno y dejando en None los que falten). Llámala una sola vez por turno; si
    devuelve missing_fields, no vuelvas a llamarla (el nodo de respuesta pedirá los
    datos faltantes al cliente en el siguiente turno).

    Args:
        numero_poliza: Número de póliza del cliente (ej. "P-10023").
        descripcion: Descripción breve de lo ocurrido.
        fecha: Fecha exacta del siniestro en formato AAAA-MM-DD (no futura).
            Solo rellénala si el cliente dio una fecha concreta; NUNCA asumas
            "hoy" ni inventes una fecha si no la dijo (déjala en None).
        importe_estimado: Importe estimado del daño en euros (mayor que 0).
    """
    faltan: list[str] = []
    if not numero_poliza or not numero_poliza.strip():
        faltan.append("numero_poliza")
    if not descripcion or not descripcion.strip():
        faltan.append("descripcion")
    if not fecha or not fecha.strip():
        faltan.append("fecha")
    if importe_estimado is None:
        faltan.append("importe_estimado")

    if faltan:
        return {
            "success": False,
            "missing_fields": faltan,
            "message": f"Faltan datos obligatorios: {', '.join(faltan)}",
        }

    errores: list[str] = []

    poliza = _buscar_poliza(numero_poliza)
    if not poliza:
        errores.append("Póliza no encontrada")
    elif poliza.get("estado") != "vigente":
        errores.append("La póliza no está vigente")

    try:
        fecha_dt = datetime.strptime(fecha.strip(), "%Y-%m-%d").date()
        if fecha_dt > date.today():
            errores.append("La fecha del siniestro no puede ser futura")
    except ValueError:
        errores.append("La fecha debe tener formato AAAA-MM-DD")

    if importe_estimado <= 0:
        errores.append("El importe estimado debe ser mayor que 0")

    if errores:
        return {
            "success": False,
            "errors": errores,
            "message": "; ".join(errores),
        }

    return {
        "success": True,
        "status": "pendiente_revision",
        "data": {
            "numero_poliza": poliza["numero_poliza"],
            "producto": poliza["producto"],
            "descripcion": descripcion.strip(),
            "fecha": fecha.strip(),
            "importe_estimado": float(importe_estimado),
        },
    }

def asignar_perito(siniestro: dict) -> dict:
    """Asigna un perito a un siniestro pendiente de revisión.

    Args:
        siniestro: Diccionario con los datos del siniestro (debe incluir "producto").
    """
    producto = siniestro.get("producto")
    if not producto:
        return {"success": False, "message": "El siniestro no tiene producto definido"}

    # Asignación de perito según el producto
    peritos = {
        "auto": {"nombre": "Laura Pérez", "email": "laura.perez@seguros.com"},
        "hogar": {"nombre": "Carlos García", "email": "carlos.garcia@seguros.com"},
        "salud": {"nombre": "María López", "email": "maria.lopez@seguros.com"},
    }

    perito = peritos.get(producto)
    if not perito:
        return {"success": False, "message": "No hay perito disponible para este producto"}

    return {"success": True, "perito": perito}

def analizar_fotos (fotos: list[str]) -> dict:
    """Analiza fotos de un siniestro y devuelve un dict con la evaluación.

    Args:
        fotos: Lista de URLs o paths de las fotos a analizar.
    """
    if not fotos:
        return {"success": False, "message": "No se proporcionaron fotos para analizar"}

    # Simulación de análisis de fotos (en un caso real, se llamaría a un modelo de visión)
    evaluacion = []
    for i, foto in enumerate(fotos):
        evaluacion.append({
            "foto": foto,
            "evaluacion": f"Foto {i+1}: daño visible, requiere revisión",
        })

    return {"success": True, "evaluacion": evaluacion}

def valorar_dano (descripcion: str, fotos: list[str]) -> dict:
    """Valora el daño de un siniestro según la descripción y las fotos.

    Args:
        descripcion: Descripción breve del daño o incidente.
        fotos: Lista de URLs o paths de las fotos a analizar.
    """
    if not descripcion or not descripcion.strip():
        return {"success": False, "message": "Descripción del daño no proporcionada"}
    if not fotos:
        return {"success": False, "message": "No se proporcionaron fotos para valorar el daño"}

    # Simulación de valoración del daño (en un caso real, se llamaría a un modelo de valoración)
    valoracion = {
        "descripcion": descripcion.strip(),
        "importe_estimado": 1500.0,  # Valor estimado simulado
        "comentario": "Valoración preliminar basada en la descripción y las fotos",
    }

    return {"success": True, "valoracion": valoracion}

def emitir_informe( siniestro: dict, valoracion: dict) -> dict:
    """Emite un informe final del siniestro con la valoración del daño.

    Args:
        siniestro: Diccionario con los datos del siniestro.
        valoracion: Diccionario con la valoración del daño.
    """
    if not siniestro or not valoracion:
        return {"success": False, "message": "Datos insuficientes para emitir el informe"}

    informe = {
        "numero_poliza": siniestro.get("numero_poliza"),
        "producto": siniestro.get("producto"),
        "descripcion": valoracion.get("descripcion"),
        "importe_estimado": valoracion.get("importe_estimado"),
        "comentario": valoracion.get("comentario"),
        "fecha_informe": date.today().isoformat(),
    }

    return {"success": True, "informe": informe}

def consultar_peritacion(siniestro: dict) -> dict:
    """Consulta el estado de la peritación de un siniestro.

    Args:
        siniestro: Diccionario con los datos del siniestro.
    """
    if not siniestro:
        return {"success": False, "message": "Datos insuficientes para consultar la peritación"}

    # Simulación de consulta de peritación (en un caso real, se consultaría una base de datos)
    estado_peritacion = {
        "numero_poliza": siniestro.get("numero_poliza"),
        "producto": siniestro.get("producto"),
        "estado": "en_proceso",  # Estado simulado
        "fecha_actualizacion": date.today().isoformat(),
    }

    return {"success": True, "estado_peritacion": estado_peritacion}