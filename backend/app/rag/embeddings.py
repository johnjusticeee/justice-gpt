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
