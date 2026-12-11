import os

import uvicorn
from dotenv import load_dotenv
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
import logging
import warnings
import truststore
# Usa el almacén de certificados nativo de Windows antes de importar clientes HTTP/SDKs
truststore.inject_into_ssl()

logging.disable(level=logging.WARNING)
warnings.filterwarnings('ignore', category=UserWarning)
warnings.filterwarnings('ignore', category=FutureWarning)

load_dotenv()


perito_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url="http://127.0.0.1:8011/mcp"),
    )

SYSTEM_PROMPT = """Eres el perito de seguros horizonte.

1. Primero ejecuta las tools necesarias si la consulta lo requiere:
- asignar_perito: si el cliente da un número de siniestro y quiere que se le asigne un perito. Pásale el numero_siniestro (y el día preferido si lo indica); la tool registra la peritación.
- consultar_peritacion: si el cliente quiere saber el estado de una peritación (por número de siniestro o id de peritación).
- analizar_fotos: si el cliente da un número de póliza o siniestro y quiere que se analicen fotos de un daño/incidente.
- valorar_dano: si el cliente da un número de póliza o siniestro y quiere que se valore un daño/incidente.
- emitir_informe: si el cliente da un número de póliza o siniestro y quiere que se emita un informe de peritación.


Reglas:
- No inventes datos ni llames a ninguna tool si falta un dato obligatorio (como el número de póliza o siniestro).
- No ocultes errores devueltos por las tools.
"""



PORT = 8001
HOST = os.environ.get("AGENT_HOST", "127.0.0.1")

perito_agent = LlmAgent (
    model="gemini-3.5-flash-lite",
    name="PeritoAgent",
    tools=[perito_tools],
    description = "Perito de Seguros Horizonte: asigna peritos, consulta peritaciones, analiza fotos, valora daños y emite informes",
    instruction = SYSTEM_PROMPT,
)

def main() -> None:
    # Make your agent A2A-compatible
    a2a_app = to_a2a(perito_agent, host=HOST, port=PORT)
    print("Running perito")
    uvicorn.run(a2a_app, host=HOST, port=PORT)

    
if __name__ == "__main__":
    main()
        