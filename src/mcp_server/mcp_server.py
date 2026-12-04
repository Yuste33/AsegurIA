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
)

mcp = FastMCP("AsegurIA tools")

mcp.tool(consulta_documentacion)
mcp.tool(consultar_poliza)
mcp.tool(consultar_siniestro)
mcp.tool(abrir_siniestro)

if __name__ == "__main__":
    mcp.run(transport="stdio")
