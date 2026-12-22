"""Interfaz web de Seguros Horizonte.

Sirve ui/index.html y, en el mismo origen, la API REST de ADK con los agentes
de src/ (el HTML habla con el Orquestador por /run_sse, igual que ADK Web).

Local:       .venv\\Scripts\\python.exe ui\\server.py   ->  http://127.0.0.1:8090
Contenedor:  servicio "ui" de compose.yaml
"""
import asyncio
import os
import pathlib

# Las llamadas A2A/MCP a 127.0.0.1 no deben pasar por el proxy corporativo
for _var in ("NO_PROXY", "no_proxy"):
    _actual = os.environ.get(_var, "")
    if "127.0.0.1" not in _actual:
        os.environ[_var] = ",".join(filter(None, [_actual, "localhost", "127.0.0.1"]))

import truststore

truststore.inject_into_ssl()

import uvicorn
from dotenv import load_dotenv
from fastapi.responses import FileResponse, JSONResponse
from google.adk.cli.fast_api import get_fast_api_app

UI_DIR = pathlib.Path(__file__).resolve().parent
ROOT_DIR = UI_DIR.parent
SRC_DIR = ROOT_DIR / "src"

load_dotenv(ROOT_DIR / ".env")

HOST = os.environ.get("UI_HOST", "127.0.0.1")
PORT = int(os.environ.get("UI_PORT", "8090"))
SESSION_URI = os.environ.get(
    "UI_SESSION_URI", f"sqlite+aiosqlite:///{(ROOT_DIR / 'ui_sessions.db').as_posix()}"
)

# Servicios que la interfaz muestra en el panel de estado
SERVICIOS = [
    {"id": "aseguria", "nombre": "AsegurIA", "tipo": "Agente A2A", "puerto": 8002},
    {"id": "perito", "nombre": "Perito", "tipo": "Agente A2A", "puerto": 8001},
    {"id": "riesgo", "nombre": "Riesgo", "tipo": "Agente A2A", "puerto": 8003},
    {"id": "mcp-aseguria", "nombre": "MCP AsegurIA", "tipo": "Servidor MCP", "puerto": 8010},
    {"id": "mcp-perito", "nombre": "MCP Perito", "tipo": "Servidor MCP", "puerto": 8011},
]

app = get_fast_api_app(
    agents_dir=str(SRC_DIR),
    session_service_uri=SESSION_URI,
    artifact_service_uri="memory://",
    use_local_storage=False,
    web=False,
    host=HOST,
    port=PORT,
)


async def _puerto_abierto(puerto: int) -> bool:
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", puerto), 1.0)
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    return True


@app.get("/ui/servicios")
async def estado_servicios() -> JSONResponse:
    estados = await asyncio.gather(*(_puerto_abierto(s["puerto"]) for s in SERVICIOS))
    return JSONResponse([{**s, "activo": activo} for s, activo in zip(SERVICIOS, estados)])


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(UI_DIR / "index.html", headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    print(f"Interfaz de Seguros Horizonte en http://{HOST}:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT)
