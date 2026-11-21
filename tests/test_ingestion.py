from pathlib import Path

import pytest

from knowledge_rag import (
    Document,
    DocumentNotFoundError,
    IngestionError,
    InvalidInputError,
    RagPipeline,
    chunk_document,
    chunk_text,
    load_directory,
    load_document,
)
from knowledge_rag.local import InMemorySearchIndex

# --- ingestion -------------------------------------------------------------


def test_load_directory_is_sorted_recursive_and_uses_relative_sources(docs_dir: Path) -> None:
    docs = load_directory(docs_dir)
    assert [d.source for d in docs] == [
        "onboarding.md",
        "refund_policy.md",
        "security/handbook.txt",
    ]
    assert "30 days" in docs[1].text


def test_load_directory_skips_unsupported_files(docs_dir: Path) -> None:
    (docs_dir / "image.png").write_bytes(b"\x89PNG")
    assert len(load_directory(docs_dir)) == 3


def test_load_directory_skips_linked_entries(
    docs_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    linked_file = docs_dir / "linked.txt"
    linked_file.write_text("linked text", encoding="utf-8")
    junction = docs_dir / "junction"
    junction.mkdir()
    (junction / "nested.txt").write_text("nested text", encoding="utf-8")
    # Simulate metadata without requiring Windows symlink creation privileges.
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == linked_file)
    monkeypatch.setattr(Path, "is_junction", lambda path: path == junction)
    assert len(load_directory(docs_dir)) == 3


def test_load_document_defaults_source_to_file_name(docs_dir: Path) -> None:
    doc = load_document(docs_dir / "onboarding.md")
    assert doc.source == "onboarding.md"


def test_empty_document_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "empty.txt"
    path.write_text("   \n\t", encoding="utf-8")
    with pytest.raises(IngestionError, match="empty"):
        load_document(path)


def test_non_utf8_document_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "latin1.txt"
    path.write_bytes("caf\xe9".encode("latin-1"))
    with pytest.raises(IngestionError, match="UTF-8"):
        load_document(path)


def test_document_byte_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("knowledge_rag.ingestion.MAX_DOCUMENT_BYTES", 4)
    path = tmp_path / "limited.txt"
    path.write_bytes("éé".encode())
    assert load_document(path).text == "éé"
    path.write_bytes("ééé".encode())
    with pytest.raises(InvalidInputError, match="exceeds 4 bytes"):
        load_document(path)


def test_ingest_indexes_all_chunks_and_is_idempotent(
    docs_dir: Path, pipeline: RagPipeline, index: InMemorySearchIndex
) -> None:
    initial = len(index)
    assert initial > 3  # chunk_size=200 splits at least one document
    count = pipeline.ingest(load_directory(docs_dir))
    assert count == initial
    assert len(index) == initial


# --- missing documents -----------------------------------------------------


def test_missing_document_raises(tmp_path: Path) -> None:
    with pytest.raises(DocumentNotFoundError, match="not found"):
        load_document(tmp_path / "nope.md")


def test_missing_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(DocumentNotFoundError):
        load_directory(tmp_path / "missing")


def test_directory_without_supported_documents_raises(tmp_path: Path) -> None:
    (tmp_path / "notes.pdf").write_bytes(b"%PDF")
    with pytest.raises(DocumentNotFoundError, match="No supported documents"):
        load_directory(tmp_path)


# --- chunking --------------------------------------------------------------

LONG_TEXT = " ".join(f"word{i}" for i in range(300))


def test_chunks_respect_size_and_word_boundaries() -> None:
    chunks = chunk_text(LONG_TEXT, chunk_size=100, overlap=20)
    words = set(LONG_TEXT.split())
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) <= 100
        assert all(token in words for token in chunk.split())


def test_chunks_overlap_and_cover_all_words_in_order() -> None:
    chunks = chunk_text(LONG_TEXT, chunk_size=100, overlap=20)
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        assert prev.split()[-1] in nxt.split()[:5]
    seen: list[str] = []
    for chunk in chunks:
        for token in chunk.split():
            if not seen or int(token[4:]) > int(seen[-1][4:]):
                seen.append(token)
    assert seen == LONG_TEXT.split()


def test_zero_overlap_produces_disjoint_chunks() -> None:
    chunks = chunk_text(LONG_TEXT, chunk_size=100, overlap=0)
    assert " ".join(chunks).split() == LONG_TEXT.split()


def test_chunking_is_deterministic_and_normalises_whitespace() -> None:
    text = "alpha\n\n beta\t gamma  delta"
    assert chunk_text(text, 50, 5) == ["alpha beta gamma delta"]
    assert chunk_text(LONG_TEXT, 80, 10) == chunk_text(LONG_TEXT, 80, 10)


def test_oversized_word_is_hard_split() -> None:
    chunks = chunk_text("x" * 25, chunk_size=10, overlap=2)
    assert all(len(c) <= 10 for c in chunks)
    assert "".join(chunks).count("x") >= 25


def test_blank_text_yields_no_chunks() -> None:
    assert chunk_text("  \n ", 10, 2) == []


def test_chunk_document_assigns_stable_unique_ids() -> None:
    doc = Document(source="a.md", text=LONG_TEXT)
    first = chunk_document(doc, 100, 20)
    second = chunk_document(doc, 100, 20)
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    assert len({c.chunk_id for c in first}) == len(first)
    assert [c.index for c in first] == list(range(len(first)))
    assert all(c.chunk_id.isalnum() for c in first)


def test_chunk_document_rejects_blank_document() -> None:
    with pytest.raises(IngestionError):
        chunk_document(Document(source="a.md", text="   "))


@pytest.mark.parametrize(
    ("size", "overlap"),
    [(0, 0), (-5, 0), (10, 10), (10, 11), (10, -1), (True, 0), (10.5, 0)],
)
def test_invalid_chunk_parameters(size: int, overlap: int) -> None:
    with pytest.raises(InvalidInputError):
        chunk_text("some text", chunk_size=size, overlap=overlap)
