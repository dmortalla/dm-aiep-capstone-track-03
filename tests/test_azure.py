"""Offline contract tests for the Azure adapters (no network, no credentials)."""

import json
import traceback
import urllib.error
import urllib.parse
import urllib.request
import urllib.response
from collections.abc import Callable, Mapping
from email.message import Message
from io import BytesIO
from typing import Any

import pytest

from knowledge_rag import Chunk, Document, InvalidInputError, ProviderError
from knowledge_rag.azure import (
    AzureAISearchIndex,
    AzureOpenAIChatProvider,
    AzureOpenAIEmbeddingProvider,
    build_azure_pipeline,
    urllib_post_json,
)
from knowledge_rag.config import REQUIRED_ENV_VARS, AzureSettings

ENDPOINT = "https://example-resource.openai.azure.com"
SEARCH = "https://example-search.search.windows.net"
FAKE_KEY = "unit-test-placeholder"


class RecordingPost:
    def __init__(self, response: dict[str, Any]) -> None:
        self.response = response
        self.calls: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def __call__(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> dict[str, Any]:
        self.calls.append((url, dict(headers), dict(payload)))
        return self.response


def _env(**overrides: str) -> dict[str, str]:
    env = {name: f"value-{name.lower()}" for name in REQUIRED_ENV_VARS}
    env["AZURE_SEARCH_ENDPOINT"] = SEARCH + "/"
    env["AZURE_OPENAI_ENDPOINT"] = ENDPOINT
    env.update(overrides)
    return env


# --- embeddings ------------------------------------------------------------


def test_embedding_request_shape_and_index_ordering() -> None:
    post = RecordingPost(
        {"data": [{"index": 1, "embedding": [0.0, 1.0]}, {"index": 0, "embedding": [1.0, 0.0]}]}
    )
    provider = AzureOpenAIEmbeddingProvider(ENDPOINT, FAKE_KEY, "embed-dep", "2024-10-21", post)
    vectors = provider.embed(["a", "b"])
    assert vectors == [[1.0, 0.0], [0.0, 1.0]]
    url, headers, payload = post.calls[0]
    assert url == f"{ENDPOINT}/openai/deployments/embed-dep/embeddings?api-version=2024-10-21"
    assert headers == {"api-key": FAKE_KEY}
    assert payload == {"input": ["a", "b"]}


@pytest.mark.parametrize(
    "response",
    [{}, {"data": []}, {"data": ["bad"]}, {"data": [{"index": 0, "embedding": []}]}],
)
def test_malformed_embedding_response_raises(response: dict[str, Any]) -> None:
    provider = AzureOpenAIEmbeddingProvider(ENDPOINT, FAKE_KEY, "d", "v", RecordingPost(response))
    with pytest.raises(ProviderError):
        provider.embed(["a"])


@pytest.mark.parametrize("second_index", [0, 2, "1", True, None])
def test_embedding_rejects_invalid_batch_indices(second_index: object) -> None:
    post = RecordingPost(
        {"data": [{"index": 0, "embedding": [1.0]}, {"index": second_index, "embedding": [2.0]}]}
    )
    provider = AzureOpenAIEmbeddingProvider(ENDPOINT, FAKE_KEY, "d", "v", post)
    with pytest.raises(ProviderError, match="item index"):
        provider.embed(["a", "b"])


# --- chat ------------------------------------------------------------------


def test_chat_request_is_deterministic_and_bounded() -> None:
    post = RecordingPost({"choices": [{"message": {"content": "Answer [1]"}}]})
    provider = AzureOpenAIChatProvider(ENDPOINT, FAKE_KEY, "chat-dep", "v1", 123, post)
    assert provider.complete("sys", "user") == "Answer [1]"
    _, _, payload = post.calls[0]
    assert payload["temperature"] == 0
    assert payload["max_tokens"] == 123
    assert [m["role"] for m in payload["messages"]] == ["system", "user"]


@pytest.mark.parametrize(
    ("response", "match"),
    [
        ({"choices": []}, "no choices"),
        ({"choices": [{"finish_reason": "content_filter", "message": {}}]}, "content filter"),
        ({"choices": [{"finish_reason": "length", "message": {"content": "Hi [1]"}}]}, "truncated"),
        ({"choices": [{"message": {"content": None}}]}, "no message content"),
    ],
)
def test_bad_chat_response_raises(response: dict[str, Any], match: str) -> None:
    provider = AzureOpenAIChatProvider(ENDPOINT, FAKE_KEY, "d", "v", post=RecordingPost(response))
    with pytest.raises(ProviderError, match=match):
        provider.complete("s", "u")


# --- search ----------------------------------------------------------------

CHUNK = Chunk(chunk_id="abc123", source="a.md", index=0, text="hello")


def test_search_upsert_and_query_shapes() -> None:
    post = RecordingPost({"value": [{"key": "abc123", "status": True}]})
    index = AzureAISearchIndex(SEARCH, FAKE_KEY, "kb", "2024-07-01", post=post)
    index.upsert([CHUNK], [[0.5, 0.5]])
    url, _, payload = post.calls[0]
    assert url == f"{SEARCH}/indexes/kb/docs/index?api-version=2024-07-01"
    assert payload["value"][0]["@search.action"] == "mergeOrUpload"
    assert payload["value"][0]["content_vector"] == [0.5, 0.5]

    post.response = {
        "value": [
            {"id": "abc123", "source": "a.md", "chunk_index": 0, "content": "hello",
             "@search.score": 0.87}
        ]
    }
    hits = index.search([0.5, 0.5], 3)
    assert hits[0].chunk == CHUNK
    assert hits[0].score == pytest.approx(0.87)
    url, _, payload = post.calls[1]
    assert url.endswith("/docs/search?api-version=2024-07-01")
    assert payload["vectorQueries"][0] == {
        "kind": "vector", "vector": [0.5, 0.5], "fields": "content_vector", "k": 3
    }


def test_partial_index_failure_raises() -> None:
    post = RecordingPost({"value": [{"key": "abc123", "status": False}]})
    index = AzureAISearchIndex(SEARCH, FAKE_KEY, "kb", "v", post=post)
    with pytest.raises(ProviderError, match="1 of 1 documents failed"):
        index.upsert([CHUNK], [[1.0]])


@pytest.mark.parametrize("results", [[], [{"key": "other", "status": True}]])
def test_upsert_requires_an_acknowledgement_for_the_submitted_key(
    results: list[dict[str, Any]],
) -> None:
    index = AzureAISearchIndex(SEARCH, FAKE_KEY, "kb", "v", post=RecordingPost({"value": results}))
    with pytest.raises(ProviderError, match="does not match"):
        index.upsert([CHUNK], [[1.0]])


def test_upsert_length_mismatch_raises() -> None:
    index = AzureAISearchIndex(SEARCH, FAKE_KEY, "kb", "v", post=RecordingPost({}))
    with pytest.raises(InvalidInputError):
        index.upsert([CHUNK], [])


@pytest.mark.parametrize("response", [{}, {"value": [{"id": "x"}]}, {"value": ["junk"]}])
def test_malformed_search_response_raises(response: dict[str, Any]) -> None:
    index = AzureAISearchIndex(SEARCH, FAKE_KEY, "kb", "v", post=RecordingPost(response))
    with pytest.raises(ProviderError):
        index.search([1.0], 1)


@pytest.mark.parametrize(
    "invalid_field",
    [{"content": None}, {"chunk_index": True}, {"@search.score": float("inf")}],
)
def test_search_rejects_invalid_hit_fields(invalid_field: dict[str, Any]) -> None:
    hit = {
        "id": "abc123",
        "source": "a.md",
        "content": "hello",
        "chunk_index": 0,
        "@search.score": 0.87,
        **invalid_field,
    }
    index = AzureAISearchIndex(SEARCH, FAKE_KEY, "kb", "v", post=RecordingPost({"value": [hit]}))
    with pytest.raises(ProviderError, match="malformed"):
        index.search([1.0], 1)


# --- transport -------------------------------------------------------------


def test_transport_rejects_non_https() -> None:
    with pytest.raises(InvalidInputError):
        urllib_post_json("http://insecure.example", {}, {})


@pytest.mark.parametrize("destination", ["http://elsewhere.example", "https://elsewhere.example"])
def test_transport_rejects_redirect_before_a_second_request(
    monkeypatch: pytest.MonkeyPatch, destination: str
) -> None:
    requested_urls: list[str] = []

    def redirect_response(
        _handler: urllib.request.HTTPSHandler, request: urllib.request.Request
    ) -> urllib.response.addinfourl:
        requested_urls.append(request.full_url)
        response_headers = Message()
        response_headers["Location"] = destination
        response = urllib.response.addinfourl(BytesIO(), response_headers, request.full_url, 302)
        response.msg = "Found"
        return response

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", redirect_response)
    with pytest.raises(ProviderError, match="HTTP 302"):
        urllib_post_json(ENDPOINT, {"api-key": FAKE_KEY}, {})
    assert requested_urls == [ENDPOINT]


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.HTTPError("https://x.example/p", 503, FAKE_KEY, {}, None),  # type: ignore[arg-type]
        urllib.error.URLError(FAKE_KEY),
        TimeoutError(FAKE_KEY),
    ],
)
def test_transport_errors_become_provider_errors(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def fake_open(*_args: object, **_kwargs: object) -> None:
        raise error

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", fake_open)
    with pytest.raises(ProviderError) as info:
        urllib_post_json("https://x.example/p", {"api-key": FAKE_KEY}, {})
    assert FAKE_KEY not in str(info.value)
    assert FAKE_KEY not in "".join(traceback.format_exception(info.value))
    assert info.value.__context__ is error


# --- configuration ---------------------------------------------------------


def test_settings_from_env_and_repr_hides_keys() -> None:
    settings = AzureSettings.from_env(_env())
    assert settings.search_endpoint == SEARCH
    assert settings.search_api_version == "2024-07-01"
    text = repr(settings)
    assert "value-azure_search_api_key" not in text
    assert "value-azure_openai_api_key" not in text


def test_settings_report_missing_variable_names_only() -> None:
    env = _env(AZURE_OPENAI_API_KEY="", AZURE_SEARCH_INDEX="  ")
    with pytest.raises(InvalidInputError) as info:
        AzureSettings.from_env(env)
    message = str(info.value)
    assert "AZURE_OPENAI_API_KEY" in message
    assert "AZURE_SEARCH_INDEX" in message
    assert "value-azure_search_api_key" not in message


def test_settings_reject_http_endpoint() -> None:
    with pytest.raises(InvalidInputError, match="https"):
        AzureSettings.from_env(_env(AZURE_OPENAI_ENDPOINT="http://plain.example"))


@pytest.mark.parametrize(
    "endpoint", ["https://", f"{ENDPOINT}?x=y", f"{ENDPOINT}/path", "https://x.example:bad"]
)
def test_settings_and_direct_adapter_reject_malformed_service_origins(endpoint: str) -> None:
    with pytest.raises(InvalidInputError, match="AZURE_OPENAI_ENDPOINT"):
        AzureSettings.from_env(_env(AZURE_OPENAI_ENDPOINT=endpoint))
    with pytest.raises(InvalidInputError, match="Endpoint"):
        AzureOpenAIEmbeddingProvider(endpoint, FAKE_KEY, "d", "v")


def test_endpoint_errors_omit_user_info() -> None:
    endpoint = f"https://user:{FAKE_KEY}@x.example"
    with pytest.raises(InvalidInputError) as info:
        AzureSettings.from_env(_env(AZURE_OPENAI_ENDPOINT=endpoint))
    assert FAKE_KEY not in str(info.value)


def test_build_azure_pipeline_makes_no_network_calls() -> None:
    pipeline = build_azure_pipeline(AzureSettings.from_env(_env()))
    assert isinstance(pipeline.index, AzureAISearchIndex)


# --- live-configuration compatibility (offline, synthetic hostnames) -------

FOUNDRY_ENDPOINT = "https://example-0000-resource.cognitiveservices.azure.com/"
FOUNDRY_ORIGIN = FOUNDRY_ENDPOINT.rstrip("/")
OPENAI_KEY = "openai-key-placeholder"
SEARCH_KEY = "search-key-placeholder"
DIMENSIONS = 1536
SMOKE_SOURCE = "live-smoke/library-policy.md"
SMOKE_TEXT = (
    "Sample library policy. Library books may be borrowed for 21 days. "
    "Each member may renew a book twice."
)
SMOKE_QUESTION = (
    "How many days may library books be borrowed? Reply with the number of days "
    "in digits, the word days, and a citation."
)


def _chat_response(content: str, finish_reason: str = "stop") -> dict[str, Any]:
    """Azure OpenAI chat.completion shape, including content-filter annotations."""
    safe = {"filtered": False, "severity": "safe"}
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 1,
        "model": "gpt-4.1-nano-2025-04-14",
        "prompt_filter_results": [
            {"prompt_index": 0, "content_filter_results": {"hate": safe, "violence": safe}}
        ],
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "logprobs": None,
                "message": {"role": "assistant", "content": content, "refusal": None},
                "content_filter_results": {"hate": safe, "violence": safe},
            }
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 12, "total_tokens": 62},
    }


def _embedding_response(count: int) -> dict[str, Any]:
    return {
        "object": "list",
        "model": "text-embedding-3-small",
        "data": [
            {"object": "embedding", "index": i, "embedding": [0.01] * DIMENSIONS}
            for i in range(count)
        ],
        "usage": {"prompt_tokens": count, "total_tokens": count},
    }


Route = Callable[[str, dict[str, Any]], tuple[int, dict[str, Any]]]


def _install_https_double(
    monkeypatch: pytest.MonkeyPatch, route: Route
) -> list[tuple[str, str | None]]:
    """Serve canned JSON through the real urllib opener and record each URL and API key."""
    seen: list[tuple[str, str | None]] = []

    def https_open(
        _handler: urllib.request.HTTPSHandler, request: urllib.request.Request
    ) -> urllib.response.addinfourl:
        assert request.get_method() == "POST"
        assert request.get_header("Content-type") == "application/json"
        seen.append((request.full_url, request.get_header("Api-key")))
        status, payload = route(request.full_url, json.loads(request.data))  # type: ignore[arg-type]
        response = urllib.response.addinfourl(
            BytesIO(json.dumps(payload).encode()), Message(), request.full_url, status
        )
        response.msg = "test"
        return response

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", https_open)
    return seen


def test_cognitiveservices_endpoint_and_deployment_urls() -> None:
    embed_post = RecordingPost(_embedding_response(1))
    embedder = AzureOpenAIEmbeddingProvider(
        FOUNDRY_ENDPOINT, OPENAI_KEY, "text-embedding-3-small", "2024-10-21", embed_post
    )
    [vector] = embedder.embed(["hello"])
    assert len(vector) == DIMENSIONS
    assert embed_post.calls[0][0] == (
        f"{FOUNDRY_ORIGIN}/openai/deployments/text-embedding-3-small"
        "/embeddings?api-version=2024-10-21"
    )
    assert embed_post.calls[0][1:] == ({"api-key": OPENAI_KEY}, {"input": ["hello"]})

    chat_post = RecordingPost(_chat_response("Books may be borrowed for 21 days [1]."))
    chat = AzureOpenAIChatProvider(
        FOUNDRY_ENDPOINT, OPENAI_KEY, "gpt-4.1-nano", "2024-10-21", post=chat_post
    )
    assert chat.complete("s", "u") == "Books may be borrowed for 21 days [1]."
    url, headers, payload = chat_post.calls[0]
    assert url == (
        f"{FOUNDRY_ORIGIN}/openai/deployments/gpt-4.1-nano/chat/completions?api-version=2024-10-21"
    )
    assert headers == {"api-key": OPENAI_KEY}
    assert payload == {
        "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
        "temperature": 0,
        "max_tokens": 500,
    }


def test_azure_truncation_annotation_is_rejected() -> None:
    post = RecordingPost(_chat_response("Books may be borrowed for", finish_reason="length"))
    chat = AzureOpenAIChatProvider(FOUNDRY_ENDPOINT, OPENAI_KEY, "gpt-4.1-nano", "v", post=post)
    with pytest.raises(ProviderError, match="truncated"):
        chat.complete("s", "u")


def test_offline_rehearsal_of_live_flow_through_real_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored: dict[str, dict[str, Any]] = {}
    vector = [0.01] * DIMENSIONS

    def route(url: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        path = urllib.parse.urlsplit(url).path
        if path.endswith("/embeddings"):
            assert body in ({"input": [SMOKE_TEXT]}, {"input": [SMOKE_QUESTION]})
            return 200, _embedding_response(len(body["input"]))
        if path.endswith("/docs/index"):
            [doc] = body["value"]
            stored[doc["id"]] = doc
            acks = [{"key": doc["id"], "status": True, "errorMessage": None, "statusCode": 201}]
            return 200, {"@odata.context": "ctx", "value": acks}
        if path.endswith("/docs/search"):
            assert body == {
                "select": "id,content,source,chunk_index",
                "top": 1,
                "vectorQueries": [
                    {"kind": "vector", "vector": vector, "fields": "content_vector", "k": 1}
                ],
            }
            fields = ("id", "content", "source", "chunk_index")
            hits = [
                {"@search.score": 0.81, **{f: d[f] for f in fields}} for d in stored.values()
            ]
            return 200, {"@odata.context": "ctx", "value": hits}
        if path.endswith("/chat/completions"):
            assert SMOKE_TEXT in body["messages"][1]["content"]
            assert SMOKE_QUESTION in body["messages"][1]["content"]
            return 200, _chat_response("21 days [1].")
        raise AssertionError(f"unexpected path {path}")

    seen = _install_https_double(monkeypatch, route)
    settings = AzureSettings.from_env(
        _env(
            AZURE_OPENAI_ENDPOINT=FOUNDRY_ENDPOINT,
            AZURE_OPENAI_API_KEY=OPENAI_KEY,
            AZURE_SEARCH_API_KEY=SEARCH_KEY,
            AZURE_SEARCH_INDEX="kb-index",
            AZURE_OPENAI_EMBEDDING_DEPLOYMENT="text-embedding-3-small",
            AZURE_OPENAI_CHAT_DEPLOYMENT="gpt-4.1-nano",
        )
    )
    rag = build_azure_pipeline(settings)

    assert rag.ingest([Document(source=SMOKE_SOURCE, text=SMOKE_TEXT)]) == 1
    [doc] = stored.values()
    assert doc["@search.action"] == "mergeOrUpload"
    assert doc["content_vector"] == vector
    assert doc["source"] == SMOKE_SOURCE
    assert doc["content"] == SMOKE_TEXT
    assert type(doc["chunk_index"]) is int and doc["chunk_index"] == 0

    answer = rag.answer(SMOKE_QUESTION, top_k=1)
    assert answer.grounded is True
    assert "21 days" in answer.text
    assert [(c.marker, c.source) for c in answer.citations] == [(1, SMOKE_SOURCE)]
    assert answer.citations[0].chunk_id == doc["id"]

    openai = f"{FOUNDRY_ORIGIN}/openai/deployments"
    embeddings = f"{openai}/text-embedding-3-small/embeddings?api-version=2024-10-21"
    search = f"{SEARCH}/indexes/kb-index/docs"
    assert seen == [
        (embeddings, OPENAI_KEY),
        (f"{search}/index?api-version=2024-07-01", SEARCH_KEY),
        (embeddings, OPENAI_KEY),
        (f"{search}/search?api-version=2024-07-01", SEARCH_KEY),
        (f"{openai}/gpt-4.1-nano/chat/completions?api-version=2024-10-21", OPENAI_KEY),
    ]


def test_index_multi_status_207_is_parsed_and_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    failure = {"key": "abc123", "status": False, "errorMessage": "bad vector", "statusCode": 400}
    _install_https_double(monkeypatch, lambda _url, _body: (207, {"value": [failure]}))
    index = AzureAISearchIndex(SEARCH, SEARCH_KEY, "kb", "2024-07-01")
    with pytest.raises(ProviderError, match="1 of 1 documents failed"):
        index.upsert([CHUNK], [[1.0]])


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429])
def test_provider_http_errors_surface_code_without_secrets(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    payload = {"error": {"message": f"synthetic upstream detail {OPENAI_KEY} {SEARCH_KEY}"}}
    seen = _install_https_double(monkeypatch, lambda _url, _body: (status, payload))
    with pytest.raises(ProviderError, match=f"HTTP {status}") as info:
        if status == 403:
            index = AzureAISearchIndex(SEARCH, SEARCH_KEY, "kb", "2024-07-01")
            index.upsert([CHUNK], [[1.0]])
        else:
            chat = AzureOpenAIChatProvider(
                FOUNDRY_ENDPOINT, OPENAI_KEY, "gpt-4.1-nano", "2024-10-21"
            )
            chat.complete("s", "u")
    assert len(seen) == 1
    detail = "".join(traceback.format_exception(info.value))
    assert OPENAI_KEY not in detail
    assert SEARCH_KEY not in detail
    assert "synthetic upstream detail" not in detail
