from typing import Literal #import para que la llm pueda inferir el tipo de dato de la variable producto en la función consulta_documentacion
from langchain_core.tools import tool
import json
import pathlib
from src.ingest import get_vectorstore
from datetime import date, datetime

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

@tool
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

@tool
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
@tool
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

@tool
def abrir_siniestro(
    numero_poliza: str | None = None,
    descripcion: str | None = None,
    fecha: str | None = None,
    importe_estimado: float | None = None,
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
    



if __name__ == "__main__":
    poliza = consultar_poliza.invoke({"numero_poliza": "P-10023"})
    print("Consulta de póliza (válida):")
    print(poliza)

    siniestro = consultar_siniestro.invoke({"numero_siniestro": "S-5001"})
    print("\nConsulta de siniestro (válida):")
    print(siniestro)
    
    poliza2 = consultar_poliza.invoke({"numero_poliza": "P-9999"})
    print("Consulta de póliza (válida):")
    print(poliza2)
    
    siniestro2 = consultar_siniestro.invoke({"numero_siniestro": "S-9999"})
    print("\nConsulta de siniestro (válida):")
    print(siniestro2)
    
    poliza3 = consultar_poliza.invoke({"numero_poliza": ""})
    print("Consulta de póliza (válida):")
    print(poliza3)
        
    siniestro3 = consultar_siniestro.invoke({"numero_siniestro": ""})
    print("\nConsulta de siniestro (válida):")
    print(siniestro3)
        
