"""Deterministic, offline provider doubles.

These implement the provider interfaces without network access or credentials
so the pipeline can be exercised locally and in tests. They are not intended
to approximate the quality of Azure-hosted models.
"""

import hashlib
import math
import re
from collections.abc import Sequence

from knowledge_rag.errors import InvalidInputError
from knowledge_rag.models import Chunk, SearchHit

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a an and are as at be by can do does for from has have how i in is it many much "
    "must my of on or our the their there this to was we what when where which who "
    "why will with you your".split()
)
_SOURCE_RE = re.compile(r"^\[(\d+)\] source=.*\n(.+)$", re.MULTILINE)


def _tokens(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS]


class HashingEmbeddingProvider:
    """Bag-of-words feature-hashing embedder producing L2-normalised vectors.

    Args:
        dimensions: Vector length. Must be a positive integer.

    Raises:
        InvalidInputError: If ``dimensions`` is invalid.
    """

    def __init__(self, dimensions: int = 256) -> None:
        if isinstance(dimensions, bool) or not isinstance(dimensions, int) or dimensions <= 0:
            raise InvalidInputError(f"dimensions must be a positive integer, got {dimensions!r}")
        self.dimensions = dimensions

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts deterministically.

        Args:
            texts: Texts to embed.

        Returns:
            One normalised vector per text. Texts with no content tokens map to
            the zero vector.
        """
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in _tokens(text):
            digest = hashlib.sha256(token.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dimensions] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector


class InMemorySearchIndex:
    """Exact cosine-similarity search over vectors held in memory."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[Chunk, list[float]]] = {}
        self._dimensions: int | None = None

    def __len__(self) -> int:
        """Return the number of stored chunks."""
        return len(self._entries)

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Insert or replace chunks keyed by ``chunk_id``.

        Args:
            chunks: Chunks to store.
            vectors: One vector per chunk.

        Raises:
            InvalidInputError: If lengths differ or vector dimensions are
                inconsistent.
        """
        if len(chunks) != len(vectors):
            raise InvalidInputError(
                f"Got {len(chunks)} chunks but {len(vectors)} vectors; counts must match"
            )
        if not vectors:
            return
        dimensions = self._dimensions if self._dimensions is not None else len(vectors[0])
        if not dimensions or any(len(vector) != dimensions for vector in vectors):
            raise InvalidInputError("Vector dimensions must match the index and be nonzero")
        self._entries.update(
            (chunk.chunk_id, (chunk, list(vector)))
            for chunk, vector in zip(chunks, vectors, strict=True)
        )
        self._dimensions = dimensions

    def search(self, vector: Sequence[float], top_k: int) -> list[SearchHit]:
        """Return the ``top_k`` most similar chunks.

        Ties are broken by ``chunk_id`` so results are deterministic.

        Args:
            vector: Query vector.
            top_k: Maximum number of hits.

        Returns:
            Hits ordered by descending cosine similarity.

        Raises:
            InvalidInputError: If ``top_k`` is not positive or the vector
                dimension does not match stored vectors.
        """
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise InvalidInputError(f"top_k must be a positive integer, got {top_k!r}")
        if not self._entries:
            return []
        if len(vector) != self._dimensions:
            raise InvalidInputError(
                f"Vector has {len(vector)} dimensions; index expects {self._dimensions}"
            )
        hits = [
            SearchHit(chunk=chunk, score=_cosine(vector, stored))
            for chunk, stored in self._entries.values()
        ]
        hits.sort(key=lambda h: (-h.score, h.chunk.chunk_id))
        return hits[:top_k]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class ExtractiveChatProvider:
    """Chat double that answers with the first sentence of source ``[1]``.

    It parses the numbered-source prompt format produced by
    :func:`knowledge_rag.pipeline.build_user_prompt` and cites ``[1]``. If the
    prompt contains no sources it returns ``no_answer_text``.

    Args:
        no_answer_text: Text returned when the prompt has no sources.
    """

    def __init__(self, no_answer_text: str) -> None:
        self.no_answer_text = no_answer_text

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Return an extractive, cited answer.

        Args:
            system_prompt: Ignored by this double.
            user_prompt: Prompt containing numbered sources.

        Returns:
            The first sentence of source ``[1]`` followed by `` [1]``.
        """
        match = _SOURCE_RE.search(user_prompt)
        if match is None:
            return self.no_answer_text
        body = match.group(2).strip()
        sentence = re.split(r"(?<=[.!?])\s", body, maxsplit=1)[0]
        sentence = re.sub(r"\[(\d+)\]", r"(\1)", sentence)
        return f"{sentence} [{match.group(1)}]"
