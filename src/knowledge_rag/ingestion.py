"""Document loading and deterministic text chunking."""

import hashlib
from pathlib import Path

from knowledge_rag.errors import DocumentNotFoundError, IngestionError, InvalidInputError
from knowledge_rag.models import Chunk, Document

SUPPORTED_SUFFIXES = frozenset({".txt", ".md"})
MAX_DOCUMENT_BYTES = 5_000_000


def load_document(path: Path, source: str | None = None) -> Document:
    """Load a single UTF-8 text or Markdown document.

    Args:
        path: Path to a ``.txt`` or ``.md`` file.
        source: Optional identifier to record for the document. Defaults to the
            file name.

    Returns:
        The loaded document.

    Raises:
        InvalidInputError: If ``path`` is not a ``Path``, is not a regular file,
            has an unsupported suffix, or exceeds ``MAX_DOCUMENT_BYTES``.
        DocumentNotFoundError: If ``path`` does not exist.
        IngestionError: If the file is not valid UTF-8 or contains no text.
    """
    if not isinstance(path, Path):
        raise InvalidInputError(f"path must be a pathlib.Path, got {type(path).__name__}")
    if not path.exists():
        raise DocumentNotFoundError(f"Document not found: {path}")
    if not path.is_file():
        raise InvalidInputError(f"Not a regular file: {path}")
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise InvalidInputError(
            f"Unsupported document type {path.suffix!r}; supported: {sorted(SUPPORTED_SUFFIXES)}"
        )
    try:
        with path.open("rb") as file:
            data = file.read(MAX_DOCUMENT_BYTES + 1)
    except FileNotFoundError as exc:
        raise DocumentNotFoundError(f"Document not found: {path}") from exc
    except OSError as exc:
        raise IngestionError(f"Document could not be read: {path}") from exc
    if len(data) > MAX_DOCUMENT_BYTES:
        raise InvalidInputError(f"Document exceeds {MAX_DOCUMENT_BYTES} bytes: {path}")
    try:
        text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as exc:
        raise IngestionError(f"Document is not valid UTF-8: {path}") from exc
    if not text.strip():
        raise IngestionError(f"Document is empty: {path}")
    return Document(source=source if source is not None else path.name, text=text)


def load_directory(directory: Path) -> list[Document]:
    """Recursively load every supported document under a directory.

    Documents are returned sorted by path so ingestion order is deterministic.
    Symlinks and junctions within the directory are skipped.
    Each document's ``source`` is its POSIX path relative to ``directory``.

    Args:
        directory: Directory to scan.

    Returns:
        The loaded documents.

    Raises:
        InvalidInputError: If ``directory`` is not a ``Path`` or not a directory.
        DocumentNotFoundError: If ``directory`` does not exist or contains no
            supported documents.
        IngestionError: If any supported document cannot be ingested.
    """
    if not isinstance(directory, Path):
        raise InvalidInputError(
            f"directory must be a pathlib.Path, got {type(directory).__name__}"
        )
    if not directory.exists():
        raise DocumentNotFoundError(f"Directory not found: {directory}")
    if not directory.is_dir():
        raise InvalidInputError(f"Not a directory: {directory}")
    paths: list[Path] = []
    for root, subdirs, filenames in directory.walk():
        subdirs[:] = [name for name in subdirs if not (root / name).is_junction()]
        for name in filenames:
            path = root / name
            if (
                path.suffix.lower() in SUPPORTED_SUFFIXES
                and not path.is_symlink()
                and path.is_file()
            ):
                paths.append(path)
    if not paths:
        raise DocumentNotFoundError(f"No supported documents found in {directory}")
    return [load_document(p, source=p.relative_to(directory).as_posix()) for p in sorted(paths)]


def _validate_chunk_params(chunk_size: int, overlap: int) -> None:
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
        raise InvalidInputError(f"chunk_size must be a positive integer, got {chunk_size!r}")
    if isinstance(overlap, bool) or not isinstance(overlap, int) or overlap < 0:
        raise InvalidInputError(f"overlap must be a non-negative integer, got {overlap!r}")
    if overlap >= chunk_size:
        raise InvalidInputError(
            f"overlap ({overlap}) must be smaller than chunk_size ({chunk_size})"
        )


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    """Split text into overlapping, word-aligned chunks.

    Whitespace is normalised to single spaces. Chunks never exceed
    ``chunk_size`` characters; boundaries fall on spaces unless a single word
    is longer than ``chunk_size``, in which case it is hard-split. Each chunk
    after the first starts at a word boundary roughly ``overlap`` characters
    before the end of the previous chunk.

    Args:
        text: Text to split.
        chunk_size: Maximum characters per chunk.
        overlap: Approximate characters shared between consecutive chunks.

    Returns:
        The chunks in document order. Empty if ``text`` has no content.

    Raises:
        InvalidInputError: If ``text`` is not a string or the size parameters
            are invalid.
    """
    if not isinstance(text, str):
        raise InvalidInputError(f"text must be a string, got {type(text).__name__}")
    _validate_chunk_params(chunk_size, overlap)

    normalized = " ".join(text.split())
    length = len(normalized)
    chunks: list[str] = []
    start = 0
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            split = normalized.rfind(" ", start + 1, end + 1)
            if split > start:
                end = split
        chunks.append(normalized[start:end].strip())
        if end >= length:
            break
        next_start = end - overlap
        if next_start > 0 and normalized[next_start - 1] != " ":
            space = normalized.find(" ", next_start, end)
            next_start = space + 1 if space != -1 else end
        if next_start <= start:
            next_start = end
        while next_start < length and normalized[next_start] == " ":
            next_start += 1
        start = next_start
    return [c for c in chunks if c]


def make_chunk_id(source: str, index: int, text: str) -> str:
    """Return a deterministic, URL-safe chunk identifier.

    Args:
        source: Document identifier.
        index: Chunk position within the document.
        text: Chunk text.

    Returns:
        A 32-character lowercase hex digest.
    """
    digest = hashlib.sha256(f"{source}\x00{index}\x00{text}".encode()).hexdigest()
    return digest[:32]


def chunk_document(document: Document, chunk_size: int = 800, overlap: int = 100) -> list[Chunk]:
    """Split a document into identified chunks.

    Args:
        document: Document to split.
        chunk_size: Maximum characters per chunk.
        overlap: Approximate characters shared between consecutive chunks.

    Returns:
        The document's chunks in order.

    Raises:
        InvalidInputError: If ``document`` is not a ``Document``, has an empty
            source, or the size parameters are invalid.
        IngestionError: If the document produces no chunks.
    """
    if not isinstance(document, Document):
        raise InvalidInputError(f"document must be a Document, got {type(document).__name__}")
    if not isinstance(document.source, str) or not document.source.strip():
        raise InvalidInputError("document.source must be a non-empty string")
    pieces = chunk_text(document.text, chunk_size=chunk_size, overlap=overlap)
    if not pieces:
        raise IngestionError(f"Document has no text to chunk: {document.source}")
    return [
        Chunk(
            chunk_id=make_chunk_id(document.source, i, piece),
            source=document.source,
            index=i,
            text=piece,
        )
        for i, piece in enumerate(pieces)
    ]
