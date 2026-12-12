
$ErrorActionPreference = "Stop"

$RagPath = Join-Path (Get-Location) "backend\app\rag"

if (-not (Test-Path $RagPath)) {
    throw "RAG folder not found: $RagPath. Run this script from the JUSTICE-GPT root folder."
}

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupPath = Join-Path (Get-Location) "backups\rag_$timestamp"

New-Item -ItemType Directory -Path $backupPath -Force | Out-Null

Get-ChildItem $RagPath -File -ErrorAction SilentlyContinue |
    Copy-Item -Destination $backupPath -Force

Write-Host "Existing RAG files backed up." -ForegroundColor Green

$files = [ordered]@{

"__init__.py" = @'
"""JUSTICE-GPT retrieval augmented generation package."""
'@

"config.py" = @'
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[3]

CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "150"))

EMBEDDING_API_URL = os.getenv(
    "EMBEDDING_API_URL",
    "https://openrouter.ai/api/v1/embeddings",
)

EMBEDDING_API_KEY = (
    os.getenv("EMBEDDING_API_KEY")
    or os.getenv("MODEL_API_KEY", "")
)

EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "openai/text-embedding-3-small",
)

EMBEDDING_TIMEOUT = int(os.getenv("EMBEDDING_TIMEOUT", "120"))
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))

CHROMA_PATH = Path(
    os.getenv("CHROMA_PATH", str(PROJECT_ROOT / "data" / "chroma"))
)

RAG_COLLECTION_NAME = os.getenv(
    "RAG_COLLECTION_NAME",
    "justice_gpt_knowledge",
)

MAX_DOCUMENT_SIZE_MB = int(os.getenv("MAX_DOCUMENT_SIZE_MB", "20"))

if CHUNK_SIZE <= 0:
    raise ValueError("RAG_CHUNK_SIZE must be greater than zero.")

if CHUNK_OVERLAP < 0 or CHUNK_OVERLAP >= CHUNK_SIZE:
    raise ValueError("RAG_CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
'@

"document_loader.py" = @'
from pathlib import Path

from pypdf import PdfReader

from .config import MAX_DOCUMENT_SIZE_MB


SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


class DocumentLoadError(Exception):
    """Raised when a document cannot be loaded."""


def load_document(file_path: str | Path) -> dict:
    path = Path(file_path)

    if not path.exists() or not path.is_file():
        raise DocumentLoadError("The specified document does not exist.")

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise DocumentLoadError(
            f"Unsupported file type: {path.suffix}. "
            "Supported types are PDF, TXT and Markdown."
        )

    max_bytes = MAX_DOCUMENT_SIZE_MB * 1024 * 1024

    if path.stat().st_size > max_bytes:
        raise DocumentLoadError(
            f"Document exceeds the {MAX_DOCUMENT_SIZE_MB} MB size limit."
        )

    try:
        if path.suffix.lower() == ".pdf":
            reader = PdfReader(str(path))

            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception as exc:
                    raise DocumentLoadError(
                        "The PDF is encrypted and cannot be read."
                    ) from exc

            pages = []

            for page in reader.pages:
                pages.append(page.extract_text() or "")

            text = "\n\n".join(pages)

        else:
            text = path.read_text(encoding="utf-8", errors="replace")

    except DocumentLoadError:
        raise
    except Exception as exc:
        raise DocumentLoadError(
            f"Failed to read document: {exc}"
        ) from exc

    text = text.strip()

    if not text:
        raise DocumentLoadError("The document contains no extractable text.")

    return {
        "text": text,
        "metadata": {
            "source": path.name,
            "file_path": str(path.resolve()),
            "file_type": path.suffix.lower(),
        },
    }
'@

"chunker.py" = @'
from .config import CHUNK_SIZE, CHUNK_OVERLAP


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """Split text into overlapping chunks, preferring word boundaries."""

    if not isinstance(text, str):
        raise TypeError("text must be a string.")

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")

    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError(
            "chunk_overlap must be non-negative and smaller than chunk_size."
        )

    text = " ".join(text.split())

    if not text:
        return []

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)

        if end < text_length:
            boundary = text.rfind(" ", start, end)

            if boundary > start:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        next_start = max(end - chunk_overlap, start + 1)

        while next_start < text_length and text[next_start].isspace():
            next_start += 1

        start = next_start

    return chunks
'@

"embeddings.py" = @'
import asyncio
import math

import httpx

from .config import (
    EMBEDDING_API_URL,
    EMBEDDING_API_KEY,
    EMBEDDING_MODEL,
    EMBEDDING_TIMEOUT,
)


class EmbeddingProviderError(Exception):
    """Raised when the remote embedding provider fails."""


async def generate_embeddings(
    texts: list[str],
) -> list[list[float]]:
    """Generate embeddings using an OpenAI-compatible remote API."""

    if not texts:
        return []

    if not EMBEDDING_API_KEY:
        raise EmbeddingProviderError(
            "Embedding API key is not configured."
        )

    if not EMBEDDING_API_URL or not EMBEDDING_MODEL:
        raise EmbeddingProviderError(
            "Embedding API URL or model is not configured."
        )

    if not all(isinstance(item, str) and item.strip() for item in texts):
        raise ValueError("Every embedding input must be a non-empty string.")

    headers = {
        "Authorization": f"Bearer {EMBEDDING_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": EMBEDDING_MODEL,
        "input": texts,
    }

    try:
        async with httpx.AsyncClient(
            timeout=EMBEDDING_TIMEOUT
        ) as client:
            response = await client.post(
                EMBEDDING_API_URL,
                headers=headers,
                json=payload,
            )

            response.raise_for_status()

        result = response.json()

    except httpx.HTTPStatusError as exc:
        raise EmbeddingProviderError(
            f"Embedding API returned HTTP {exc.response.status_code}."
        ) from exc

    except (httpx.RequestError, ValueError) as exc:
        raise EmbeddingProviderError(
            f"Embedding API request failed: {exc}"
        ) from exc

    if not isinstance(result, dict):
        raise EmbeddingProviderError(
            "Embedding API returned an invalid response."
        )

    data = result.get("data")

    if not isinstance(data, list) or len(data) != len(texts):
        raise EmbeddingProviderError(
            "Embedding API returned an unexpected number of vectors."
        )

    try:
        data.sort(key=lambda item: item["index"])

        embeddings = [
            item["embedding"] for item in data
        ]

        for vector in embeddings:
            if not isinstance(vector, list) or not vector:
                raise ValueError("Empty or invalid embedding vector.")

            if not all(
                isinstance(value, (int, float))
                and math.isfinite(value)
                for value in vector
            ):
                raise ValueError("Embedding contains invalid numeric values.")

        dimensions = len(embeddings[0])

        if any(len(vector) != dimensions for vector in embeddings):
            raise ValueError("Embedding dimensions are inconsistent.")

        return [
            [float(value) for value in vector]
            for vector in embeddings
        ]

    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise EmbeddingProviderError(
            f"Could not process embedding response: {exc}"
        ) from exc


async def generate_embedding(text: str) -> list[float]:
    """Generate one embedding vector."""

    results = await generate_embeddings([text])
    return results[0]
'@

"vector_store.py" = @'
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
'@

"retriever.py" = @'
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
'@

}

foreach ($entry in $files.GetEnumerator()) {
    $destination = Join-Path $RagPath $entry.Key

    Set-Content -Path $destination -Value $entry.Value -Encoding UTF8

    Write-Host "Updated $($entry.Key)" -ForegroundColor Green
}

Write-Host ""
Write-Host "RAG replacement completed." -ForegroundColor Green
Write-Host "Backup location: $backupPath" -ForegroundColor Cyan
