import os
import pathlib

import truststore

# Usa el almacén de certificados nativo de Windows antes de importar clientes HTTP/SDKs
truststore.inject_into_ssl()

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def get_llm(temperature: float | None = None) -> ChatGoogleGenerativeAI:
    """Devuelve el chat de Gemini leyendo GEMINI_API_KEY de .env."""
    load_dotenv(ROOT_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Falta GEMINI_API_KEY en el fichero .env")
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    kwargs: dict = {
        "model": model_name,
        "google_api_key": api_key,
        "max_retries": 3,
    }
    if temperature is not None:
        kwargs["temperature"] = temperature
    return ChatGoogleGenerativeAI(**kwargs)


if __name__ == "__main__":
    # Prueba rápida de conexión
    print(get_llm().invoke("Responde solo con la palabra: OK").content)
