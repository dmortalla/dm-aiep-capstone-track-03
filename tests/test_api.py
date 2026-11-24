"""C06 tests: FastAPI request validation, contracts, and sanitized failures."""

from collections.abc import Sequence
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import knowledge_rag.api as api_module
from knowledge_rag.api import TELEMETRY_DISABLED, create_app
from knowledge_rag.errors import ProviderError
from knowledge_rag.local import InMemorySearchIndex
from knowledge_rag.models import SearchHit
from knowledge_rag.service import SAMPLE_DOCUMENTS, build_service

REFUND_Q = "How many days do customers have to request a refund?"
CANARY = "canary-secret-c06-api-7d2"


def _client(env: dict[str, str] | None = None) -> TestClient:
    return TestClient(create_app(build_service(env or {})), raise_server_exceptions=False)


@pytest.fixture
def client() -> TestClient:
    c = _client()
    response = c.post("/api/v1/ingest/samples", json={"names": list(SAMPLE_DOCUMENTS)})
    assert response.status_code == 200
    return c


def test_health_and_readiness_offline() -> None:
    c = _client()
    assert c.get("/health").json() == {"status": "ok"}
    ready = c.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["mode"] == "offline" and ready.json()["evidence_label"] == "OFFLINE"


def test_status_reports_mode_samples_and_index() -> None:
    body = _client().get("/api/v1/status").json()
    assert body["mode"] == "offline" and body["ready"] is True
    assert body["samples"] == list(SAMPLE_DOCUMENTS) and body["indexed_chunks"] == 0


def test_grounded_question_with_citations(client: TestClient) -> None:
    body = client.post("/api/v1/ask", json={"question": REFUND_Q}).json()
    assert body["mode"] == "OFFLINE" and body["grounded"] is True and "30 days" in body["text"]
    assert body["citations"][0]["source"] == "refund_policy.md"


def test_agent_and_orchestration_endpoints(client: TestClient) -> None:
    agent = client.post("/api/v1/agent", json={"question": REFUND_Q}).json()
    assert agent["stop_reason"] == "final_answer" and agent["tool_calls"] == 1
    orch = client.post("/api/v1/orchestrate", json={"question": REFUND_Q}).json()
    assert orch["outcome"] == "verified_answer"
    assert [r["role"] for r in orch["roles"]] == ["retrieval", "verification"]


def test_evaluation_endpoint_is_offline_evidence(client: TestClient) -> None:
    body = client.get("/api/v1/evaluation").json()
    assert body["evidence_label"] == "OFFLINE" and body["total"] == 10 and body["passed"] == 8
    assert {r["name"] for r in body["rates"]} >= {"overall_pass_rate", "citation_integrity"}


def test_document_ingestion_endpoint(client: TestClient) -> None:
    body = client.post(
        "/api/v1/ingest/documents",
        json={"documents": [{"source": "faq.md", "text": "Support is open on weekdays."}]},
    ).json()
    assert body["ingested"] == ["faq.md"] and body["chunks"] == 1


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/v1/ask", {}),
        ("/api/v1/ask", {"question": ""}),
        ("/api/v1/ask", {"question": "   "}),
        ("/api/v1/ask", {"question": CANARY * 200}),
        ("/api/v1/ask", {"question": REFUND_Q, "top_k": 99}),
        ("/api/v1/ask", {"question": REFUND_Q, "top_k": True}),
        ("/api/v1/ask", {"question": REFUND_Q, "top_k": "3"}),
        ("/api/v1/ask", {"question": REFUND_Q, "mode": "live"}),
        ("/api/v1/agent", {"question": 42}),
        ("/api/v1/ingest/samples", {"names": []}),
        ("/api/v1/ingest/samples", {"names": ["x"] * 11}),
        ("/api/v1/ingest/documents", {"documents": [{"source": "a.md", "text": CANARY * 3000}]}),
        ("/api/v1/ingest/documents", {"documents": [{"source": "a.md"}]}),
    ],
)
def test_invalid_requests_are_422_without_echoing_input(path: str, payload: object) -> None:
    response = _client().post(path, json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_request"
    assert all(set(f) == {"loc", "type"} for f in body["error"]["fields"])
    assert CANARY not in response.text


def test_malformed_json_body_is_422() -> None:
    response = _client().post(
        "/api/v1/ask", content=b"{not json", headers={"content-type": "application/json"}
    )
    assert response.status_code == 422


def test_unknown_sample_is_400_invalid_input() -> None:
    response = _client().post("/api/v1/ingest/samples", json={"names": [CANARY]})
    assert response.status_code == 400 and response.json()["error"]["code"] == "invalid_input"
    assert CANARY not in response.text


def test_unknown_field_name_is_not_reflected() -> None:
    response = _client().post("/api/v1/ask", json={"question": REFUND_Q, CANARY: True})
    assert response.status_code == 422 and CANARY not in response.text


@pytest.mark.parametrize("endpoint", ["agent", "orchestrate"])
def test_unused_top_k_is_rejected(endpoint: str) -> None:
    response = _client().post(f"/api/v1/{endpoint}", json={"question": REFUND_Q, "top_k": 1})
    assert response.status_code == 422


def test_request_body_budget_applies_before_json_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_module, "MAX_REQUEST_BYTES", 32)
    response = _client().post("/api/v1/ask", content=b"[" * 33)
    assert response.status_code == 413 and response.json()["error"]["code"] == "request_too_large"


def test_live_mode_without_settings_is_503_and_names_only() -> None:
    c = _client({"KNOWLEDGE_RAG_MODE": "live", "AZURE_SEARCH_API_KEY": CANARY})
    ready = c.get("/ready")
    assert ready.status_code == 503 and ready.json()["ready"] is False
    assert "AZURE_OPENAI_API_KEY" in ready.json()["missing_settings"]
    ask = c.post("/api/v1/ask", json={"question": REFUND_Q})
    assert ask.status_code == 503 and ask.json()["error"]["code"] == "service_unavailable"
    assert CANARY not in ready.text and CANARY not in ask.text
    assert c.get("/api/v1/evaluation").status_code == 200  # offline evidence still available


class _SecretFailingIndex:
    def __init__(self, inner: InMemorySearchIndex) -> None:
        self.inner = inner

    def upsert(self, chunks: Sequence[Any], vectors: Sequence[Any]) -> None:
        self.inner.upsert(chunks, vectors)

    def search(self, vector: Sequence[float], top_k: int) -> list[SearchHit]:
        raise ProviderError(f"upstream said {CANARY}")


def test_provider_failure_is_502_sanitized() -> None:
    service = build_service({})
    service.ingest_samples(["refund_policy.md"])
    service.pipeline.index = _SecretFailingIndex(service.pipeline.index)  # type: ignore[union-attr]
    response = TestClient(create_app(service)).post("/api/v1/ask", json={"question": REFUND_Q})
    assert response.status_code == 502
    assert response.json()["error"] == {
        "code": "provider_unavailable", "message": "An upstream provider request failed."
    }
    assert CANARY not in response.text


class _BadCitationChat:
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        return "Customers have 30 days [9]."


def test_citation_failure_is_502_answer_rejected() -> None:
    service = build_service({})
    service.ingest_samples(["refund_policy.md"])
    service.pipeline.chat = _BadCitationChat()  # type: ignore[union-attr]
    response = TestClient(create_app(service)).post("/api/v1/ask", json={"question": REFUND_Q})
    assert response.status_code == 502 and response.json()["error"]["code"] == "answer_rejected"


def test_unexpected_failure_is_500_generic(monkeypatch: pytest.MonkeyPatch) -> None:
    service = build_service({})

    def explode(question: str, top_k: int | None = None) -> None:
        raise RuntimeError(f"internal detail {CANARY}")

    monkeypatch.setattr(service, "ask", explode)
    response = TestClient(create_app(service)).post(
        "/api/v1/ask", json={"question": REFUND_Q}
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert CANARY not in response.text


def test_fastapi_telemetry_is_explicitly_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    assert TELEMETRY_DISABLED == {
        "tracing": False, "metrics": False, "logs": False,
        "operation_spans": False, "auto_configure": False,
    }
    captured: dict[str, Any] = {}
    real = api_module.FastAPI

    def spy(**kwargs: object) -> FastAPI:
        captured.update(kwargs)
        return real(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    monkeypatch.setattr(api_module, "FastAPI", spy)
    create_app(build_service({}))
    assert captured["telemetry"] == TELEMETRY_DISABLED
