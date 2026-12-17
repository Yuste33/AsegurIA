"""Sube el golden set de AsegurIA a Langfuse como el dataset 'aseguria-golden'."""
import json
import pathlib

import truststore

truststore.inject_into_ssl()

from dotenv import load_dotenv
from langfuse import get_client

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
GOLDEN_SET_PATH = ROOT_DIR / "evals" / "golden_set_aseguria.json"
DATASET_NAME = "aseguria-golden"


def main() -> None:
    load_dotenv(ROOT_DIR / ".env")
    langfuse = get_client()

    if not langfuse.auth_check():
        raise RuntimeError(
            "No se pudo autenticar con Langfuse. Revisa LANGFUSE_PUBLIC_KEY, "
            "LANGFUSE_SECRET_KEY y LANGFUSE_BASE_URL en .env"
        )

    with open(GOLDEN_SET_PATH, "r", encoding="utf-8") as f:
        casos = json.load(f)

    langfuse.create_dataset(
        name=DATASET_NAME,
        description=(
            "Golden set de 12 casos para evaluar AsegurIA: coberturas (RAG), "
            "consultas MCP, apertura de siniestros y casos negativos/guardrails."
        ),
    )

    for caso in casos:
        langfuse.create_dataset_item(
            dataset_name=DATASET_NAME,
            id=caso["id"],
            input={"pregunta": caso["input"]},
            expected_output=caso["expected_output"],
            metadata={
                "categoria": caso["categoria"],
                "requires_human": caso["requires_human"],
                "tool_esperada": caso.get("tool_esperada"),
            },
        )
        print(f"  [OK] {caso['id']} ({caso['categoria']})")

    langfuse.flush()
    print(f"\nDataset '{DATASET_NAME}' actualizado con {len(casos)} casos en Langfuse.")


if __name__ == "__main__":
    main()
