"""Knowledge RAG: Azure AI Search retrieval-augmented generation foundation."""

from knowledge_rag.errors import (
    CitationError,
    DocumentNotFoundError,
    IngestionError,
    InvalidInputError,
    ProviderError,
    RagError,
)
from knowledge_rag.ingestion import chunk_document, chunk_text, load_directory, load_document
from knowledge_rag.models import Answer, Chunk, Citation, Document, SearchHit
from knowledge_rag.pipeline import NO_ANSWER_TEXT, PipelineConfig, RagPipeline

__all__ = [
    "NO_ANSWER_TEXT",
    "Answer",
    "Chunk",
    "Citation",
    "CitationError",
    "Document",
    "DocumentNotFoundError",
    "IngestionError",
    "InvalidInputError",
    "PipelineConfig",
    "ProviderError",
    "RagError",
    "RagPipeline",
    "SearchHit",
    "chunk_document",
    "chunk_text",
    "load_directory",
    "load_document",
]
