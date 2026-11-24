"""C06 tests: the authoritative application service (no HTTP)."""

import pytest

from knowledge_rag import InvalidInputError
from knowledge_rag.config import REQUIRED_ENV_VARS
from knowledge_rag.local import InMemorySearchIndex
from knowledge_rag.models import Document
from knowledge_rag.pipeline import NO_ANSWER_TEXT
from knowledge_rag.service import (
    MAX_DOCUMENT_CHARS,
    SAMPLE_DOCUMENTS,
    ExecutionMode,
    ServiceUnavailableError,
    build_service,
)

REFUND_Q = "How many days do customers have to request a refund?"
CANARY = "canary-secret-c06-55e1"


def _live_env(**overrides: str) -> dict[str, str]:
    env = {
        "KNOWLEDGE_RAG_MODE": "live",
        "AZURE_SEARCH_ENDPOINT": "https://example-search.search.windows.net",
        "AZURE_SEARCH_API_KEY": CANARY,
        "AZURE_SEARCH_INDEX": "example-index",
        "AZURE_OPENAI_ENDPOINT": "https://example-0000-resource.cognitiveservices.azure.com",
        "AZURE_OPENAI_API_KEY": CANARY,
        "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": "text-embedding-3-small",
        "AZURE_OPENAI_CHAT_DEPLOYMENT": "gpt-4.1-nano",
    }
    env.update(overrides)
    return env


@pytest.fixture
def offline():  # noqa: ANN201 - fixture returns the service
    service = build_service({})
    service.ingest_samples(list(SAMPLE_DOCUMENTS))
    return service


def test_offline_is_the_explicit_default_and_ready() -> None:
    service = build_service({})
    status = service.status()
    assert (status.mode, status.ready, status.evidence_label) == (
        ExecutionMode.OFFLINE, True, "OFFLINE"
    )
    assert status.indexed_chunks == 0
    assert status.samples == tuple(SAMPLE_DOCUMENTS)
    assert build_service({"KNOWLEDGE_RAG_MODE": " Offline "}).status().ready is True


def test_sample_ingestion_is_bounded_and_idempotent() -> None:
    service = build_service({})
    first = service.ingest_samples(["refund_policy.md"])
    assert first >= 1 and service.status().indexed_chunks == first
    service.ingest_samples(["refund_policy.md"])
    assert service.status().indexed_chunks == first


@pytest.mark.parametrize(
    "names", [[], ["missing.md"], ["refund_policy.md"] * 2, "refund_policy.md"]
)
def test_invalid_sample_requests_are_rejected(names: object) -> None:
    with pytest.raises(InvalidInputError):
        build_service({}).ingest_samples(names)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "documents",
    [
        [],
        [Document(f"d{i}.md", "text") for i in range(11)],
        [Document("a.md", "x"), Document("a.md", "y")],
        [Document("a.md", "x" * (MAX_DOCUMENT_CHARS + 1))],
        [Document("s" * 101, "text")],
        [Document("a.md", "   ")],
    ],
)
def test_document_ingestion_bounds(documents: list[Document]) -> None:
    with pytest.raises(InvalidInputError):
        build_service({}).ingest_documents(documents)


def test_ask_returns_cited_offline_answer(offline) -> None:  # noqa: ANN001
    answer = offline.ask(REFUND_Q)
    assert answer.mode == "OFFLINE" and answer.grounded is True
    assert "30 days" in answer.text
    assert [c.source for c in answer.citations] == ["refund_policy.md"]


def test_ask_without_evidence_is_an_explicit_non_answer(offline) -> None:  # noqa: ANN001
    answer = offline.ask("What is the capital of France?")
    assert answer.text == NO_ANSWER_TEXT and answer.grounded is False and not answer.citations


def test_agent_run_is_bounded_and_sanitized(offline) -> None:  # noqa: ANN001
    run = offline.run_agent(REFUND_Q)
    assert run.completed and run.stop_reason == "final_answer" and run.tool_calls == 1
    assert [(s.kind, s.tool) for s in run.steps] == [
        ("tool", "answer_with_citations"), ("final", "")
    ]
    assert run.answer is not None and run.answer.citations[0].source == "refund_policy.md"


def test_orchestration_outcomes(offline) -> None:  # noqa: ANN001
    verified = offline.orchestrate(REFUND_Q)
    assert verified.outcome == "verified_answer" and verified.verification_outcome == "supported"
    assert [r.role for r in verified.roles] == ["retrieval", "verification"]
    assert "refund_policy.md" in verified.evidence_sources
    no_answer = offline.orchestrate("What is the capital of France?")
    assert no_answer.outcome == "no_answer"


def test_evaluation_is_offline_evidence_and_cached(offline) -> None:  # noqa: ANN001
    report = offline.evaluation()
    assert report.evidence_label == "OFFLINE"
    assert (report.total, report.passed, report.failed, report.errors) == (10, 8, 2, 0)
    assert report.known_limitation_failures == 2 and report.unexpected_failures == 0
    assert offline.evaluation() is report


def test_live_mode_with_missing_settings_fails_closed_without_fallback() -> None:
    service = build_service({"KNOWLEDGE_RAG_MODE": "live"})
    status = service.status()
    assert status.mode is ExecutionMode.LIVE and status.ready is False
    assert status.evidence_label == "LIVE"
    assert set(status.missing_settings) == set(REQUIRED_ENV_VARS)
    for call in (
        lambda: service.ask(REFUND_Q),
        lambda: service.run_agent(REFUND_Q),
        lambda: service.orchestrate(REFUND_Q),
        lambda: service.ingest_samples(["refund_policy.md"]),
    ):
        with pytest.raises(ServiceUnavailableError):
            call()


def test_partial_live_settings_report_only_names() -> None:
    env = _live_env()
    del env["AZURE_OPENAI_API_KEY"]
    status = build_service(env).status()
    assert status.missing_settings == ("AZURE_OPENAI_API_KEY",)
    assert CANARY not in repr(status)


def test_live_mode_with_insecure_endpoint_is_not_ready() -> None:
    status = build_service(_live_env(AZURE_OPENAI_ENDPOINT="http://plain.example")).status()
    assert status.ready is False and "https" in status.detail
    assert CANARY not in repr(status)


@pytest.mark.parametrize("mode", ["", "LIVEE", "azure", "true"])
def test_unknown_mode_is_not_ready_rather_than_guessed(mode: str) -> None:
    status = build_service({"KNOWLEDGE_RAG_MODE": mode}).status()
    assert status.ready is False and "KNOWLEDGE_RAG_MODE" in status.detail


def test_valid_live_settings_build_azure_pipeline_without_network() -> None:
    service = build_service(_live_env())
    status = service.status()
    assert status.mode is ExecutionMode.LIVE and status.ready is True
    assert status.indexed_chunks is None
    assert not isinstance(service.pipeline.index, InMemorySearchIndex)  # type: ignore[union-attr]
    assert CANARY not in repr(status) and CANARY not in repr(service)
