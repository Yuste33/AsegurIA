import chromadb

from src.ingest import CHROMA_DIR, COLLECTION_NAME, get_vectorstore


def test_indice_persistente_en_disco():
    assert CHROMA_DIR.exists() and CHROMA_DIR.is_dir(), (
        "No existe chroma_db/. Ejecuta primero: .venv\\Scripts\\python.exe src\\ingest.py"
    )
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_collection(name=COLLECTION_NAME)
    assert collection.count() > 0


def test_metadatos_obligatorios_y_cuatro_productos():
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_collection(name=COLLECTION_NAME)
    datos = collection.get(include=["metadatas"])
    metadatas = datos["metadatas"]

    assert len(metadatas) > 0

    productos_validos = {"auto", "hogar", "salud", "general"}
    productos_encontrados = set()

    for meta in metadatas:
        assert "producto" in meta
        assert meta["producto"] in productos_validos
        assert "seccion" in meta and isinstance(meta["seccion"], str) and meta["seccion"].strip()
        productos_encontrados.add(meta["producto"])

    assert productos_encontrados == productos_validos


def test_consulta_lunas_devuelve_chunk_auto():
    vectorstore = get_vectorstore()
    resultados = vectorstore.similarity_search("lunas", k=3)

    assert len(resultados) > 0
    top = resultados[0]
    assert top.metadata["producto"] == "auto"
    assert top.metadata["fuente"] == "condiciones_generales_auto.md"
    assert "lunas" in top.metadata["seccion"].lower()
    assert "lunas" in top.page_content.lower()


def test_consulta_filtrada_por_producto():
    vectorstore = get_vectorstore()
    resultados = vectorstore.similarity_search(
        "cirugía estética", k=3, filter={"producto": "salud"}
    )

    assert len(resultados) > 0
    assert all(doc.metadata["producto"] == "salud" for doc in resultados)
    assert "exclusiones" in resultados[0].metadata["seccion"].lower()
