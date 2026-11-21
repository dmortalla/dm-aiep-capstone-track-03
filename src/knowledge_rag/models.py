"""Immutable data records passed between pipeline stages."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Document:
    """A loaded source document.

    Attributes:
        source: Stable identifier for the document (for example a relative path).
        text: Full UTF-8 text of the document.
    """

    source: str
    text: str


@dataclass(frozen=True, slots=True)
class Chunk:
    """A contiguous slice of a document that is embedded and indexed.

    Attributes:
        chunk_id: Deterministic, URL-safe identifier (hex digest).
        source: Identifier of the originating document.
        index: Zero-based position of the chunk within its document.
        text: Chunk text.
    """

    chunk_id: str
    source: str
    index: int
    text: str


@dataclass(frozen=True, slots=True)
class SearchHit:
    """A chunk returned by a search index with its relevance score.

    Attributes:
        chunk: The retrieved chunk.
        score: Provider-specific relevance score; higher is more relevant.
    """

    chunk: Chunk
    score: float


@dataclass(frozen=True, slots=True)
class Citation:
    """A resolved reference from an answer marker to a retrieved chunk.

    Attributes:
        marker: The numeric marker used in the answer text, e.g. ``1`` for ``[1]``.
        source: Identifier of the cited document.
        chunk_id: Identifier of the cited chunk.
        chunk_index: Position of the cited chunk within its document.
    """

    marker: int
    source: str
    chunk_id: str
    chunk_index: int


@dataclass(frozen=True, slots=True)
class Answer:
    """The result of answering a question.

    Attributes:
        question: The validated question text.
        text: The answer text returned to the caller.
        citations: Citations resolved from markers in ``text``.
        grounded: ``True`` when the answer has valid source markers.
            ``False`` for a no-answer result.
    """

    question: str
    text: str
    citations: tuple[Citation, ...]
    grounded: bool
