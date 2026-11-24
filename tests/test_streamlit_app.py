"""C06 tests: the Streamlit UI driven through the real FastAPI backend contract.

``ApiClient.from_env`` is patched to return a client whose transport is
FastAPI's ``TestClient`` over ``create_app(service)``. Every UI action
therefore crosses the real HTTP API in process, and the UI never touches the
service directly.
"""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
import streamlit as st
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from knowledge_rag.api import create_app
from knowledge_rag.api_client import ApiClient
from knowledge_rag.models import Document
from knowledge_rag.service import KnowledgeService, build_service

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
TIMEOUT = 30


@pytest.fixture(autouse=True)
def clear_caches() -> Iterator[None]:
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def _run(service: KnowledgeService, section: str | None = None, submit: bool = False) -> AppTest:
    client = ApiClient(TestClient(create_app(service), raise_server_exceptions=False))
    with patch("knowledge_rag.api_client.ApiClient.from_env", return_value=client):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT)
        if section is not None:
            at.session_state["section"] = section
        at.run()
        if submit:
            at.form_submit_button[0].click().run()
    assert not at.exception, at.exception
    return at


def _metric(at: AppTest, label: str) -> str:
    return next(m.value for m in at.metric if m.label == label)


def test_initial_render_shows_offline_mode_and_readiness() -> None:
    at = _run(build_service({}))
    assert _metric(at, "Mode") == "OFFLINE"
    assert _metric(at, "Ready") == "yes"
    assert _metric(at, "Indexed chunks") == "0"
    # st.badge is stored as a Markdown element: ":orange-badge[<icon> <label>]".
    assert any(
        m.value.startswith(":orange-badge[") and "OFFLINE deterministic evidence" in m.value
        for m in at.markdown
    )


def test_sample_ingestion_through_backend() -> None:
    service = build_service({})
    at = _run(service, "Knowledge", submit=True)
    assert at.success and "Indexed" in at.success[0].value
    assert service.status().indexed_chunks and service.status().indexed_chunks > 0


def _loaded() -> KnowledgeService:
    service = build_service({})
    service.ingest_samples(["refund_policy.md", "security_handbook.md"])
    return service


def test_ask_shows_answer_and_citations() -> None:
    at = _run(_loaded(), "Ask", submit=True)
    assert any("30 days" in t.value for t in at.text)
    table = at.dataframe[0].value
    assert list(table["source"]) == ["refund_policy.md"]


def test_agent_section_shows_bounded_run() -> None:
    at = _run(_loaded(), "Agent", submit=True)
    assert _metric(at, "Stop reason") == "final_answer"
    assert _metric(at, "Tool calls") == "1"


def test_orchestration_section_shows_roles_and_outcome() -> None:
    at = _run(_loaded(), "Orchestration", submit=True)
    assert _metric(at, "Outcome") == "verified_answer"
    roles = at.dataframe[0].value
    assert list(roles["role"]) == ["retrieval", "verification"]


def test_evaluation_section_shows_offline_metrics() -> None:
    at = _run(build_service({}), "Evaluation")
    assert _metric(at, "Cases") == "10"
    assert _metric(at, "Passed") == "8"
    assert _metric(at, "Known limitations") == "2"
    rates = at.dataframe[0].value
    assert "overall_pass_rate" in list(rates["metric"])


def test_live_not_ready_is_shown_and_actions_fail_closed() -> None:
    at = _run(build_service({"KNOWLEDGE_RAG_MODE": "live"}), "Ask", submit=True)
    assert _metric(at, "Mode") == "LIVE" and _metric(at, "Ready") == "no"
    assert at.warning  # not-ready notice in the sidebar
    assert at.error and any("service_unavailable" in e.value for e in at.text)
    assert not at.dataframe and len(at.text) == 2  # readiness detail and error, no answer


def test_unreachable_backend_shows_error_and_stops() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    transport = httpx.MockTransport(refuse)
    client = ApiClient(httpx.Client(base_url="http://backend.invalid", transport=transport))
    with patch("knowledge_rag.api_client.ApiClient.from_env", return_value=client):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
    assert not at.exception
    assert at.error and any("unreachable" in e.value for e in at.text)
    assert not at.metric


def test_untrusted_document_text_is_rendered_as_plain_text() -> None:
    service = build_service({})
    service.ingest_documents(
        [Document("note.md", "Refund requests use [this link](https://evil.example) **now**.")]
    )
    at = _run(service, "Ask", submit=False)
    at.text_input[0].set_value("refund requests link").run()
    with patch(
        "knowledge_rag.api_client.ApiClient.from_env",
        return_value=ApiClient(TestClient(create_app(service))),
    ):
        at.form_submit_button[0].click().run()
    assert not at.exception
    assert any("evil.example" in t.value for t in at.text)
    assert not any("evil.example" in m.value for m in at.markdown)


def test_orchestration_source_names_are_plain_text() -> None:
    service = build_service({})
    hostile_source = "![badge](https://example.invalid/pixel)"
    policy = "Customers may request a full refund within 30 days of purchase."
    service.ingest_documents([Document(hostile_source, policy)])
    at = _run(service, "Orchestration", submit=True)
    assert not at.exception
    assert any(hostile_source in e.value for e in at.text)
    assert not any(hostile_source in e.value for e in at.markdown)
