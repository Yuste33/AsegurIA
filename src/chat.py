import logging
import pathlib
import sys

SRC_DIR = str(pathlib.Path(__file__).resolve().parent)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
from graph import graph, langfuse
from langgraph.types import Command

from graph import graph


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    thread_id = sys.argv[1] if len(sys.argv) > 1 else "chat-consola-1"
    config = {
    "configurable": {"thread_id": thread_id},
    "metadata": {"langfuse_session_id": thread_id},
}
    print("==============================================")
    print("  AsegurIA — Asistente de Seguros Horizonte")
    print(f"  Sesión persistente (thread_id): {thread_id}")
    print("  Escribe 'salir' para terminar.")
    print("==============================================\n")

    while True:
        try:
            entrada = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nHasta pronto.")
            break

        if not entrada:
            continue
        if entrada.lower() in {"salir", "exit", "quit"}:
            print("AsegurIA: ¡Hasta pronto!")
            break

        resultado = graph.invoke(
            {"messages": [{"role": "user", "content": entrada}]},
            config=config,
        )

        # Si el grafo se pausó por Human-in-the-loop (interrupt)
        while resultado.get("__interrupt__"):
            info = resultado["__interrupt__"][0].value
            print("\n[REVISIÓN HUMANA REQUERIDA]")
            print(f"  Contexto: {info}")
            aprobar = input("  [Agente humano] ¿Aprobar? (s/n): ").strip().lower()
            comentario = input("  [Agente humano] Comentario: ").strip()
            decision = {
                "aprobado": aprobar in {"s", "si", "sí", "y", "yes"},
                "comentario": comentario or ("Aprobado" if aprobar.startswith("s") else "Rechazado"),
            }
            resultado = graph.invoke(Command(resume=decision), config=config)

        ultimo_mensaje = resultado["messages"][-1]
        texto = ultimo_mensaje.content if hasattr(ultimo_mensaje, "content") else str(ultimo_mensaje)
        langfuse.flush()
        print(f"\nAsegurIA: {texto}\n")


if __name__ == "__main__":
    main()
