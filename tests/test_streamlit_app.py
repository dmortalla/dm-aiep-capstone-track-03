"""C06 tests: the Streamlit UI driven through the real FastAPI backend contract.

``ApiClient.from_env`` is patched to return a client whose transport is
FastAPI's ``TestClient`` over ``create_app(service)``. Every UI action
therefore crosses the real HTTP API in process, and the UI never touches the
service directly.
"""

import ast
import hashlib
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
import streamlit as st
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from test_byok import FIELDS as LIVE_VALUES
from test_byok import OPENAI_KEY, OTHER_FIELDS, SEARCH_KEY, FakeAzure, http_json

from knowledge_rag.api import create_app
from knowledge_rag.api_client import ApiClient, BackendError
from knowledge_rag.byok import AuthorizationError, LiveConnection, LiveLimits
from knowledge_rag.models import Document
from knowledge_rag.service import KnowledgeService, build_service

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
TIMEOUT = 30
PATCH = "knowledge_rag.api_client.ApiClient.from_env"


@pytest.fixture
def azure() -> FakeAzure:
    return FakeAzure()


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
    assert _metric(at, "Mode") == "Offline"
    assert _metric(at, "Ready") == "Yes"
    assert _metric(at, "Indexed chunks") == "0"
    # st.badge is stored as a Markdown element: ":orange-badge[<icon> <label>]".
    assert any(
        m.value.startswith(":orange-badge[") and "Offline deterministic evidence" in m.value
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
    assert _metric(at, "Mode") == "LIVE" and _metric(at, "Ready") == "No"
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


# -- UI-01 presentation ------------------------------------------------------------

TITLE = "Agentic Knowledge Intelligence System"
SUBTITLE = "AI Search Using Retrieval Augmented Generation on Microsoft Azure"
ATTRIBUTION = (
    "Developed from Techademy AI Engineering program requirements.",
    "Independent implementation, engineering enhancements, and deployment.",
)
ROOT = Path(APP).parent


def test_branding_is_exact_and_separate_from_evidence() -> None:
    at = _run(build_service({}))
    assert [t.value for t in at.title] == [TITLE]
    assert [s.value for s in at.subheader] == [SUBTITLE]
    captions = [c.value for c in at.caption]
    assert captions[0].startswith("FastAPI backend · Streamlit interface · API version ")
    assert captions[-1] == "  \n".join(ATTRIBUTION)
    assert "endorse" not in " ".join(captions).lower()
    assert len(at.divider) >= 1
    # The header context never claims live Azure AI execution.
    header = " ".join(m.value for m in at.markdown)
    assert "LIVE Azure evidence" not in header


BRAND_ASSETS = {
    "brand-header.png": "bdd3afff4bf1d944229f610c9fb2e308ce83cc6cde97d681cb7151fd9f97161b",
    "ad-astra-logo.png": "6cf855e6f7d2d5155c54475a03c487b3f138cf6c47acb93d2edb0dbcada9f638",
    "favicon.png": "6c3af6864a10a6f465dc9b106bfd6e6dbf157eeacb74049b394e102895467e87",
}
FOOTER_URLS = [
    "https://github.com/dmortalla",
    "https://www.linkedin.com/in/darrell-mortalla-77857012a",
    "https://dmortalla.dev",
]


def test_branding_assets_are_the_approved_local_copies() -> None:
    """The artwork is byte-identical to the approved Module 7/10 assets and stays local."""
    for name, digest in BRAND_ASSETS.items():
        assert hashlib.sha256((ROOT / "assets" / name).read_bytes()).hexdigest() == digest
    source = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert "module-07" not in source and "module-10" not in source
    assert not re.search(r"st\.image\(\s*[\"']https?:", source)


def test_branded_header_footer_and_favicon_render_from_any_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    icons: list[object] = []
    original = st.set_page_config

    def recording(**kwargs: object) -> None:
        icons.append(kwargs.get("page_icon"))
        original(**kwargs)

    monkeypatch.setattr(st, "set_page_config", recording)
    monkeypatch.chdir(tmp_path)
    at = _run(build_service({}))
    assert Path(str(icons[0])).parts[-2:] == ("assets", "favicon.png")
    # Header artwork first, then the footer logo: two local images in total.
    images = at.get("image")
    assert len(images) == 2
    markdown = [m.value for m in at.markdown]
    links = [url for value in markdown for url in re.findall(r"\]\((https://[^)]+)\)", value)]
    assert links == FOOTER_URLS
    assert "**Darrell Mortalla**  \n*Independent AI Engineering*" in markdown
    for label in ("GitHub", "LinkedIn", "Portfolio"):
        assert any(f"[{label}](" in value for value in markdown)
    # Title, subtitle and the academic attribution stay exact, attribution last.
    assert [t.value for t in at.title] == [TITLE]
    assert [s.value for s in at.subheader] == [SUBTITLE]
    assert at.caption[-1].value == "  \n".join(ATTRIBUTION)


def test_branding_is_identical_in_offline_and_live_modes(azure: FakeAzure) -> None:
    def chrome(at: AppTest) -> tuple[object, ...]:
        markdown = [m.value for m in at.markdown]
        return (
            [t.value for t in at.title],
            len(at.get("image")),
            [v for v in markdown if "](https://" in v or "Darrell Mortalla" in v],
            at.caption[-1].value,
        )

    offline = _run(build_service({}))
    service = _live_service(azure)
    with patch(PATCH, return_value=_client(service)):
        live = _live_app()
        live.run()
    assert not live.exception, live.exception
    assert chrome(live) == chrome(offline)


def test_backend_failure_still_shows_branding_and_attribution() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = ApiClient(httpx.Client(base_url="http://backend.invalid",
                                    transport=httpx.MockTransport(refuse)))
    with patch(PATCH, return_value=client):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
    links = [url for m in at.markdown for url in re.findall(r"\]\((https://[^)]+)\)", m.value)]
    assert links == FOOTER_URLS
    assert at.caption[-1].value == "  \n".join(ATTRIBUTION)


def test_navigation_keeps_all_five_sections() -> None:
    at = _run(build_service({}))
    control = at.get("button_group")[0]
    # AppTest reports option values; the icons are added by format_func for display only.
    assert list(control.options) == ["Knowledge", "Ask", "Agent", "Orchestration", "Evaluation"]
    assert at.session_state["section"] == "Knowledge"


def test_knowledge_defaults_and_primary_action_label() -> None:
    at = _run(build_service({}), "Knowledge")
    pills = at.get("button_group")[1]
    assert list(pills.value) == ["refund_policy.md", "security_handbook.md", "onboarding_guide.md"]
    button = at.form_submit_button[0]
    # Secondary style: a filled button in the active accent would put white text at ~2.6:1.
    assert button.label == "Ingest Selected Samples" and button.proto.type != "primary"


def test_evaluation_shows_known_failures_unminimized() -> None:
    at = _run(build_service({}), "Evaluation")
    values = {m.label: m.value for m in at.metric}
    assert {k: values[k] for k in ("Cases", "Passed", "Failed", "Errors", "Known limitations")} == {
        "Cases": "10", "Passed": "8", "Failed": "2", "Errors": "0", "Known limitations": "2"
    }
    cases = at.dataframe[1].value
    assert len(cases) == 10 and (cases["verdict"] != "pass").sum() == 2
    failures = cases.loc[cases["verdict"] == "fail"]
    assert list(failures["failure_kind"]) == ["known_limitation", "known_limitation"]
    assert [element.value for element in at.text] == [
        "c04-09-abbreviation-fragment\n"
        "Expected: rejected. Observed: verified_answer.\n"
        "C03-R2 unlisted abbreviation + capitalized continuation (false positive)",
        "c04-10-valid-paraphrase\n"
        "Expected: verified_answer. Observed: rejected.\n"
        "C03 extractive policy withholds paraphrases (conservative false negative)",
    ]


def test_agent_and_orchestration_presentation_preserves_results() -> None:
    agent = _run(_loaded(), "Agent", submit=True)
    assert _metric(agent, "Stop reason") == "final_answer" and _metric(agent, "Tool calls") == "1"
    assert list(agent.dataframe[1].value["source"]) == ["refund_policy.md"]
    orch = _run(_loaded(), "Orchestration", submit=True)
    assert _metric(orch, "Outcome") == "verified_answer"
    assert _metric(orch, "Verification") == "supported"
    assert list(orch.dataframe[1].value["source"]) == ["refund_policy.md"]


def test_app_uses_no_custom_html_scripts_or_credential_inputs() -> None:
    source = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    # LIVE-01 changed this UI-01 assertion: it used to ban 'type="password"' and
    # "api_key" anywhere in the source. LIVE-01 requires masked key inputs and an
    # openai_api_key field. Credential inputs are now checked at runtime instead:
    # none exist when BYOK is disabled (below), and exactly the two masked key
    # fields exist when it is enabled (test_live_panel_masks_only_the_two_keys).
    for forbidden in ("unsafe_allow_html", "st.html", "components", "<style", "<script",
                      "javascript", "st.secrets", "query_params", "cache_data"):
        assert forbidden not in source, forbidden
    # Only the secret-free client, public status and HMAC-keyed throttles are shared.
    assert source.count("@st.cache_resource") == 3
    cached = {
        node.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef)
        and any(ast.unparse(d) == "st.cache_resource" for d in node.decorator_list)
    }
    assert cached == {"get_client", "get_status_cache", "get_caller_throttles"}
    at = _run(build_service({}))
    assert not [t for t in at.text_input if t.proto.type == t.proto.PASSWORD]
    assert len(at.text_input) == 0  # the default Knowledge view has no text inputs at all
    calls = {
        node.func.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert not calls & {"html", "iframe", "file_uploader", "chat_input", "toggle"}
    # Streamlit serves in-page Material icons locally, but fetches Material favicons remotely.
    assert 'page_icon=":material/' not in source


# -- LIVE-01 BYOK presentation (controlled provider substitutes, never real Azure) -----

OFFLINE_MODE = "Offline Demo"
LIVE_MODE = "LIVE Azure AI"
SECRET_WIDGETS = {"live_search_query_key", "live_openai_api_key"}


def _live_service(azure: FakeAzure, limits: LiveLimits | None = None) -> KnowledgeService:
    service = build_service({"KNOWLEDGE_RAG_BYOK_ENABLED": "true"})
    service.live = azure.gateway(limits)
    service.ingest_samples(list(SAMPLE_NAMES))
    return service


SAMPLE_NAMES = ("refund_policy.md", "security_handbook.md", "onboarding_guide.md")


def _client(service: KnowledgeService) -> ApiClient:
    return ApiClient(TestClient(create_app(service), raise_server_exceptions=False))


def _live_app(section: str = "Ask") -> AppTest:
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["section"] = section
    at.session_state["execution_mode"] = LIVE_MODE
    return at


def _button(at: AppTest, label: str) -> object:
    return next(b for b in at.form_submit_button if b.label == label)


def _validate(at: AppTest, values: dict[str, str] | None = None, consent: bool = True) -> None:
    for name, value in (values or LIVE_VALUES).items():
        at.text_input(key=f"live_{name}").set_value(value)
    if consent:
        at.checkbox(key="live_consent").check()
        at.checkbox(key="live_cost_ack").check()
    _button(at, "Validate Connection").click().run()
    assert not at.exception, at.exception


def _rendered(at: AppTest) -> str:
    parts = [e.value for group in (at.text, at.markdown, at.caption, at.success, at.info,
                                    at.warning, at.error) for e in group]
    parts += [f"{m.label}={m.value}" for m in at.metric]
    parts += [d.value.to_string() for d in at.dataframe]
    return "\n".join(str(p) for p in parts)


def _revoked(service: KnowledgeService, handle: str, token: str) -> bool:
    try:
        service.live.authority.verify(handle, token, LiveConnection.from_fields(**LIVE_VALUES))
    except AuthorizationError:
        return True
    return False


def test_live_controls_absent_when_byok_disabled() -> None:
    at = _run(build_service({"KNOWLEDGE_RAG_PUBLIC_DEMO": "true"}))
    assert [list(g.options) for g in at.get("button_group")][0] == [
        "Knowledge", "Ask", "Agent", "Orchestration", "Evaluation"
    ]
    assert not any(b.label == "Validate Connection" for b in at.form_submit_button)
    assert not [t for t in at.text_input if t.proto.type == t.proto.PASSWORD]
    assert any("LIVE providers are disabled" in i.value for i in at.info)


def test_live_mode_selector_defaults_to_offline(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
    mode = at.get("button_group")[0]
    assert list(mode.options) == [OFFLINE_MODE, LIVE_MODE] and mode.value == OFFLINE_MODE
    assert not at.text_input and azure.requests == []


def test_live_panel_masks_only_the_two_keys(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app().run()
    masked = {t.key for t in at.text_input if t.proto.type == t.proto.PASSWORD}
    assert masked == SECRET_WIDGETS
    assert all(
        t.proto.autocomplete == "new-password" for t in at.text_input if t.key in SECRET_WIDGETS
    )
    run = _button(at, "Run")
    assert run.disabled  # no LIVE execution before a validated authorization


CONNECT_GUIDANCE = (
    "Complete all required configuration fields, enter your Azure credentials, and check "
    "both consent boxes before clicking Validate Connection."
)


def _in_order(node: object) -> Iterator[object]:
    yield node
    for child in getattr(node, "children", {}).values():
        yield from _in_order(child)


@pytest.mark.parametrize("section", ["Ask", "Agent", "Orchestration"])
def test_live_connection_guidance_and_click_only_submission(
    azure: FakeAzure, section: str,
) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app(section).run()
    assert not at.exception, at.exception
    shown = [
        (n.type, n.value if n.type in ("subheader", "caption", "info") else n.label)
        for n in _in_order(at.main)
        if n.type in ("subheader", "caption", "info", "text_input", "checkbox")
    ]
    start = shown.index(("subheader", "LIVE Azure AI connection"))
    kind, intro = shown[start + 1]
    assert kind == "caption" and intro.startswith("Use your own Azure AI Search index")
    assert "Validating again revokes the previous authorization." in intro
    assert shown[start + 2] == ("info", CONNECT_GUIDANCE)
    assert shown[start + 3] == ("text_input", "Azure AI Search endpoint")
    assert [i.proto.title for i in at.info if i.value == CONNECT_GUIDANCE] == ["How to connect"]
    forms = {n.proto.form.form_id: n.proto.form for n in _in_order(at.main) if n.type == "form"}
    # Enter in a connection or question field neither submits nor shows the form hint.
    assert forms["live_connection_form"].enter_to_submit is False
    assert forms[f"form_{section}"].enter_to_submit is False
    assert _button(at, "Validate Connection").label == "Validate Connection"
    masked = {t.key for t in at.text_input if t.proto.type == t.proto.PASSWORD}
    assert masked == SECRET_WIDGETS
    offline = _run(build_service({"KNOWLEDGE_RAG_PUBLIC_DEMO": "true"}))
    assert not [i for i in offline.info if i.value == CONNECT_GUIDANCE]


def test_consent_gate_blocks_any_provider_call(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app().run()
        _validate(at, consent=False)
    assert any(w.proto.title == "Consent required" for w in at.warning)
    assert azure.requests == [] and "live_auth" not in at.session_state


def test_validation_and_live_runs_are_labelled_and_never_show_keys(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app().run()
        _validate(at)
        assert _metric(at, "LIVE connection") == "Validated"
        assert _metric(at, "LIVE operations left") == "19"
        for section, check in [
            ("Ask", lambda a: any("30 days" in t.value for t in a.text)),
            ("Agent", lambda a: _metric(a, "Stop reason") == "final_answer"),
            ("Orchestration", lambda a: _metric(a, "Outcome") == "verified_answer"),
        ]:
            at.session_state["section"] = section
            at.run()
            _button(at, "Run").click().run()
            assert not at.exception and check(at), section
            assert any(m.value.startswith(":green-badge[") and "LIVE Azure evidence" in m.value
                       for m in at.markdown)
            assert any(t.value.startswith("Azure resources: contoso-search") for t in at.text)
            rendered = _rendered(at)
            assert SEARCH_KEY not in rendered and OPENAI_KEY not in rendered
            assert at.session_state["live_auth"]["token"] not in rendered
    assert _metric(at, "LIVE operations left") == "16"


def test_live_orchestration_retrieval_failure_shows_safe_diagnostic(azure: FakeAzure) -> None:
    leak = f"leak {SEARCH_KEY} {OPENAI_KEY} Authorization: Bearer canary-bearer"
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app("Orchestration").run()
        _validate(at)
        azure.override = lambda _s, _h, target: (
            http_json({"error": leak}, status=429) if "/docs/search" in target else None
        )
        _button(at, "Run").click().run()
    assert not at.exception, at.exception
    assert _metric(at, "Outcome") == "retrieval_failed"
    assert _metric(at, "Verification") == "skipped"
    assert any(w.proto.title == "Answer withheld" and w.value == "retrieval stopped: tool_error"
               for w in at.warning)
    assert any(t.value == "Retrieval failure: search_knowledge_base: throttled" for t in at.text)
    rendered = _rendered(at)
    for secret in (SEARCH_KEY, OPENAI_KEY, "Bearer", "leak"):
        assert secret not in rendered


def test_successful_orchestration_shows_no_retrieval_failure() -> None:
    at = _run(_loaded(), "Orchestration", submit=True)
    assert _metric(at, "Outcome") == "verified_answer"
    assert not any(t.value.startswith("Retrieval failure:") for t in at.text)


def test_configuration_change_invalidates_prior_authorization(azure: FakeAzure) -> None:
    service = _live_service(azure)
    with patch(PATCH, return_value=_client(service)):
        at = _live_app().run()
        _validate(at)
        old = dict(at.session_state["live_auth"])
        handle = at.session_state["live_handle"]
        azure.override = lambda _s, host, _t: (
            http_json({}, status=401) if "openai" in host else None
        )
        _validate(at, {**LIVE_VALUES, "openai_api_key": OPENAI_KEY + "-changed"}, consent=False)
    assert "live_auth" not in at.session_state  # the failed revalidation left nothing usable
    assert any("live_auth_failed" in t.value for t in at.text)
    assert _button(at, "Run").disabled
    assert _revoked(service, handle, old["token"])


def test_unconsented_reconfiguration_revokes_the_previous_grant(azure: FakeAzure) -> None:
    service = _live_service(azure)
    with patch(PATCH, return_value=_client(service)):
        at = _live_app().run()
        _validate(at)
        auth = dict(at.session_state["live_auth"])
        handle = at.session_state["live_handle"]
        before = len(azure.requests)
        at.checkbox(key="live_cost_ack").uncheck()
        _validate(at, {**LIVE_VALUES, "openai_api_key": OPENAI_KEY + "-changed"}, consent=False)
    assert len(azure.requests) == before and _button(at, "Run").disabled
    assert "live_connection" not in at.session_state
    assert _revoked(service, handle, auth["token"])


@pytest.mark.parametrize("action", ["live_clear", "live_end"])
def test_clear_and_end_revoke_server_side_and_drop_keys(azure: FakeAzure, action: str) -> None:
    service = _live_service(azure)
    with patch(PATCH, return_value=_client(service)):
        at = _live_app("Orchestration").run()
        _validate(at)
        token = at.session_state["live_auth"]["token"]
        handle = at.session_state["live_handle"]
        live_question = "What is the refund policy for a full refund?"
        at.text_input(key="question_Orchestration").set_value(live_question)
        _button(at, "Run").click().run()
        assert at.text_input(key="question_Orchestration").value == live_question
        requests_before = len(azure.requests)
        at.button(key=action).click().run()
    assert not at.exception
    state = at.session_state
    assert "live_auth" not in state and "live_connection" not in state
    # Cleared key widgets may be recreated by the rerun, but always empty.
    assert all((state[key] if key in state else "") == "" for key in SECRET_WIDGETS)
    assert len(azure.requests) == requests_before  # revocation makes no Azure call
    assert any("server-side authorization was revoked" in i.value for i in at.info)
    assert _revoked(service, handle, token)
    assert state["live_consent"] is False and state["live_cost_ack"] is False
    if action == "live_end":
        assert state["execution_mode"] == OFFLINE_MODE
        assert state["section"] == "Knowledge"
        assert _metric(at, "Indexed chunks") == "3"
        assert not at.text_input
        assert (state["live_search_endpoint"] if "live_search_endpoint" in state else "") == ""
        with patch(PATCH, return_value=_client(service)):
            at.get("button_group")[1].set_value("Orchestration").run()
        assert not at.exception, at.exception
        assert at.text_input(key="question_Orchestration").value == (
            "How many days do customers have to request a refund?"
        )
    else:
        assert state["execution_mode"] == LIVE_MODE and _button(at, "Run").disabled
        assert state["section"] == "Orchestration"
        assert at.text_input(key="question_Orchestration").value == live_question


def test_switching_to_offline_ends_the_live_context(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app().run()
        _validate(at)
        at.get("button_group")[0].set_value(OFFLINE_MODE).run()
    assert not at.exception
    assert "live_auth" not in at.session_state and "live_connection" not in at.session_state
    assert not [t for t in at.text_input if t.key and t.key.startswith("live_")]
    state = at.session_state
    assert state["section"] == "Knowledge"
    assert not at.text_input
    assert all((state[key] if key in state else "") == "" for key in SECRET_WIDGETS)


def test_expired_session_is_cleared_before_any_action(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app().run()
        _validate(at)
        auth = dict(at.session_state["live_auth"])
        at.session_state["live_auth"] = {**auth, "last_activity": auth["last_activity"] - 901}
        requests_before = len(azure.requests)
        at.run()
    assert "live_auth" not in at.session_state
    assert any("LIVE authorization expired." in i.value for i in at.info)
    assert len(azure.requests) == requests_before and _button(at, "Run").disabled


def test_unconfirmed_revocation_is_disclosed(azure: FakeAzure) -> None:
    client = _client(_live_service(azure))

    def unreachable(_handle: str) -> None:
        raise BackendError(None, "unreachable", "The backend API is unreachable.")

    with patch(PATCH, return_value=client):
        at = _live_app().run()
        _validate(at)
        with patch.object(client, "live_revoke", unreachable):
            at.button(key="live_clear").click().run()
    assert "live_auth" not in at.session_state
    assert any("could not be confirmed" in w.value for w in at.warning)


def test_two_browser_sessions_are_isolated(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure, LiveLimits(max_concurrent=8)))):
        first = _live_app().run()
        second = _live_app().run()
        _validate(first)
        _validate(second, OTHER_FIELDS)
        _button(second, "Run").click().run()
    assert first.session_state["live_handle"] != second.session_state["live_handle"]
    assert first.session_state["live_auth"]["token"] != second.session_state["live_auth"]["token"]
    assert first.session_state["live_connection"] == LIVE_VALUES
    assert second.session_state["live_connection"] == OTHER_FIELDS
    assert first.session_state["live_search_query_key"] == SEARCH_KEY
    assert second.session_state["live_search_query_key"] == OTHER_FIELDS["search_query_key"]
    assert SEARCH_KEY not in _rendered(second) and "fabrikam" in _rendered(second)
    assert "fabrikam" not in _rendered(first)


def test_live_failure_is_sanitized_with_no_offline_answer(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        at = _live_app().run()
        _validate(at)
        azure.override = lambda _s, _h, _t: http_json({"leak": SEARCH_KEY}, status=500)
        _button(at, "Run").click().run()
    assert at.error and any("live_upstream_error" in t.value for t in at.text)
    assert not any("30 days" in t.value for t in at.text)
    assert SEARCH_KEY not in _rendered(at)


def test_live_mode_keeps_evaluation_offline_and_knowledge_read_only(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_live_service(azure))):
        evaluation = _live_app("Evaluation").run()
        knowledge = _live_app("Knowledge").run()
    assert _metric(evaluation, "Cases") == "10" and _metric(evaluation, "Passed") == "8"
    assert any("Offline deterministic evidence" in m.value for m in evaluation.markdown)
    assert any(i.proto.title == "Read-only knowledge" for i in knowledge.info)
    assert not any(b.label == "Ingest Selected Samples" for b in knowledge.form_submit_button)
    assert azure.requests == []


def test_theme_uses_the_approved_palette_without_external_fonts() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    theme = config["theme"]
    assert theme["base"] == "dark"
    # C07: the Module 10 DM AI Engineering palette and its footer link accent.
    assert {
        k: theme[k]
        for k in ("backgroundColor", "secondaryBackgroundColor", "primaryColor", "linkColor",
                  "textColor", "borderColor", "greenColor", "dataframeHeaderBackgroundColor")
    } == {
        "backgroundColor": "#0E1117", "secondaryBackgroundColor": "#292D37",
        "primaryColor": "#FF4B4B", "linkColor": "#33CCFF", "textColor": "#FAFAFA",
        "borderColor": "#303640", "greenColor": "#6EE7B7",
        "dataframeHeaderBackgroundColor": "#1565A8",
    }
    # Only the bundled font: no remote font face or URL.
    assert theme["font"] == "sans-serif" and "fontFaces" not in theme
    assert "http" not in str(theme)
    assert theme["redColor"] != theme["yellowColor"]
    # D1 security settings are untouched by the theme.
    assert config["server"]["enableStaticServing"] is False
    assert config["server"]["enableAgentApi"] is False
    assert config["client"]["toolbarMode"] == "viewer"


# -- Step 53: public dual-mode disclosure and per-caller limits ----------------------------

CALLER = "knowledge_rag.byok.caller_network"


def _public_live_service(azure: FakeAzure) -> KnowledgeService:
    """The hosted configuration: OFFLINE public demo with BYOK enabled."""
    service = build_service(
        {"KNOWLEDGE_RAG_PUBLIC_DEMO": "true", "KNOWLEDGE_RAG_BYOK_ENABLED": "true"}
    )
    service.live = azure.gateway(LiveLimits())
    return service


def test_live_disclosure_states_billing_custody_revocation_and_limits(azure: FakeAzure) -> None:
    with patch(PATCH, return_value=_client(_public_live_service(azure))):
        at = _live_app().run()
    assert not at.exception, at.exception
    intro = next(c.value for c in at.caption if c.value.startswith("Use your own Azure AI"))
    for phrase in (
        "Your keys authorize calls to those resources",
        "the Azure account that owns them is charged",
        "held temporarily in this session's server-side memory",
        "masked in the form",
        "Clear Credentials and End LIVE Session clear the keys from this session",
        "request revocation of its app authorization",
        "if revocation could not be confirmed",
        "End LIVE Session returns you to OFFLINE",
        "A request already running may still finish",
        "Erasure of memory cannot be guaranteed",
    ):
        assert phrase in intro, phrase
    assert "never" not in intro  # no stronger guarantees
    labels = [c.label for c in at.checkbox]
    assert labels == [
        "I authorize this app to call my Azure resources with the keys above.",
        "I understand the Azure account that owns these resources is charged for these "
        "calls, including validation.",
    ]
    assert not any(c.value for c in at.checkbox) and _button(at, "Run").disabled


def test_hosted_configuration_keeps_full_live_and_offline_workflows(azure: FakeAzure) -> None:
    service = _public_live_service(azure)
    with patch(PATCH, return_value=_client(service)), patch(CALLER, return_value="198.51.100.7"):
        at = _live_app().run()
        _validate(at)
        assert _metric(at, "LIVE connection") == "Validated"
        for section, check in [
            ("Ask", lambda a: any("30 days" in t.value for t in a.text)),
            ("Agent", lambda a: _metric(a, "Stop reason") == "final_answer"),
            ("Orchestration", lambda a: _metric(a, "Outcome") == "verified_answer"),
        ]:
            at.session_state["section"] = section
            at.run()
            _button(at, "Run").click().run()
            assert not at.exception and check(at), section
            assert not at.warning, section
        assert list(at.dataframe[1].value["source"]) == ["refund_policy.md"]
        at.button(key="live_end").click().run()
        assert at.session_state["execution_mode"] == OFFLINE_MODE
        offline = _run(service, "Ask", submit=True)
    assert any("30 days" in t.value for t in offline.text)
    assert _metric(at, "Indexed chunks") == "3"


def test_per_caller_live_budget_spans_sessions_and_spares_other_callers(
    azure: FakeAzure,
) -> None:
    who = {"network": "198.51.100.7"}
    service = _public_live_service(azure)
    with (
        patch(PATCH, return_value=_client(service)),
        patch(CALLER, side_effect=lambda _values: who["network"]),
    ):
        first = _live_app().run()
        _validate(first)  # 1 LIVE operation
        for _ in range(9):  # 10 in total: the per-caller minute budget
            _button(first, "Run").click().run()
            assert not first.exception and not first.warning
        requests_before = len(azure.requests)
        # A fresh browser session (new session ID) from the same network is still limited.
        second = _live_app().run()
        _validate(second)
        assert "live_auth" not in second.session_state
        assert any("Too many requests from your network address" in w.value
                   for w in second.warning)
        assert len(azure.requests) == requests_before  # refused before any provider call
        first.button(key="live_clear").click().run()
        assert "live_auth" not in first.session_state
        assert "live_connection" not in first.session_state
        assert any("authorization was revoked" in info.value for info in first.info)
        first.button(key="live_end").click().run()
        assert first.session_state["execution_mode"] == OFFLINE_MODE
        # OFFLINE actions from that network keep their separate, larger budget.
        offline = _run(service, "Ask", submit=True)
        assert any("30 days" in t.value for t in offline.text)
        # Another network is unaffected.
        who["network"] = "203.0.113.9"
        third = _live_app().run()
        _validate(third)
        assert _metric(third, "LIVE connection") == "Validated"
    rendered = _rendered(second) + _rendered(third)
    assert "198.51.100" not in rendered and "203.0.113" not in rendered


def test_per_caller_action_budget_spans_sessions() -> None:
    service = build_service({"KNOWLEDGE_RAG_PUBLIC_DEMO": "true"})
    client = _client(service)
    with (
        patch(PATCH, return_value=client),
        patch(CALLER, return_value="198.51.100.7"),
        patch.object(client, "ask", wraps=client.ask) as ask,
    ):
        sessions = []
        for _ in range(4):  # 4 sessions x 10 actions = the 40-action caller budget
            at = AppTest.from_file(APP, default_timeout=TIMEOUT)
            at.session_state["section"] = "Ask"
            at.run()
            for _ in range(10):
                at.form_submit_button[0].click().run()
            sessions.append(at)
        assert ask.call_count == 40
        extra = AppTest.from_file(APP, default_timeout=TIMEOUT)
        extra.session_state["section"] = "Ask"
        extra.run()
        extra.form_submit_button[0].click().run()
    assert not extra.exception and ask.call_count == 40
    assert any("Too many requests from your network address" in w.value for w in extra.warning)


def test_caller_identity_comes_only_from_ingress_forwarded_for() -> None:
    source = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert 'caller_network(st.context.headers.get_all("X-Forwarded-For"))' in source
    for untrusted in ("ip_address", "X-Real-IP", "remote_ip", "session_id"):
        assert untrusted not in source, untrusted


def test_new_public_sessions_share_status_reads() -> None:
    client = _client(build_service({"KNOWLEDGE_RAG_PUBLIC_DEMO": "true"}))
    with (
        patch(PATCH, return_value=client),
        patch.object(client, "status", wraps=client.status) as status,
    ):
        for _ in range(3):
            at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
            assert not at.exception and _metric(at, "Ready") == "Yes"
        assert status.call_count == 1
