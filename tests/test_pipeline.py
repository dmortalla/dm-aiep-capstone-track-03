from collections.abc import Sequence

import pytest
from conftest import SpyChat

from knowledge_rag import (
    NO_ANSWER_TEXT,
    CitationError,
    Document,
    InvalidInputError,
    PipelineConfig,
    ProviderError,
    RagPipeline,
)
from knowledge_rag.local import HashingEmbeddingProvider, InMemorySearchIndex
from knowledge_rag.models import Chunk, SearchHit
from knowledge_rag.pipeline import MAX_TOP_K, SYSTEM_PROMPT

REFUND_Q = "How many days do customers have to request a refund?"

# --- retrieval -------------------------------------------------------------


def test_retrieval_ranks_the_relevant_document_first(pipeline: RagPipeline) -> None:
    hits = pipeline.retrieve(REFUND_Q)
    assert hits[0].chunk.source == "refund_policy.md"
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_retrieval_finds_document_in_subdirectory(pipeline: RagPipeline) -> None:
    hits = pipeline.retrieve("How long must passwords be?")
    assert hits[0].chunk.source == "security/handbook.txt"


def test_retrieval_respects_top_k(pipeline: RagPipeline) -> None:
    assert len(pipeline.retrieve("refund laptops onboarding", top_k=1)) == 1


def test_retrieval_filters_hits_below_min_score(pipeline: RagPipeline) -> None:
    assert pipeline.retrieve("What is the capital of France?") == []


# --- answers and citations -------------------------------------------------


def test_answer_is_grounded_and_cites_retrieved_source(
    pipeline: RagPipeline, chat: SpyChat
) -> None:
    answer = pipeline.answer(REFUND_Q)
    assert answer.grounded is True
    assert "30 days" in answer.text
    assert [c.marker for c in answer.citations] == [1]
    assert answer.citations[0].source == "refund_policy.md"
    system, prompt = chat.calls[0]
    assert system == SYSTEM_PROMPT
    assert "[1] source=refund_policy.md" in prompt
    assert prompt.endswith(f"Question: {REFUND_Q}")


def test_multiple_citations_are_deduplicated_in_order(pipeline: RagPipeline) -> None:
    pipeline.chat = SpyChat("Refunds take 30 days [2], see also [1] and [2].")
    answer = pipeline.answer(REFUND_Q)
    assert [c.marker for c in answer.citations] == [2, 1]
    hits = pipeline.retrieve(REFUND_Q)
    assert answer.citations[0].chunk_id == hits[1].chunk.chunk_id


def test_answer_without_citations_is_rejected(pipeline: RagPipeline) -> None:
    pipeline.chat = SpyChat("Customers have 30 days.")
    with pytest.raises(CitationError, match="does not cite"):
        pipeline.answer(REFUND_Q)


def test_answer_citing_unknown_source_is_rejected(pipeline: RagPipeline) -> None:
    pipeline.chat = SpyChat("Customers have 30 days [9].")
    with pytest.raises(CitationError, match="unknown source"):
        pipeline.answer(REFUND_Q)


def test_model_no_answer_reply_is_ungrounded(pipeline: RagPipeline) -> None:
    pipeline.chat = SpyChat(NO_ANSWER_TEXT)
    answer = pipeline.answer(REFUND_Q)
    assert answer.grounded is False
    assert answer.citations == ()


def test_prompt_context_is_bounded(chat: SpyChat) -> None:
    cfg = PipelineConfig(chunk_size=200, chunk_overlap=40, top_k=5, max_context_chars=250)
    rag = RagPipeline(HashingEmbeddingProvider(), InMemorySearchIndex(), chat, cfg)
    rag.ingest([Document(source=f"d{i}.md", text=f"refund rule number {i} " * 8) for i in range(5)])
    rag.answer("refund rule")
    prompt = chat.calls[0][1]
    assert prompt.count("source=") == 1


def test_answer_skips_oversized_hit_and_cites_only_prompt_context(
    chat: SpyChat, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = PipelineConfig(chunk_size=10, chunk_overlap=0, max_context_chars=10)
    index = InMemorySearchIndex()
    oversized = SearchHit(Chunk("oversized", "big.md", 0, "too much text"), 1.0)
    fitting = SearchHit(Chunk("fitting", "small.md", 0, "short text"), 0.9)
    monkeypatch.setattr(index, "search", lambda _vector, _top_k: [oversized, fitting])
    rag = RagPipeline(HashingEmbeddingProvider(), index, chat, cfg)
    assert [citation.chunk_id for citation in rag.answer("question").citations] == ["fitting"]
    assert "too much text" not in chat.calls[0][1]
    rag.chat = SpyChat("Answer [2].")
    with pytest.raises(CitationError, match="unknown source"):
        rag.answer("question")


def test_extractive_chat_treats_document_markers_as_text(chat: SpyChat) -> None:
    rag = RagPipeline(HashingEmbeddingProvider(), InMemorySearchIndex(), chat)
    rag.ingest([Document("rules.md", "Refund rules appear in table [9].")])
    answer = rag.answer("refund rules")
    assert "table (9)" in answer.text
    assert [c.marker for c in answer.citations] == [1]


# --- missing documents at query time ---------------------------------------


def test_unrelated_question_returns_not_found_without_calling_chat(
    pipeline: RagPipeline, chat: SpyChat
) -> None:
    answer = pipeline.answer("What is the capital of France?")
    assert answer.text == NO_ANSWER_TEXT
    assert answer.grounded is False
    assert answer.citations == ()
    assert chat.calls == []


def test_empty_index_returns_not_found(config: PipelineConfig, chat: SpyChat) -> None:
    rag = RagPipeline(HashingEmbeddingProvider(), InMemorySearchIndex(), chat, config)
    answer = rag.answer(REFUND_Q)
    assert answer.grounded is False
    assert chat.calls == []


# --- provider failures -----------------------------------------------------


class FailingEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise ConnectionError("embedding endpoint unreachable")


class ShortEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0]] * (len(texts) - 1)


class NaNEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float("nan")] for _ in texts]


class BooleanEmbedder:
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[True] for _ in texts]


class FailingIndex(InMemorySearchIndex):
    def search(self, vector: Sequence[float], top_k: int) -> list[SearchHit]:
        raise TimeoutError("search timed out")


class FailingUpsertIndex(InMemorySearchIndex):
    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        raise OSError("disk full")


class FailingChat:
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise RuntimeError("model overloaded")


DOCS = [Document(source="a.md", text="Customers may request a refund within 30 days.")]


def test_embedding_failure_is_wrapped_with_cause(config: PipelineConfig) -> None:
    rag = RagPipeline(FailingEmbedder(), InMemorySearchIndex(), SpyChat(), config)
    with pytest.raises(ProviderError, match="Embedding failed") as info:
        rag.ingest(DOCS)
    assert isinstance(info.value.__cause__, ConnectionError)


@pytest.mark.parametrize("embedder", [ShortEmbedder(), NaNEmbedder(), BooleanEmbedder()])
def test_malformed_embeddings_are_rejected(embedder: object, config: PipelineConfig) -> None:
    rag = RagPipeline(embedder, InMemorySearchIndex(), SpyChat(), config)  # type: ignore[arg-type]
    with pytest.raises(ProviderError):
        rag.ingest(DOCS)


def test_upsert_failure_is_wrapped(config: PipelineConfig) -> None:
    rag = RagPipeline(HashingEmbeddingProvider(), FailingUpsertIndex(), SpyChat(), config)
    with pytest.raises(ProviderError, match="Index upsert failed"):
        rag.ingest(DOCS)


def test_search_failure_is_wrapped(config: PipelineConfig) -> None:
    rag = RagPipeline(HashingEmbeddingProvider(), FailingIndex(), SpyChat(), config)
    with pytest.raises(ProviderError, match="Search failed"):
        rag.answer(REFUND_Q)


@pytest.mark.parametrize("score", [float("nan"), float("inf"), True, "0.8"])
def test_retrieval_rejects_invalid_provider_scores(
    pipeline: RagPipeline, monkeypatch: pytest.MonkeyPatch, score: float
) -> None:
    hit = SearchHit(Chunk("key", "document.md", 0, "refund details"), score)
    monkeypatch.setattr(pipeline.index, "search", lambda _vector, _top_k: [hit])
    with pytest.raises(ProviderError, match="malformed"):
        pipeline.retrieve(REFUND_Q)


def test_local_index_rejects_mixed_dimensions_before_writing() -> None:
    index = InMemorySearchIndex()
    first = Chunk("first", "a.md", 0, "first")
    second = Chunk("second", "a.md", 1, "second")
    with pytest.raises(InvalidInputError, match="dimensions"):
        index.upsert([first, second], [[1.0], [1.0, 0.0]])
    assert len(index) == 0
    index.upsert([first, second], [[1.0, 0.0], [0.0, 1.0]])
    assert len(index) == 2


def test_chat_failure_is_wrapped(config: PipelineConfig) -> None:
    rag = RagPipeline(HashingEmbeddingProvider(), InMemorySearchIndex(), FailingChat(), config)
    rag.ingest(DOCS)
    with pytest.raises(ProviderError, match="Chat completion failed") as info:
        rag.answer(REFUND_Q)
    assert isinstance(info.value.__cause__, RuntimeError)


@pytest.mark.parametrize("reply", ["", "   "])
def test_empty_chat_completion_is_rejected(pipeline: RagPipeline, reply: str) -> None:
    pipeline.chat = SpyChat(reply)
    with pytest.raises(ProviderError, match="no text"):
        pipeline.answer(REFUND_Q)


# --- invalid inputs --------------------------------------------------------


@pytest.mark.parametrize("question", ["", "   \n", None, 42, "x" * 2001])
def test_invalid_questions_are_rejected(pipeline: RagPipeline, question: object) -> None:
    with pytest.raises(InvalidInputError):
        pipeline.answer(question)  # type: ignore[arg-type]


@pytest.mark.parametrize("top_k", [0, -1, MAX_TOP_K + 1, True, "3", 2.0])
def test_invalid_top_k_is_rejected(pipeline: RagPipeline, top_k: object) -> None:
    with pytest.raises(InvalidInputError):
        pipeline.answer(REFUND_Q, top_k=top_k)  # type: ignore[arg-type]


@pytest.mark.parametrize("documents", [[], (), 42, Document(source="a", text="b")])
def test_ingest_rejects_empty_or_non_sequence(pipeline: RagPipeline, documents: object) -> None:
    with pytest.raises(InvalidInputError):
        pipeline.ingest(documents)  # type: ignore[arg-type]


def test_ingest_rejects_non_document_items(pipeline: RagPipeline) -> None:
    with pytest.raises(InvalidInputError):
        pipeline.ingest(["plain string"])  # type: ignore[list-item]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"chunk_size": 0},
        {"chunk_overlap": 800},
        {"top_k": 0},
        {"top_k": MAX_TOP_K + 1},
        {"min_score": float("nan")},
        {"min_score": "high"},
        {"max_context_chars": 100},
        {"embed_batch_size": 0},
    ],
)
def test_invalid_pipeline_config_is_rejected(kwargs: dict[str, object]) -> None:
    with pytest.raises(InvalidInputError):
        PipelineConfig(**kwargs)  # type: ignore[arg-type]
