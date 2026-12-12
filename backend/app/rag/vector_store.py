import chromadb

from .config import CHROMA_PATH, RAG_COLLECTION_NAME


_client = None
_collection = None


def get_collection():
    """Create or retrieve the persistent ChromaDB collection."""

    global _client, _collection

    if _collection is not None:
        return _collection

    CHROMA_PATH.mkdir(parents=True, exist_ok=True)

    _client = chromadb.PersistentClient(
        path=str(CHROMA_PATH)
    )

    _collection = _client.get_or_create_collection(
        name=RAG_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    return _collection


def upsert_chunks(
    ids: list[str],
    documents: list[str],
    embeddings: list[list[float]],
    metadatas: list[dict],
) -> None:
    """Insert or update document chunks in ChromaDB."""

    if not ids:
        return

    if not (
        len(ids) == len(documents)
        == len(embeddings) == len(metadatas)
    ):
        raise ValueError("All chunk input lists must have equal lengths.")

    collection = get_collection()

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )


def search_similar(
    embedding: list[float],
    n_results: int = 5,
    where: dict | None = None,
) -> list[dict]:
    """Search ChromaDB for semantically similar chunks."""

    if n_results <= 0:
        return []

    collection = get_collection()

    if collection.count() == 0:
        return []

    query_args = {
        "query_embeddings": [embedding],
        "n_results": min(n_results, collection.count()),
        "include": ["documents", "metadatas", "distances"],
    }

    if where:
        query_args["where"] = where

    results = collection.query(**query_args)

    matches = []

    ids = results.get("ids", [[]])[0]
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    for index, document in enumerate(documents):
        matches.append({
            "id": ids[index],
            "text": document,
            "metadata": metadatas[index] or {},
            "distance": distances[index],
        })

    return matches
