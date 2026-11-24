from langchain_core.tools import tool
import json
import pathlib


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
        
