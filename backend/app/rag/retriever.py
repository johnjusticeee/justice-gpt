import hashlib
import uuid

from .config import EMBEDDING_BATCH_SIZE
from .chunker import chunk_text
from .embeddings import generate_embeddings
from .vector_store import upsert_chunks, search_similar


async def index_document(
    text: str,
    metadata: dict | None = None,
) -> dict:
    """Chunk, embed and store a document in ChromaDB."""

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Document text cannot be empty.")

    metadata = metadata or {}
    chunks = chunk_text(text)

    if not chunks:
        return {
            "indexed": 0,
            "message": "No text chunks were produced.",
        }

    source = str(metadata.get("source", "unknown"))
    document_hash = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()[:16]

    document_id = str(metadata.get("document_id") or document_hash)

    ids = []
    stored_metadata = []

    for index, chunk in enumerate(chunks):
        ids.append(
            f"{document_id}_{index}_{uuid.uuid5(uuid.NAMESPACE_DNS, chunk).hex[:12]}"
        )

        safe_metadata = {
            str(key): value
            for key, value in metadata.items()
            if isinstance(value, (str, int, float, bool))
        }

        safe_metadata.update({
            "source": source,
            "document_id": document_id,
            "chunk_index": index,
        })

        stored_metadata.append(safe_metadata)

    all_embeddings = []

    for start in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
        batch = chunks[start:start + EMBEDDING_BATCH_SIZE]
        vectors = await generate_embeddings(batch)
        all_embeddings.extend(vectors)

    upsert_chunks(
        ids=ids,
        documents=chunks,
        embeddings=all_embeddings,
        metadatas=stored_metadata,
    )

    return {
        "indexed": len(chunks),
        "document_id": document_id,
        "source": source,
    }


async def retrieve_context(
    query: str,
    n_results: int = 5,
    where: dict | None = None,
) -> list[dict]:
    """Retrieve relevant document chunks for a user query."""

    if not isinstance(query, str) or not query.strip():
        return []

    query_vectors = await generate_embeddings([query])

    return search_similar(
        embedding=query_vectors[0],
        n_results=n_results,
        where=where,
    )
