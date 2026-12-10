import pathlib
import sys

SRC_DIR = str(pathlib.Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from fastmcp import FastMCP
from tools.tools import (
    abrir_siniestro,
    consulta_documentacion,
    consultar_poliza,
    consultar_siniestro,
    asignar_perito,
    analizar_fotos,
    valorar_dano,
    emitir_informe,
    consultar_peritacion
)

mcp = FastMCP("AsegurIA tools")
mcp2 = FastMCP("Perito tools")

mcp.tool(consulta_documentacion)
mcp.tool(consultar_poliza)
mcp.tool(consultar_siniestro)
mcp.tool(abrir_siniestro)

mcp2.tool(asignar_perito)
mcp2.tool(analizar_fotos)
mcp2.tool(valorar_dano)
mcp2.tool(emitir_informe)
mcp2.tool(consultar_peritacion)

# Puertos MCP (distintos de los agentes A2A: adk web 8000, perito A2A 8001)
PUERTO_ASEGURIA = 8010
PUERTO_PERITO = 8011

if __name__ == "__main__":
    # run() es bloqueante: un servidor por proceso/terminal.
    #   python src/mcp_server/mcp_server.py          -> AsegurIA (8010)
    #   python src/mcp_server/mcp_server.py perito   -> Perito   (8011)
    if len(sys.argv) > 1 and sys.argv[1] == "perito":
        mcp2.run(transport="http", host="127.0.0.1", port=PUERTO_PERITO)
    else:
        mcp.run(transport="http", host="127.0.0.1", port=PUERTO_ASEGURIA)
