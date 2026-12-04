import os
import pathlib

import truststore

truststore.inject_into_ssl()

import chromadb
from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_community.document_loaders import TextLoader
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter

# Configuración de rutas y nombres de colección

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT_DIR / "data" / "docs"
CHROMA_DIR = ROOT_DIR / "chroma_db"
COLLECTION_NAME = "AsegurIA"
EMBEDDING_MODEL = "models/gemini-embedding-001"

DOCUMENTOS: dict[str, str] = {
    "condiciones_generales_auto.md": "auto",
    "condiciones_generales_hogar.md": "hogar",
    "condiciones_generales_salud.md": "salud",
    "faqs_aseguradora.md": "general",
}

HEADERS_TO_SPLIT_ON = [
    ("#", "documento"),
    ("##", "articulo"),
    ("###", "subseccion"),
]


def cargar_documentos() -> list[Document]:
    """Carga los 4 documentos Markdown con TextLoader en UTF-8."""
    documentos: list[Document] = []
    for fichero, producto in DOCUMENTOS.items():
        ruta = DOCS_DIR / fichero
        loader = TextLoader(str(ruta), encoding="utf-8")
        docs = loader.load()
        for doc in docs:
            doc.metadata["fuente"] = fichero
            doc.metadata["producto"] = producto
            documentos.append(doc)
    return documentos




def trocear_documento(documento: Document) -> list[Document]:
    """Divide un documento por cabeceras Markdown (#, ##, ###)."""
    splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=HEADERS_TO_SPLIT_ON,
        strip_headers=False,
    )
    return splitter.split_text(documento.page_content)



# Metadatos obligatorios: producto, (auto/hogar/salud/general) y seccion

def _solo_cabeceras(texto: str) -> bool:
    """Devuelve True si el chunk solo contiene líneas de cabecera o vacías."""
    return all(
        # Comprueba q cada linea tras quitar espacios es una cabecera markdown, o si esta vacia
        # Solo devuelve True si todas las lineas cumplen la condicion
        linea.strip().startswith("#") or not linea.strip()
        for linea in texto.splitlines()
    )


def anadir_metadatos(chunks: list[Document], documento_origen: Document) -> list[Document]:
    """Filtra chunks vacíos y asigna los metadatos obligatorios (producto y seccion)."""
    producto = documento_origen.metadata["producto"]
    fuente = documento_origen.metadata["fuente"]

    resultado: list[Document] = []
    for chunk in chunks:
        meta = chunk.metadata
        # Descartamos el preámbulo bajo '#' sin artículo y cabeceras sin texto
        if "articulo" not in meta or _solo_cabeceras(chunk.page_content):
            continue

        # Toma el titulo del artículo y, si existe, el de la subsección para formar la sección completa
        seccion = meta["articulo"]
        if "subseccion" in meta:
            seccion = f"{meta['articulo']} > {meta['subseccion']}"

        # Sobreescribimos los metadatos del chunk con un esquema limpio y uniforme
        chunk.metadata = {
            "producto": producto,
            "seccion": seccion,
            "documento": meta.get("documento", fuente),
            "fuente": fuente,
        }
        resultado.append(chunk)

    return resultado


# Embendings y vectorstore (ChromaDB) — reutilizables desde el RAG

def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Crea el cliente de embeddings de Gemini leyendo GEMINI_API_KEY de .env."""
    load_dotenv(ROOT_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY")

    # Si no está en el .env, lanzamos un error para que el usuario lo sepa
    if not api_key:
        raise RuntimeError("Falta GEMINI_API_KEY en el fichero .env")
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, GOOGLE_API_KEY=api_key)


def get_vectorstore() -> Chroma:
    """Abre o crea la colección persistente en ChromaDB (reutilizable desde el RAG)."""
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return Chroma(
        client=client,
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
    )


def guardar_en_chroma(chunks: list[Document]) -> None:
    """Reinicia la colección e inserta los chunks para evitar duplicados."""
    vectorstore = get_vectorstore()
    vectorstore.reset_collection()
    ids = [f"{c.metadata['fuente']}::{i}" for i, c in enumerate(chunks)]
    vectorstore.add_documents(chunks, ids=ids)
    print(f"Indexados {vectorstore._collection.count()} chunks en {CHROMA_DIR}")




def main() -> None:
    documentos = cargar_documentos()
    todos_los_chunks: list[Document] = []

    # Trocear cada documento y añadir metadatos
    for doc in documentos:
        chunks = trocear_documento(doc)
        chunks_con_meta = anadir_metadatos(chunks, doc)
        todos_los_chunks.extend(chunks_con_meta)

    print(f"Documentos cargados: {len(documentos)} | Chunks generados: {len(todos_los_chunks)}")
    guardar_en_chroma(todos_los_chunks)

    # Recorre todos los chunks y muestra el producto y la sección de cada uno
    for i in todos_los_chunks:
        print(f"  [{i.metadata['producto']:7}] {i.metadata['seccion']}")


if __name__ == "__main__":
    main()
