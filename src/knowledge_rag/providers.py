"""Provider interfaces for embeddings, vector search, and chat generation.

Concrete implementations live in :mod:`knowledge_rag.azure` (Azure AI Search
and Azure OpenAI) and :mod:`knowledge_rag.local` (deterministic test doubles).
"""

import math
from collections.abc import Sequence
from typing import Protocol

from knowledge_rag.models import Chunk, SearchHit


def _is_finite_number(value: object) -> bool:
    if not isinstance(value, int | float) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _valid_search_hit(hit: object) -> bool:
    if not isinstance(hit, SearchHit) or not isinstance(hit.chunk, Chunk):
        return False
    chunk = hit.chunk
    return (
        _is_finite_number(hit.score)
        and isinstance(chunk.chunk_id, str)
        and bool(chunk.chunk_id.strip())
        and isinstance(chunk.source, str)
        and bool(chunk.source.strip())
        and type(chunk.index) is int
        and chunk.index >= 0
        and isinstance(chunk.text, str)
        and bool(chunk.text.strip())
    )


class EmbeddingProvider(Protocol):
    """Turns text into dense vectors."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts.

        Args:
            texts: Texts to embed.

        Returns:
            One nonempty finite vector per input text, in input order, with
            the same dimensionality for every text.

        Raises:
            ProviderError: If the provider fails.
        """


class SearchIndex(Protocol):
    """Stores chunk vectors and returns the nearest chunks for a query vector."""

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Insert or replace chunks with their vectors.

        Args:
            chunks: Chunks to store.
            vectors: One vector per chunk, in the same order.

        Raises:
            InvalidInputError: If ``chunks`` and ``vectors`` differ in length.
            ProviderError: If the provider fails.
        """

    def search(self, vector: Sequence[float], top_k: int) -> list[SearchHit]:
        """Return up to ``top_k`` hits ordered by descending score.

        Args:
            vector: Query vector.
            top_k: Maximum number of hits.

        Returns:
            Hits with finite scores and complete chunks, ordered by descending score.

        Raises:
            ProviderError: If the provider fails.
        """


class ChatProvider(Protocol):
    """Generates a completion from a system and user prompt."""

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a completion.

        Args:
            system_prompt: Instructions for the model.
            user_prompt: The grounded question prompt.

        Returns:
            The generated text.

        Raises:
            ProviderError: If the provider fails.
        """
