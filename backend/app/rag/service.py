from backend.app.rag.retriever import retrieve_context


class RAGServiceError(Exception):
    """Raised when knowledge retrieval fails."""


async def retrieve_knowledge(
    query: str,
    n_results: int = 5,
) -> dict:
    """Retrieve relevant cybersecurity knowledge."""

    try:
        matches = await retrieve_context(
            query=query,
            n_results=n_results,
        )

    except Exception as exc:
        raise RAGServiceError(
            "Cybersecurity knowledge retrieval failed."
        ) from exc

    if not matches:
        return {
            "context": "",
            "sources": [],
            "retrieved": 0,
        }

    context_parts = []
    sources = []

    for index, match in enumerate(matches, 1):
        metadata = match.get("metadata") or {}
        source = str(metadata.get("source", "unknown"))

        context_parts.append(
            f"[Knowledge {index} | Source: {source}]\n"
            f"{match.get('text', '')}"
        )

        sources.append({
            "source": source,
            "document_id": metadata.get("document_id"),
            "chunk_index": metadata.get("chunk_index"),
            "distance": match.get("distance"),
        })

    return {
        "context": "\n\n".join(context_parts),
        "sources": sources,
        "retrieved": len(matches),
    }
