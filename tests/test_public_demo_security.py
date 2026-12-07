"""D1 tests: the anonymous public demonstration's server-side boundaries.

These tests assume an attacker calls the backend directly, so every boundary is
checked at the service or HTTP layer rather than through hidden UI controls.
"""

import base64
import json
import re
import shutil
import socket
import subprocess
import tomllib
import urllib.request
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest
import streamlit as st
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import knowledge_rag.api as api_module
from knowledge_rag.api import RateLimiter, create_app
from knowledge_rag.api_client import ApiClient
from knowledge_rag.models import Document
from knowledge_rag.service import (
    SAMPLE_DOCUMENTS,
    ExecutionMode,
    OperationNotPermittedError,
    ServiceUnavailableError,
    build_service,
)

ROOT = Path(__file__).resolve().parents[1]
REFUND_Q = "How many days do customers have to request a refund?"
CANARY = "canary-secret-d1-public-4b9"
PUBLIC = {"KNOWLEDGE_RAG_MODE": "offline", "KNOWLEDGE_RAG_PUBLIC_DEMO": "true"}
LIVE_SETTINGS = {
    "AZURE_SEARCH_ENDPOINT": "https://example-search.search.windows.net",
    "AZURE_SEARCH_API_KEY": CANARY,
    "AZURE_SEARCH_INDEX": "example-index",
    "AZURE_OPENAI_ENDPOINT": "https://example-0000-resource.cognitiveservices.azure.com",
    "AZURE_OPENAI_API_KEY": CANARY,
    "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": "text-embedding-3-small",
    "AZURE_OPENAI_CHAT_DEPLOYMENT": "gpt-4.1-nano",
}


def _public_client(**extra: str) -> TestClient:
    service = build_service({**PUBLIC, **LIVE_SETTINGS, **extra})
    return TestClient(create_app(service), raise_server_exceptions=False)


# -- service: mode lock and misconfiguration ---------------------------------------


def test_public_demo_is_offline_ready_and_preloaded() -> None:
    service = build_service(PUBLIC)
    status = service.status()
    assert (status.mode, status.ready, status.public_demo) == (ExecutionMode.OFFLINE, True, True)
    assert status.evidence_label == "OFFLINE"
    full = build_service({})
    assert status.indexed_chunks == full.ingest_samples(list(SAMPLE_DOCUMENTS)) > 0


@pytest.mark.parametrize("mode", ["live", " LIVE ", "azure", "", "offline-ish"])
def test_public_demo_refuses_every_non_offline_mode(mode: str) -> None:
    service = build_service({**PUBLIC, **LIVE_SETTINGS, "KNOWLEDGE_RAG_MODE": mode})
    status = service.status()
    assert status.mode is ExecutionMode.INVALID and status.ready is False
    assert status.public_demo is True and service.pipeline is None
    assert "offline" in status.detail
    assert CANARY not in repr(status) and CANARY not in repr(service)
    with pytest.raises(ServiceUnavailableError):
        service.ask(REFUND_Q)


@pytest.mark.parametrize("flag", ["", "yes", "1", "TRUE1", "on"])
def test_malformed_public_flag_fails_closed(flag: str) -> None:
    for mode in ("offline", "live"):
        env = {**LIVE_SETTINGS, "KNOWLEDGE_RAG_MODE": mode, "KNOWLEDGE_RAG_PUBLIC_DEMO": flag}
        service = build_service(env)
        status = service.status()
        assert status.ready is False and status.public_demo is True
        assert service.pipeline is None and "KNOWLEDGE_RAG_PUBLIC_DEMO" in status.detail
        with pytest.raises(OperationNotPermittedError):
            service.ingest_documents([Document("x.md", "text")])


def test_public_flag_values_are_normalized() -> None:
    assert build_service({**PUBLIC, "KNOWLEDGE_RAG_PUBLIC_DEMO": " True "}).public_demo is True
    explicit_off = build_service({"KNOWLEDGE_RAG_PUBLIC_DEMO": "false"})
    assert explicit_off.public_demo is False and explicit_off.status().indexed_chunks == 0


def test_public_demo_refuses_documents_and_keeps_samples_idempotent() -> None:
    service = build_service(PUBLIC)
    before = service.status().indexed_chunks
    with pytest.raises(OperationNotPermittedError):
        service.ingest_documents([Document("evil.md", "Refunds are 999 days.")])
    assert service.ingest_samples(list(SAMPLE_DOCUMENTS)) == before
    assert service.status().indexed_chunks == before


@pytest.fixture
def no_network() -> Iterator[None]:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network access attempted")

    with (
        patch.object(socket, "create_connection", refuse),
        patch.object(socket, "getaddrinfo", refuse),
        patch.object(urllib.request.OpenerDirector, "open", refuse),
    ):
        yield


@pytest.mark.usefixtures("no_network")
def test_public_demo_workflows_make_no_network_calls() -> None:
    service = build_service({**PUBLIC, **LIVE_SETTINGS})
    answer = service.ask(REFUND_Q)
    assert answer.mode == "OFFLINE" and answer.citations[0].source == "refund_policy.md"
    assert service.run_agent(REFUND_Q).stop_reason == "final_answer"
    assert service.orchestrate(REFUND_Q).outcome == "verified_answer"
    assert service.evaluation().evidence_label == "OFFLINE"


@pytest.mark.usefixtures("no_network")
def test_network_guard_detects_a_real_provider_call() -> None:
    # Control: a non-public LIVE service must trip the guard, proving it is effective.
    live = build_service({"KNOWLEDGE_RAG_MODE": "live", **LIVE_SETTINGS})
    assert live.status().ready is True
    with pytest.raises(Exception) as caught:  # noqa: PT011 - any failure proves interception
        live.ask(REFUND_Q)
    assert CANARY not in str(caught.value)


# -- HTTP: what an anonymous client can and cannot reach ---------------------------


def test_public_api_serves_the_demo_without_prior_ingestion() -> None:
    c = _public_client()
    ready = c.get("/ready").json()
    assert ready["ready"] is True and ready["public_demo"] is True and ready["mode"] == "offline"
    status = c.get("/api/v1/status").json()
    assert status["public_demo"] is True and status["indexed_chunks"] > 0
    body = c.post("/api/v1/ask", json={"question": REFUND_Q}).json()
    assert body["mode"] == "OFFLINE" and body["citations"][0]["source"] == "refund_policy.md"


def test_public_api_refuses_documents_with_fixed_403() -> None:
    c = _public_client()
    payload = {"documents": [{"source": f"{CANARY}.md", "text": f"Refunds {CANARY}."}]}
    response = c.post("/api/v1/ingest/documents", json=payload)
    assert response.status_code == 403
    message = "This operation is disabled in this deployment."
    assert response.json() == {"error": {"code": "not_permitted", "message": message}}
    assert CANARY not in response.text


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {"json": {"question": REFUND_Q, "mode": "live"}},
        {"json": {"question": REFUND_Q, "api_key": CANARY}},
        {"json": {"question": REFUND_Q}, "params": {"mode": "live"}},
        {"json": {"question": REFUND_Q}, "headers": {"X-Knowledge-Rag-Mode": "live"}},
    ],
)
def test_clients_cannot_select_live_mode(request_kwargs: dict) -> None:
    c = _public_client()
    response = c.post("/api/v1/ask", **request_kwargs)
    assert response.status_code in (200, 422) and CANARY not in response.text
    if response.status_code == 200:
        assert response.json()["mode"] == "OFFLINE"
    assert c.get("/api/v1/status").json()["mode"] == "offline"


def test_public_route_inventory_is_exact() -> None:
    app = create_app(build_service(PUBLIC))
    routes = {
        (method, route.path)
        for route in app.routes
        for method in getattr(route, "methods", ()) or ()
        if method != "HEAD"
    }
    assert routes == {
        ("GET", "/health"),
        ("GET", "/ready"),
        ("GET", "/api/v1/status"),
        ("POST", "/api/v1/ingest/samples"),
        ("POST", "/api/v1/ingest/documents"),
        ("POST", "/api/v1/ask"),
        ("POST", "/api/v1/agent"),
        ("POST", "/api/v1/orchestrate"),
        ("GET", "/api/v1/evaluation"),
        # LIVE-01: BYOK routes exist in every build but return 403 not_permitted
        # unless KNOWLEDGE_RAG_BYOK_ENABLED=true (see test_byok_routes_fail_closed_in_public_demo).
        ("POST", "/api/v1/live/validate"),
        ("POST", "/api/v1/live/ask"),
        ("POST", "/api/v1/live/agent"),
        ("POST", "/api/v1/live/orchestrate"),
        ("POST", "/api/v1/live/revoke"),
    }
    c = TestClient(app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404


def test_byok_routes_fail_closed_in_public_demo() -> None:
    # The deployed public demo leaves BYOK disabled: no LIVE route can run.
    c = _public_client()
    assert c.get("/api/v1/status").json()["byok_enabled"] is False
    connection = {
        "search_endpoint": "https://x.search.windows.net", "search_index": "i",
        "search_query_key": CANARY * 2, "openai_endpoint": "https://x.openai.azure.com",
        "openai_api_key": CANARY * 2, "embedding_deployment": "e", "chat_deployment": "c",
    }
    base = {"connection": connection, "consent": True, "cost_acknowledged": True}
    run = {**base, "session_handle": "h", "authorization": "a", "question": REFUND_Q}
    for route, body in [
        ("validate", base), ("ask", run), ("agent", run), ("orchestrate", run),
        ("revoke", {"session_handle": "h"}),
    ]:
        response = c.post(f"/api/v1/live/{route}", json=body)
        assert response.status_code == 403 and response.json()["error"]["code"] == "not_permitted"
        assert CANARY not in response.text


def test_no_secret_reaches_any_public_response() -> None:
    c = _public_client()
    texts = [
        c.get(path).text
        for path in ("/health", "/ready", "/api/v1/status", "/api/v1/evaluation")
    ]
    for path in ("/api/v1/ask", "/api/v1/agent", "/api/v1/orchestrate"):
        texts.append(c.post(path, json={"question": REFUND_Q}).text)
    texts.append(c.post("/api/v1/ingest/samples", json={"names": list(SAMPLE_DOCUMENTS)}).text)
    assert not any(CANARY in t for t in texts)


def test_oversized_body_is_rejected_before_parsing_in_public_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(api_module, "MAX_REQUEST_BYTES", 64)
    response = _public_client().post("/api/v1/ingest/documents", content=b"{" * 65)
    assert response.status_code == 413


# -- rate limiting ----------------------------------------------------------------------


def test_rate_limiter_window_slides() -> None:
    now = [0.0]
    limiter = RateLimiter(2, 10.0, clock=lambda: now[0])
    assert limiter.allow() and limiter.allow() and not limiter.allow()
    now[0] = 4.0
    assert limiter.retry_after() == 6 and not limiter.allow()
    now[0] = 10.0
    assert limiter.allow()


def test_rate_limiter_admits_only_the_budget_under_concurrency() -> None:
    limiter = RateLimiter(12, 60, clock=lambda: 0.0)
    with ThreadPoolExecutor(max_workers=16) as workers:
        results = list(workers.map(lambda _: limiter.allow(), range(96)))
    assert sum(results) == 12


def test_api_returns_429_but_keeps_probes_available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_module, "RATE_LIMIT_REQUESTS", 3)
    c = _public_client()
    assert [c.get("/api/v1/status").status_code for _ in range(3)] == [200, 200, 200]
    limited = c.post("/api/v1/ask", json={"question": REFUND_Q})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(limited.headers["Retry-After"]) <= 60
    assert c.get("/health").status_code == 200 and c.get("/ready").status_code == 200
    for path in ("/health", "/ready", "/api/v1/evaluation", "/unknown"):
        assert c.post(path, content=b"x").status_code == 429
    assert c.get("/api/v1/evaluation").status_code == 429


# -- UI ------------------------------------------------------------------------------------


@pytest.fixture
def clear_streamlit_cache() -> Iterator[None]:
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


@pytest.mark.usefixtures("clear_streamlit_cache")
def test_ui_labels_public_demo_and_answers_immediately() -> None:
    service = build_service(PUBLIC)
    client = ApiClient(TestClient(create_app(service), raise_server_exceptions=False))
    with patch("knowledge_rag.api_client.ApiClient.from_env", return_value=client):
        at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
        at.session_state["section"] = "Ask"
        at.run()
        at.form_submit_button[0].click().run()
    assert not at.exception
    assert any(i.proto.title == "Public demo" and "not a live Azure AI model" in i.value
               for i in at.info)
    assert any("30 days" in t.value for t in at.text)
    assert any("Offline deterministic evidence" in m.value for m in at.markdown)


@pytest.mark.usefixtures("clear_streamlit_cache")
def test_public_ui_limits_one_session_without_blocking_another() -> None:
    client = ApiClient(_public_client())
    with (
        patch("knowledge_rag.api_client.ApiClient.from_env", return_value=client),
        patch.object(client, "status", wraps=client.status) as status,
        patch.object(client, "ask", wraps=client.ask) as ask,
    ):
        first = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
        first.session_state["section"] = "Ask"
        first.run()
        for _ in range(13):
            first.form_submit_button[0].click().run()
        assert not first.exception
        assert any("Too many requests" in warning.value for warning in first.warning)
        assert ask.call_count == 12
        assert status.call_count < 14

        other = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
        other.session_state["section"] = "Ask"
        other.run()
        other.form_submit_button[0].click().run()
        assert not other.exception
        assert any("30 days" in element.value for element in other.text)
        assert ask.call_count == 13


# -- configuration and deployment artifacts ---------------------------------------


def test_streamlit_config_is_hardened_for_anonymous_viewers() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    server = config["server"]
    assert server["enableAgentApi"] is False and server["enableStaticServing"] is False
    assert server["enableXsrfProtection"] is True and server["enableCORS"] is True
    assert server["fileWatcherType"] == "none" and server["runOnSave"] is False
    assert server["maxUploadSize"] <= 1 and server["maxMessageSize"] <= 5
    assert config["client"]["toolbarMode"] == "viewer"
    assert config["client"]["showErrorDetails"] == "none"


def test_image_defaults_to_public_offline_with_pinned_base() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^FROM python:3\.12-slim@sha256:[0-9a-f]{64}$", dockerfile, re.MULTILINE)
    assert "KNOWLEDGE_RAG_PUBLIC_DEMO=true" in dockerfile
    assert "KNOWLEDGE_RAG_MODE=offline" in dockerfile
    assert "org.opencontainers.image.source" in dockerfile
    assert "mcp" not in dockerfile.split("CMD", 1)[1]


def _deployment_spec() -> str:
    doc = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```yaml\r?\n(.*?)```", doc, re.DOTALL)
    assert len(blocks) == 1, "the D2 procedure extracts exactly one yaml block"
    return blocks[0]


def test_deployment_spec_exposes_only_the_ui_publicly() -> None:
    spec = _deployment_spec()
    assert re.search(r"^      external: true$", spec, re.MULTILINE)
    assert re.findall(r"targetPort: (\d+)", spec) == ["8501"]
    assert "allowInsecure: false" in spec
    for forbidden in ("additionalPortMappings", "exposedPort", "8000\n      external"):
        assert forbidden not in spec
    assert "minReplicas: 0" in spec and "maxReplicas: 1" in spec
    assert "http://127.0.0.1:8000" in spec
    assert "path: /ready" in spec and "path: /_stcore/health" in spec


def test_deployment_spec_is_offline_public_and_secret_free() -> None:
    spec = _deployment_spec()
    assert re.search(r"name: KNOWLEDGE_RAG_MODE\n\s+value: offline", spec)
    assert re.search(r'name: KNOWLEDGE_RAG_PUBLIC_DEMO\n\s+value: "true"', spec)
    assert "AZURE_" not in spec and "secretref" not in spec
    assert re.search(r"^\s+value: '", spec, re.MULTILINE) is None
    assert re.findall(r"image: (\S+)", spec) == ["<IMAGE_REF>", "<IMAGE_REF>"]
    assert "server: ghcr.io" in spec and "passwordSecretRef: ghcr-pull-token" in spec
    assert "workloadProfileName: Consumption" in spec
    assert "environmentId: <ENVIRONMENT_ID>" in spec
    assert re.search(r"- name: ghcr-pull-token\n +value: <GHCR_PULL_SECRET>\n", spec)
    assert not re.search(r"(?m)^\s*(identity|keyVaultUrl):", spec)


def test_no_token_material_in_repository_docs_or_config() -> None:
    token = re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")
    paths = [*sorted((ROOT / "docs").glob("*.md")), ROOT / "README.md", ROOT / "Dockerfile",
             ROOT / ".streamlit" / "config.toml"]
    for path in paths:
        assert not token.search(path.read_text(encoding="utf-8")), path.name


def test_deployment_procedure_pins_images_by_digest() -> None:
    doc = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert r"'^ghcr\.io/dmortalla/knowledge-rag@sha256:[0-9a-f]{64}$'" in doc
    assert "$PSNativeCommandUseErrorActionPreference = $true" in doc
    # Every code fence is closed, so no command block swallows the next section.
    assert len(re.findall(r"^```", doc, re.MULTILINE)) % 2 == 0


def test_publication_and_activation_are_guarded() -> None:
    doc = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "git archive --format=tar $Commit | docker build" in doc
    assert "$Commit -cne $ApprovedCommit" in doc
    assert "if ($verified -ne $built)" in doc
    assert doc.index("BUDGET PASS") < doc.index("az containerapp env create")
    assert doc.index("$rules[0].ipAddressRange") < doc.index("access-restriction remove")
    assert "New-TemporaryFile" in doc and "*> $null" in doc
    assert "Set-DemoSpec -Operation update" in doc


def _step6_block() -> str:
    doc = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    section = doc.split("### Step 6: public activation [D2]", 1)[1].split("### Step 7", 1)[0]
    blocks = re.findall(r"```powershell\r?\n(.*?)```", section, re.DOTALL)
    assert len(blocks) == 1
    return blocks[0]


def test_step6_budget_accepts_azure_shape_and_rejects_unsafe_configuration() -> None:
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("The deployment guard requires PowerShell 7.4 or later.")
    block = _step6_block()
    _, budget_section = block.split("$now = [DateTime]::UtcNow", 1)
    predicates, _ = budget_section.split("$rules = ", 1)
    # Parse the full runbook block without executing it. Run only the predicates
    # against fixed JSON fixtures, with no CLI calls or authorization inputs.
    script = r"""
$ErrorActionPreference = 'Stop'
$data = [Console]::In.ReadToEnd() | ConvertFrom-Json
$parseErrors = $null
[void][System.Management.Automation.Language.Parser]::ParseInput(
    $data.block, [ref]$null, [ref]$parseErrors
)
if ($parseErrors.Count) { throw ($parseErrors -join "`n") }
$now = ([datetimeoffset]'2026-12-06T12:00:00Z').UtcDateTime
$checkBudget = [scriptblock]::Create($data.predicates)
foreach ($case in $data.cases) {
    try {
        $budget = $case.budget
        & $checkBudget
        $passed = $true
    } catch {
        $passed = $false
        [Console]::Error.WriteLine("$($case.name): $($_.Exception.Message)")
    }
    if ($passed -ne $case.accept) {
        throw "Unexpected budget result for $($case.name): accepted=$passed"
    }
}
"""
    observed = {
        "amount": 10.0,
        "category": "Cost",
        "timeGrain": "Monthly",
        "filter": {},
        "timePeriod": {"startDate": "2026-11-01T00:00:00Z", "endDate": "2027-02-28T00:00:00Z"},
        "currentSpend": {"unit": "USD"},
        "notifications": {
            f"{kind.lower()}_GreaterThan_{threshold}_Percent": {
                "enabled": True,
                "thresholdType": kind,
                "threshold": float(threshold),
                "operator": "GreaterThan",
                "contactEmails": ["owner@example.invalid", "backup@example.invalid"],
            }
            for kind, threshold in [("Actual", 50), ("Actual", 100), ("Forecasted", 100)]
        },
    }
    notifications = observed["notifications"]
    alert_key = "actual_GreaterThan_50_Percent"
    alert = notifications[alert_key]
    cases = [{"name": "live ARM shape", "accept": True, "budget": observed}]
    runbook_keys = ("actual50", "actual100", "forecast100")
    inclusive = {
        key: {**value, "operator": "GreaterThanOrEqualTo"}
        for key, value in zip(runbook_keys, notifications.values(), strict=True)
    }
    unfiltered = {**observed, "notifications": inclusive}
    del unfiltered["filter"]
    cases.append({"name": "runbook-created budget", "accept": True, "budget": unfiltered})
    period = observed["timePeriod"]
    filter_dimension = {"name": "ResourceId", "operator": "In", "values": ["/resource"]}
    for name, changes in (
        ("wrong amount", {"amount": 11}),
        ("string amount", {"amount": "10"}),
        ("wrong currency", {"currentSpend": {"unit": "EUR"}}),
        ("wrong category", {"category": "ReservationUtilization"}),
        ("array category", {"category": ["Cost"]}),
        ("wrong grain", {"timeGrain": "Quarterly"}),
        ("filtered", {"filter": {"dimensions": filter_dimension}}),
        ("non-object filter", {"filter": False}),
        ("expired", {"timePeriod": {**period, "endDate": "2026-12-06T11:00:00Z"}}),
        ("future", {"timePeriod": {**period, "startDate": "2026-12-07T00:00:00Z"}}),
        ("invalid date", {"timePeriod": {**period, "endDate": "not-a-date"}}),
        ("ambiguous date", {"timePeriod": {**period, "endDate": "2/28/2027"}}),
        ("missing alerts", {"notifications": None}),
        ("extra alert", {"notifications": {**notifications, "extra": alert}}),
    ):
        cases.append({"name": name, "accept": False, "budget": {**observed, **changes}})
    for name, changes in (
        ("disabled", {"enabled": False}),
        ("malformed enabled flag", {"enabled": "true"}),
        ("too-late threshold", {"threshold": 51}),
        ("string threshold", {"threshold": "50"}),
        ("duplicate threshold", {"threshold": 100}),
        ("wrong threshold type", {"thresholdType": "Forecasted"}),
        ("equality only", {"operator": "EqualTo"}),
        ("unknown operator", {"operator": "LessThan"}),
        ("missing recipients", {"contactEmails": []}),
        ("scalar recipient", {"contactEmails": "owner@example.invalid"}),
        ("bad recipient", {"contactEmails": ["invalid"]}),
    ):
        changed = {**observed, "notifications": {**notifications, alert_key: {**alert, **changes}}}
        cases.append({"name": name, "accept": False, "budget": changed})
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(  # noqa: S603 - fixed test script and repository guard fragment
        [pwsh, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        input=json.dumps({"block": block, "predicates": predicates, "cases": cases}),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_public_activation_enforces_the_dual_mode_acceptance_contract() -> None:
    block = _step6_block()
    guard, removal = block.split("az containerapp ingress access-restriction remove", 1)
    # Step 53: the obsolete "BYOK flag absent" rule is replaced by the dual-mode contract.
    assert "BYOK flag removed" not in block
    for required in (
        "-cne 'VERIFIED'",
        "-cne 'ACTIVATE PUBLIC DUAL-MODE'",  # separate explicit human authorization
        "$Step5CheckedRelease.Image -cne $AcceptedImageRef",
        "$release.ready -ne $Step5CheckedRelease.Revision",
        "$_.image -cne $AcceptedImageRef",  # independently accepted image (limits)
        "$apiEnv.Count -ne 3",
        "$apiEnv['KNOWLEDGE_RAG_MODE'] -cne 'offline'",
        "$apiEnv['KNOWLEDGE_RAG_PUBLIC_DEMO'] -cne 'true'",
        "$apiEnv['KNOWLEDGE_RAG_BYOK_ENABLED'] -cne 'true'",  # both modes preserved
        "$_.name -like 'AZURE_*' -or $_.secretRef",  # no owner credentials
        "$release.secretNames[0] -cne 'ghcr-pull-token'",
        "$release.identity -ne 'None'",
        "$uiEnv['KNOWLEDGE_RAG_API_URL'] -cne 'http://127.0.0.1:8000'",
        "$traffic[0].weight -ne 100",
        "$ing.targetPort -ne 8501",
        "$ing.allowInsecure -ne $false",  # HTTPS enforcement
        "$ing.additionalPortMappings -or $ing.exposedPort",  # external API isolation
        "$scale.maxReplicas -ne 1",
        "$api[0].resources.cpu -ne 0.25",
        "$ui[0].resources.memory -ne '1Gi'",
        "$budget.amount -ne 10",
        "$budget.timePeriod.startDate",
        "@('Actual:50', 'Actual:100', 'Forecasted:100')",
        '$requiredAlerts.Remove("$($alert.thresholdType):$($alert.threshold)")',
        "$alert.contactEmails -isnot [array]",
        "$rules[0].name -ne 'owner-preflight'",
    ):
        assert required in guard, required
    assert re.match(
        r"^ --name \$App --resource-group \$Rg --subscription \$Sub --rule-name owner-preflight",
        removal,
    )
    assert "Ingress rules are not confirmed empty." in removal
    doc = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "az containerapp ingress disable --name $App" in doc  # kill switch preserved
    assert "--remove-env-vars KNOWLEDGE_RAG_BYOK_ENABLED" in doc  # LIVE suspension preserved
    security = (ROOT / "docs" / "PUBLIC_DEMO_SECURITY.md").read_text(encoding="utf-8")
    assert "## Public activation acceptance contract" in security
    assert "Public activation invariant" not in security
