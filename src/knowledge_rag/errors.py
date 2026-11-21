"""Exception hierarchy for the knowledge RAG package."""


class RagError(Exception):
    """Base class for every error raised by this package."""


class InvalidInputError(RagError, ValueError):
    """Raised when caller-supplied input fails validation."""


class DocumentNotFoundError(RagError):
    """Raised when a requested source document or directory does not exist."""


class IngestionError(RagError):
    """Raised when a document exists but cannot be ingested."""


class ProviderError(RagError):
    """Raised when an embedding, search, or chat provider fails or misbehaves."""


class CitationError(RagError):
    """Raised when a generated answer has missing or invalid source citations."""
