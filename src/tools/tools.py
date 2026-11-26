from typing import Literal #import para que la llm pueda inferir el tipo de dato de la variable producto en la función consulta_documentacion
from langchain_core.tools import tool
import json
import pathlib
from ingest import get_vectorstore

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

@tool
def consultar_poliza(numero_poliza: str) -> dict:
    """Consulta la información de una póliza por su número."""

    # Para que si el usuario mete espacios o minúsculas, no falle la búsqueda:
    numero_poliza = numero_poliza.strip().upper()

    # si viene vacío → respuesta controlada de error
    if not numero_poliza:
        return {"success": False, "message": "Número de póliza no proporcionado"}

    # cargar polizas_clientes.json y buscar por "numero_poliza"
    polizas = _cargar_json("polizas_clientes.json")
    poliza = _buscar(polizas, "numero_poliza", numero_poliza)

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
        
