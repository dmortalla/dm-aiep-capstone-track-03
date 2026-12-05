"""LIVE-01 deterministic tests: BYOK transport, authorization, limits and LIVE operations.

No test touches a real network. ``FakeAzure`` replaces DNS, sockets and TLS
*underneath* the production :class:`~knowledge_rag.byok.PinnedTransport`, so
request construction, address vetting, IP pinning, TLS ``server_hostname``,
size caps, deadlines and response parsing all run for real. This is simulated
integration evidence, never proof of real Azure LIVE execution.
"""

import io
import json
import logging
import ssl
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient

import knowledge_rag.api as api_module
from knowledge_rag import byok
from knowledge_rag.agent import AgentRun
from knowledge_rag.api import create_app
from knowledge_rag.api_client import ApiClient
from knowledge_rag.azure import JsonPost
from knowledge_rag.byok import (
    PROBE_SYSTEM_PROMPT,
    PROBE_USER_PROMPT,
    AuthorizationError,
    BoundedResolver,
    Deadline,
    EndpointRejectedError,
    LiveCapacityError,
    LiveConnection,
    LiveConsentError,
    LiveGateway,
    LiveLimits,
    LiveOperationNotPermittedError,
    LiveProviderError,
    PinnedTransport,
    ReadOnlySearchIndex,
    build_live_pipeline,
    is_safe_address,
    search_targets,
)
from knowledge_rag.errors import CitationError, ProviderError, RagError
from knowledge_rag.local import ExtractiveChatProvider, HashingEmbeddingProvider
from knowledge_rag.models import Document
from knowledge_rag.orchestration import (
    ORCHESTRATION_SYSTEM_PROMPT,
    Orchestrator,
    classify_tool_failure,
)
from knowledge_rag.pipeline import NO_ANSWER_TEXT, SYSTEM_PROMPT
from knowledge_rag.service import (
    LIVE_CITED_SYSTEM_PROMPT,
    SAMPLE_DOCUMENTS,
    _classify_live_tool_failure,
    build_offline_pipeline,
    build_service,
)

SEARCH_KEY = "SEARCHkey-canary-0123456789abcdef"
OPENAI_KEY = "OPENAIkey-canary-0123456789abcdef"
PUBLIC_IP = "20.42.73.10"
SEARCH_HOST = "contoso-search.search.windows.net"
OPENAI_HOST = "contoso-ai.openai.azure.com"
FIELDS = {
    "search_endpoint": f"https://{SEARCH_HOST}",
    "search_index": "kb-index",
    "search_query_key": SEARCH_KEY,
    "openai_endpoint": f"https://{OPENAI_HOST}",
    "openai_api_key": OPENAI_KEY,
    "embedding_deployment": "text-embedding-3-small",
    "chat_deployment": "gpt-4.1-nano",
    "vector_field": "content_vector",
}
OTHER_FIELDS = {
    **FIELDS,
    "search_endpoint": "https://fabrikam.search.windows.net",
    "search_query_key": "OTHERsearch-canary-9876543210",
    "openai_endpoint": "https://fabrikam.cognitiveservices.azure.com",
    "openai_api_key": "OTHERopenai-canary-9876543210",
}
QUESTION = "How many days do customers have to request a refund?"
ENABLED = {"KNOWLEDGE_RAG_BYOK_ENABLED": "true"}


# -- socket-level Azure simulator ---------------------------------------------------------


def http_bytes(
    body: bytes, status: int = 200, content_type: str = "application/json; charset=utf-8",
    length: bool = True, extra: str = "",
) -> bytes:
    head = f"HTTP/1.1 {status} X\r\nContent-Type: {content_type}\r\nConnection: close\r\n{extra}"
    if length:
        head += f"Content-Length: {len(body)}\r\n"
    return head.encode() + b"\r\n" + body


def http_json(obj: object, status: int = 200) -> bytes:
    return http_bytes(json.dumps(obj).encode(), status)


class DripRaw(io.RawIOBase):
    """Serves bytes one at a time, slowly, until the socket is shut down."""

    def __init__(self, sock: "FakeTLSSocket", payload: bytes, delay: float = 0.02) -> None:
        self.sock = sock
        self.payload = payload
        self.position = 0
        self.delay = delay

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: bytearray | memoryview) -> int:
        if self.sock.shut:
            raise OSError("aborted")
        time.sleep(self.delay)
        if self.sock.shut:
            raise OSError("aborted")
        buffer[0] = self.payload[self.position % len(self.payload)]
        self.position += 1
        return 1


class FakeRawSocket:
    def __init__(self) -> None:
        self.shut = False

    def close(self) -> None:
        self.shut = True

    def shutdown(self, _how: int) -> None:
        self.shut = True

    def settimeout(self, _value: float) -> None:
        pass


class FakeTLSSocket:
    def __init__(self, azure: "FakeAzure", host: str) -> None:
        self.azure = azure
        self.host = host
        self.sent = bytearray()
        self.shut = False
        self.timeouts: list[float] = []

    def sendall(self, data: bytes) -> None:
        self.sent += data

    def makefile(self, _mode: str) -> io.IOBase:
        response = self.azure.respond(self, bytes(self.sent))
        if isinstance(response, io.RawIOBase):
            return io.BufferedReader(response, buffer_size=1)
        return io.BytesIO(response)

    def settimeout(self, value: float) -> None:
        self.timeouts.append(value)

    def do_handshake(self) -> None:
        pass

    def shutdown(self, _how: int) -> None:
        self.shut = True

    def close(self) -> None:
        pass


class FakeContext:
    check_hostname = True
    verify_mode = ssl.CERT_REQUIRED

    def __init__(self, azure: "FakeAzure") -> None:
        self.azure = azure

    def wrap_socket(
        self, _raw: FakeRawSocket, server_hostname: str, *, do_handshake_on_connect: bool
    ) -> FakeTLSSocket:
        assert not do_handshake_on_connect
        self.azure.handshakes.append(server_hostname)
        if self.azure.tls_failure:
            raise ssl.SSLCertVerificationError("certificate verify failed")
        return FakeTLSSocket(self.azure, server_hostname)


class FakeAzure:
    """Simulated Azure OpenAI and Azure AI Search over the real LIVE transport."""

    def __init__(self) -> None:
        self.embedder = HashingEmbeddingProvider()
        self.corpus = [(f"{name}-0", name, 0, text) for name, text in SAMPLE_DOCUMENTS.items()]
        self.vectors = self.embedder.embed([text for *_, text in self.corpus])
        self.dns: dict[str, list[str]] = {}
        self.requests: list[dict[str, Any]] = []
        self.resolutions: list[str] = []
        self.connections: list[tuple[str, int]] = []
        self.handshakes: list[str] = []
        self.tls_failure = False
        self.override: Callable[[FakeTLSSocket, str, str], bytes | io.RawIOBase | None] | None = (
            None
        )
        self.chat_content: str | Callable[[str], str] | None = None
        self.chats: list[dict[str, Any]] = []
        self.gate: threading.Event | None = None
        self.entered = threading.Semaphore(0)
        self._lock = threading.Lock()

    def resolve(self, host: str, _timeout: float) -> list[str]:
        with self._lock:
            self.resolutions.append(host)
        return list(self.dns.get(host, [PUBLIC_IP]))

    def connect(self, address: tuple[str, int], _timeout: float) -> FakeRawSocket:
        with self._lock:
            self.connections.append(address)
        return FakeRawSocket()

    def context(self) -> FakeContext:
        return FakeContext(self)

    def factory(self, limits: LiveLimits | None = None) -> byok.TransportFactory:
        lim = limits if limits is not None else LiveLimits()

        def make(host: str, key: str, targets: frozenset[str], deadline: Deadline) -> JsonPost:
            return PinnedTransport(
                host, key, targets, operation_deadline=deadline, limits=lim,
                resolver=self.resolve, connector=self.connect, tls_context=self.context(),
            )

        return make

    def gateway(
        self, limits: LiveLimits | None = None, clock: Callable[[], float] = time.monotonic
    ) -> LiveGateway:
        return LiveGateway(limits, self.factory(limits), clock)

    def count(self, kind: str) -> int:
        return sum(kind in r["target"] for r in self.requests)

    def respond(self, sock: FakeTLSSocket, raw: bytes) -> bytes | io.RawIOBase:
        head, _, body = raw.partition(b"\r\n\r\n")
        lines = head.decode().split("\r\n")
        method, target, _ = lines[0].split(" ")
        headers = dict(line.split(": ", 1) for line in lines[1:])
        record = {
            "host": sock.host, "method": method, "target": target,
            "api_key": headers.get("api-key"), "headers": headers,
        }
        with self._lock:
            self.requests.append(record)
        if self.gate is not None:
            self.entered.release()
            self.gate.wait(10)
        if self.override is not None:
            custom = self.override(sock, sock.host, target)
            if custom is not None:
                return custom
        payload = json.loads(body)
        if target.split("?")[0].endswith("/embeddings"):
            vectors = self.embedder.embed(payload["input"])
            data = [{"index": i, "embedding": v} for i, v in enumerate(vectors)]
            return http_json({"data": data})
        if "/docs/search" in target:
            query = payload["vectorQueries"][0]["vector"]
            if len(query) != len(self.vectors[0]):  # Azure rejects dimension mismatches
                return http_json({"error": "dimension mismatch"}, status=400)
            scored = sorted(
                ((sum(a * b for a, b in zip(query, vec, strict=True)), item)
                 for vec, item in zip(self.vectors, self.corpus, strict=True)),
                key=lambda pair: -pair[0],
            )[: payload["top"]]
            value = [
                {"id": cid, "source": src, "chunk_index": idx, "content": text,
                 "@search.score": 1 / (2 - score)}
                for score, (cid, src, idx, text) in scored
            ]
            return http_json({"value": value})
        if target.split("?")[0].endswith("/chat/completions"):
            system, user = (m["content"] for m in payload["messages"])
            with self._lock:
                self.chats.append(
                    {"system": system, "user": user, "max_tokens": payload.get("max_tokens")}
                )
            if user == PROBE_USER_PROMPT:
                content = "OK"
            elif callable(self.chat_content):
                content = self.chat_content(user)
            elif self.chat_content is not None:
                content = self.chat_content
            else:
                content = ExtractiveChatProvider(NO_ANSWER_TEXT).complete(system, user)
            choice = {"finish_reason": "stop", "message": {"content": content}}
            return http_json({"choices": [choice]})
        return http_json({"error": "unknown"}, status=404)


@pytest.fixture
def azure() -> FakeAzure:
    return FakeAzure()


def connection(fields: dict[str, str] | None = None) -> LiveConnection:
    return LiveConnection.from_fields(**(fields or FIELDS))


def search_transport(azure: FakeAzure, limits: LiveLimits | None = None) -> PinnedTransport:
    conn = connection()
    lim = limits or LiveLimits()
    return PinnedTransport(
        SEARCH_HOST, SEARCH_KEY, search_targets(conn),
        operation_deadline=Deadline(lim.operation_deadline_seconds), limits=lim,
        resolver=azure.resolve, connector=azure.connect, tls_context=azure.context(),
    )


SEARCH_URL = f"https://{SEARCH_HOST}{next(iter(search_targets(connection())))}"
SEARCH_PAYLOAD = {
    "select": "id", "top": 1,
    "vectorQueries": [{"kind": "vector", "vector": HashingEmbeddingProvider().embed(["q"])[0]}],
}


# -- connection contract -----------------------------------------------------------------


def test_valid_connection_masks_keys_everywhere() -> None:
    conn = connection()
    for text in (repr(conn), str(conn), json.dumps(conn.resources())):
        assert SEARCH_KEY not in text and OPENAI_KEY not in text
    assert conn.search_host == SEARCH_HOST and conn.openai_host == OPENAI_HOST
    assert connection({**FIELDS, "search_endpoint": f"https://{SEARCH_HOST}:443/"}).search_host


@pytest.mark.parametrize(
    "field_name,value",
    [
        ("search_endpoint", f"http://{SEARCH_HOST}"),
        ("search_endpoint", "https://Contoso-search.search.windows.net"),
        ("search_endpoint", f"https://{SEARCH_HOST}:444"),
        ("search_endpoint", f"https://{SEARCH_HOST}:0"),
        ("search_endpoint", "https://20.42.73.10"),
        ("search_endpoint", "https://[2603:1030::1]"),
        ("search_endpoint", f"https://{SEARCH_HOST}.evil.example"),
        ("search_endpoint", "https://contoso-search.windows.net"),
        ("search_endpoint", "https://contososearch.windows.net"),
        ("search_endpoint", "https://evil.example"),
        ("search_endpoint", f"https://{SEARCH_HOST}."),
        ("search_endpoint", f"https://{SEARCH_HOST}/indexes"),
        ("search_endpoint", f"https://{SEARCH_HOST}/?x=1"),
        ("search_endpoint", f"https://{SEARCH_HOST}#frag"),
        ("search_endpoint", f"https://user@{SEARCH_HOST}"),
        ("search_endpoint", f"https://{SEARCH_HOST} "),
        ("search_endpoint", "https://contosö.search.windows.net"),
        ("search_endpoint", f"https://{OPENAI_HOST}"),
        ("search_endpoint", "https://" + "a" * 64 + ".search.windows.net"),
        ("search_endpoint", ""),
        ("openai_endpoint", f"https://{SEARCH_HOST}"),
        ("openai_endpoint", "https://contoso.openai.azure.com.cn"),
        ("openai_endpoint", "https://contoso.services.ai.azure.com"),
        ("openai_endpoint", "https://contoso.openai.azure.com\\@evil"),
        ("search_index", "../secrets"),
        ("search_index", "a/b"),
        ("search_index", "UPPER"),
        ("search_index", "-lead"),
        ("embedding_deployment", ".."),
        ("embedding_deployment", "a/b"),
        ("chat_deployment", "a..b"),
        ("chat_deployment", "space here"),
        ("chat_deployment", "x" * 65),
        ("vector_field", "1vector"),
        ("vector_field", "content-vector"),
        ("search_query_key", "short"),
        ("search_query_key", "key with spaces in it!!"),
        ("openai_api_key", "kéy-non-ascii-0123456789"),
        ("openai_api_key", " " + OPENAI_KEY),
    ],
)
def test_invalid_connection_fields_fail_closed(field_name: str, value: str) -> None:
    with pytest.raises(EndpointRejectedError) as caught:
        connection({**FIELDS, field_name: value})
    assert value not in str(caught.value) or not value


def test_canonical_binding_is_unambiguous_and_key_exact() -> None:
    base = connection().canonical()
    shifted = connection({**FIELDS, "search_index": "kb-indexa", "embedding_deployment": "ext"})
    assert base != shifted.canonical()
    for name in ("search_query_key", "openai_api_key"):
        changed = connection({**FIELDS, name: FIELDS[name] + "X"})
        assert changed.canonical() != base


# -- address vetting ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254",
        "100.64.0.1", "0.0.0.0", "224.0.0.1",  # noqa: S104 - an address under test "239.255.255.250", "240.0.0.1",
        "255.255.255.255", "168.63.129.16", "192.0.2.1", "198.18.0.1", "198.51.100.7",
        "203.0.113.9", "192.0.0.8", "::1", "::", "fe80::1", "fc00::1", "fd12::1", "ff02::1",
        "::ffff:10.0.0.1", "::ffff:20.42.73.10", "64:ff9b::a00:1", "2002:a00:1::1",
        "2001:db8::1", "2001::1", "fec0::1", "20.42.73.10%eth0", "not-an-ip", "",
    ],
)
def test_unsafe_addresses_are_rejected(address: str) -> None:
    assert is_safe_address(address) is False


@pytest.mark.parametrize("address", ["20.42.73.10", "52.239.1.1", "2603:1030::1"])
def test_public_addresses_are_accepted(address: str) -> None:
    assert is_safe_address(address) is True


# -- pinned transport ---------------------------------------------------------------------


def test_transport_pins_the_vetted_ip_and_verifies_tls_for_the_hostname(
    azure: FakeAzure, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("https_proxy", "http://proxy.invalid:3128")
    transport = search_transport(azure)
    assert transport(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)["value"]
    assert azure.resolutions == [SEARCH_HOST]
    assert azure.connections == [(PUBLIC_IP, 443)]
    assert azure.handshakes == [SEARCH_HOST]
    request = azure.requests[0]
    assert request["headers"]["Host"] == SEARCH_HOST and request["api_key"] == SEARCH_KEY
    assert SEARCH_KEY not in repr(transport)


def test_dns_answer_is_resolved_once_and_never_re_resolved(azure: FakeAzure) -> None:
    transport = search_transport(azure)
    transport(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    azure.dns[SEARCH_HOST] = ["127.0.0.1"]
    with pytest.raises(LiveProviderError) as caught:
        transport(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "dns_rejected"
    assert azure.resolutions == [SEARCH_HOST, SEARCH_HOST]
    assert azure.connections == [(PUBLIC_IP, 443)]


@pytest.mark.parametrize(
    "answers",
    [["10.0.0.5"], [PUBLIC_IP, "10.0.0.5"], ["169.254.169.254"], ["::ffff:20.42.73.10"], []],
)
def test_unsafe_or_mixed_dns_answers_never_connect(azure: FakeAzure, answers: list[str]) -> None:
    azure.dns[SEARCH_HOST] = answers
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "dns_rejected"
    assert azure.connections == []


def test_tls_context_must_verify_and_failures_are_categorized(azure: FakeAzure) -> None:
    default = PinnedTransport(
        SEARCH_HOST, SEARCH_KEY, frozenset(), operation_deadline=Deadline(5), limits=LiveLimits()
    )
    assert default._context.check_hostname is True
    assert default._context.verify_mode == ssl.CERT_REQUIRED
    insecure = ssl.create_default_context()
    insecure.check_hostname = False
    insecure.verify_mode = ssl.CERT_NONE
    with pytest.raises(ValueError, match="verification"):
        PinnedTransport(
            SEARCH_HOST, SEARCH_KEY, frozenset(), operation_deadline=Deadline(5),
            limits=LiveLimits(), tls_context=insecure,
        )
    azure.tls_failure = True
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "tls_failed"


@pytest.mark.parametrize(
    "url,headers",
    [
        (f"https://{OPENAI_HOST}/indexes/kb-index/docs/search?api-version=2024-07-01",
         {"api-key": SEARCH_KEY}),
        (SEARCH_URL, {"api-key": OPENAI_KEY}),
        (SEARCH_URL, {"api-key": SEARCH_KEY, "X-Extra": "1"}),
        (SEARCH_URL, {}),
        (SEARCH_URL.replace("/search?", "/index?"), {"api-key": SEARCH_KEY}),
        (SEARCH_URL.replace("2024-07-01", "2099-01-01"), {"api-key": SEARCH_KEY}),
        (SEARCH_URL.replace("kb-index", "kb-index%2F..%2Fother"), {"api-key": SEARCH_KEY}),
        (SEARCH_URL.replace("https://", "http://"), {"api-key": SEARCH_KEY}),
        (SEARCH_URL.replace(SEARCH_HOST, SEARCH_HOST + ":8443"), {"api-key": SEARCH_KEY}),
        (SEARCH_URL + "#x", {"api-key": SEARCH_KEY}),
        (f"https://{SEARCH_HOST}/indexes/kb-index", {"api-key": SEARCH_KEY}),
    ],
)
def test_wrong_destination_operation_or_key_is_rejected_before_any_network(
    azure: FakeAzure, url: str, headers: dict[str, str]
) -> None:
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(url, headers, SEARCH_PAYLOAD)
    assert caught.value.category == "operation_rejected"
    assert azure.resolutions == [] and azure.requests == []


@pytest.mark.parametrize(
    "status,category",
    [(301, "redirect_rejected"), (302, "redirect_rejected"), (307, "redirect_rejected"),
     (400, "bad_request"), (401, "auth_failed"), (403, "auth_failed"), (404, "not_found"),
     (429, "throttled"), (500, "upstream_error"), (503, "upstream_error")],
)
def test_http_failures_are_categorized_without_following_or_retrying(
    azure: FakeAzure, status: int, category: str
) -> None:
    body = json.dumps({"error": {"message": f"leaked {SEARCH_KEY}"}}).encode()
    azure.override = lambda _s, _h, _t: http_bytes(
        body, status=status, extra="Location: https://evil.example/\r\n"
    )
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == category
    assert SEARCH_KEY not in str(caught.value) and "evil" not in str(caught.value)
    assert len(azure.requests) == 1 and len(azure.connections) == 1


@pytest.mark.parametrize(
    "response",
    [
        http_bytes(b"<html>hi</html>", content_type="text/html"),
        http_bytes(b"[1, 2]"),
        http_bytes(b"{not json"),
        http_bytes(b"{}", extra="Content-Length: abc\r\n", length=False),
    ],
)
def test_unsupported_responses_are_rejected(azure: FakeAzure, response: bytes) -> None:
    azure.override = lambda _s, _h, _t: response
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category in {"invalid_response", "network_error"}


@pytest.mark.parametrize("declared", [True, False])
def test_oversized_responses_are_rejected(azure: FakeAzure, declared: bool) -> None:
    limits = LiveLimits(max_response_bytes=1024)
    body = b'{"value": "' + b"a" * 2048 + b'"}'
    azure.override = lambda _s, _h, _t: http_bytes(body, length=declared)
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure, limits)(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "response_too_large"


def test_oversized_requests_never_reach_the_network(azure: FakeAzure) -> None:
    payload = {**SEARCH_PAYLOAD, "pad": "x" * (256 * 1024)}
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(SEARCH_URL, {"api-key": SEARCH_KEY}, payload)
    assert caught.value.category == "request_too_large" and azure.resolutions == []


@pytest.mark.parametrize("phase", ["headers", "body"])
def test_slow_drip_responses_hit_the_total_deadline(azure: FakeAzure, phase: str) -> None:
    limits = LiveLimits(call_deadline_seconds=0.4)
    if phase == "headers":
        azure.override = lambda sock, _h, _t: DripRaw(sock, b"HTTP/1.1 200 OK\r\nX-Pad: aaaa")
    else:
        head = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n"

        class HeadThenDrip(DripRaw):
            def readinto(self, buffer: bytearray | memoryview) -> int:
                if self.position < len(head):
                    buffer[0] = head[self.position]
                    self.position += 1
                    return 1
                return super().readinto(buffer)

        azure.override = lambda sock, _h, _t: HeadThenDrip(sock, b"[")
    started = time.monotonic()
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure, limits)(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "timeout"
    assert time.monotonic() - started < 3


def test_connect_timeout_is_categorized_without_retry(azure: FakeAzure) -> None:
    def refuse(address: tuple[str, int], _timeout: float) -> FakeRawSocket:
        azure.connections.append(address)
        raise TimeoutError("connect timed out")

    azure.connect = refuse  # type: ignore[method-assign]
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "timeout" and len(azure.connections) == 1


def test_expired_operation_deadline_stops_before_any_network(azure: FakeAzure) -> None:
    conn = connection()
    transport = PinnedTransport(
        SEARCH_HOST, SEARCH_KEY, search_targets(conn), operation_deadline=Deadline(-1),
        limits=LiveLimits(), resolver=azure.resolve, connector=azure.connect,
        tls_context=azure.context(),
    )
    with pytest.raises(LiveProviderError) as caught:
        transport(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "timeout" and azure.resolutions == []


def test_bounded_resolver_times_out_and_caps_abandoned_lookups() -> None:
    release = threading.Event()

    def hang(_host: str) -> list[str]:
        release.wait(5)
        return [PUBLIC_IP]

    resolver = BoundedResolver(hang, max_pending=1)
    started = time.monotonic()
    with pytest.raises(LiveProviderError) as first:
        resolver(SEARCH_HOST, 0.2)
    assert first.value.category == "timeout" and time.monotonic() - started < 2
    with pytest.raises(LiveProviderError) as second:
        resolver(SEARCH_HOST, 1.0)
    assert second.value.category == "dns_busy"
    release.set()
    time.sleep(0.2)
    assert BoundedResolver(lambda _h: [PUBLIC_IP])(SEARCH_HOST, 1.0) == [PUBLIC_IP]


def test_dns_timeout_inside_transport(azure: FakeAzure) -> None:
    release = threading.Event()
    resolver = BoundedResolver(lambda _h: (release.wait(5), [PUBLIC_IP])[1], max_pending=1)
    conn = connection()
    transport = PinnedTransport(
        SEARCH_HOST, SEARCH_KEY, search_targets(conn), operation_deadline=Deadline(60),
        limits=LiveLimits(connect_timeout_seconds=0.2), resolver=resolver,
        connector=azure.connect, tls_context=azure.context(),
    )
    with pytest.raises(LiveProviderError) as caught:
        transport(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "timeout" and azure.connections == []
    release.set()


# -- read-only, request-scoped pipeline ---------------------------------------------------


def test_live_pipeline_is_read_only_at_both_layers(azure: FakeAzure) -> None:
    live = build_live_pipeline(connection(), Deadline(60), azure.factory())
    assert isinstance(live.pipeline.index, ReadOnlySearchIndex)
    with pytest.raises(LiveOperationNotPermittedError):
        live.pipeline.index.upsert([], [])
    index_url = SEARCH_URL.replace("/docs/search?", "/docs/index?")
    with pytest.raises(LiveProviderError) as caught:
        search_transport(azure)(index_url, {"api-key": SEARCH_KEY}, {"value": []})
    assert caught.value.category == "operation_rejected" and azure.requests == []
    with pytest.raises(LiveOperationNotPermittedError):
        live.pipeline.ingest([Document("a.md", "Some document text.")])
    assert azure.count("/docs/") == 0  # the write never reached Search


def test_each_key_only_reaches_its_own_host(azure: FakeAzure) -> None:
    gateway = azure.gateway()
    grant = gateway.validate(connection(), None)
    gateway.run(
        grant.session_handle, grant.authorization, connection(), lambda p: p.answer(QUESTION)
    )
    assert azure.requests
    for request in azure.requests:
        expected = SEARCH_KEY if request["host"] == SEARCH_HOST else OPENAI_KEY
        assert request["api_key"] == expected
        assert request["host"] in (SEARCH_HOST, OPENAI_HOST)


def test_operation_call_counts_are_bounded(azure: FakeAzure) -> None:
    service = build_service(ENABLED)
    service.live = azure.gateway()
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    assert (azure.count("/embeddings"), azure.count("/docs/search"), azure.count("/chat/")) == (
        1, 1, 1
    )
    args = (FIELDS, grant.session_handle, grant.authorization, QUESTION)
    expectations = [
        (service.live_ask, (1, 1, 1)),
        (service.live_agent, (1, 1, 1)),
        (service.live_orchestrate, (2, 2, 1)),
    ]
    for method, counts in expectations:
        azure.requests.clear()
        view, _info = method(*args, consent=True, cost_acknowledged=True)
        assert view.mode == "LIVE"
        assert (
            azure.count("/embeddings"), azure.count("/docs/search"), azure.count("/chat/")
        ) == counts, method.__name__
        sequence = ["/embeddings", "/docs/search"] * counts[0] + ["/chat/"]
        assert all(
            part in request["target"]
            for part, request in zip(sequence, azure.requests, strict=True)
        ), method.__name__


def test_live_results_are_grounded_and_honestly_labelled(azure: FakeAzure) -> None:
    service = build_service(ENABLED)
    service.live = azure.gateway()
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    args = (FIELDS, grant.session_handle, grant.authorization, QUESTION)
    answer, info = service.live_ask(*args, consent=True, cost_acknowledged=True)
    assert answer.mode == "LIVE" and answer.grounded and "30 days" in answer.text
    assert [c.source for c in answer.citations] == ["refund_policy.md"]
    assert info.operations_remaining == 18
    agent, _ = service.live_agent(*args, consent=True, cost_acknowledged=True)
    assert agent.stop_reason == "final_answer" and agent.tool_calls == 1 and agent.mode == "LIVE"
    orchestration, _ = service.live_orchestrate(*args, consent=True, cost_acknowledged=True)
    assert orchestration.outcome == "verified_answer" and orchestration.mode == "LIVE"
    assert orchestration.error == "" and orchestration.retrieval_failure == ""
    assert service.evaluation().evidence_label == "OFFLINE"


def test_conservative_verifier_withholds_live_paraphrases(azure: FakeAzure) -> None:
    service = build_service(ENABLED)
    service.live = azure.gateway()
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    azure.chat_content = "Refunds are available for about a month after buying. [1]"
    view, _ = service.live_orchestrate(
        FIELDS, grant.session_handle, grant.authorization, QUESTION,
        consent=True, cost_acknowledged=True,
    )
    assert view.outcome != "verified_answer" and view.answer is None
    assert view.retrieval_failure == ""  # a verifier rejection is not a retrieval failure


REFUND_SENTENCE = "Customers may request a full refund within 30 days of purchase."
ONBOARDING_SENTENCE = "New hires receive their equipment on the first day."


def _source_number(user_prompt: str, source: str) -> int:
    """Return the number the generation prompt printed for ``source``."""
    numbers = [
        int(line[1:line.index("]")]) for line in user_prompt.splitlines()
        if line.startswith("[") and f"] source={source} " in line
    ]
    assert len(numbers) == 1, user_prompt
    return numbers[0]


def test_live_quote_request_uses_the_citation_prompt_for_ask_and_agent(azure: FakeAzure) -> None:
    assert ORCHESTRATION_SYSTEM_PROMPT.startswith(f"{SYSTEM_PROMPT}\n")
    assert LIVE_CITED_SYSTEM_PROMPT.startswith(f"{SYSTEM_PROMPT}\n")
    assert "Include the citation even if" in LIVE_CITED_SYSTEM_PROMPT
    service = build_service(ENABLED)
    service.live = azure.gateway()
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    question = (
        "According to the refund policy, quote the complete sentence that states how many "
        "days customers have to request a full refund."
    )
    azure.chat_content = lambda prompt: (
        f"{REFUND_SENTENCE} [{_source_number(prompt, 'refund_policy.md')}]"
    )
    args = (FIELDS, grant.session_handle, grant.authorization, question)
    answer, _ = service.live_ask(*args, consent=True, cost_acknowledged=True)
    agent, _ = service.live_agent(*args, consent=True, cost_acknowledged=True)
    orchestration, _ = service.live_orchestrate(*args, consent=True, cost_acknowledged=True)
    assert answer.grounded
    assert [(c.source, c.chunk_index) for c in answer.citations] == [("refund_policy.md", 0)]
    assert agent.stop_reason == "final_answer" and agent.tool_calls == 1
    assert agent.answer == answer
    assert orchestration.outcome == "verified_answer"
    assert [c["system"] for c in azure.chats] == [
        PROBE_SYSTEM_PROMPT,
        LIVE_CITED_SYSTEM_PROMPT,
        LIVE_CITED_SYSTEM_PROMPT,
        ORCHESTRATION_SYSTEM_PROMPT,
    ]
    assert [c["max_tokens"] for c in azure.chats] == [16, 500, 500, 500]
    assert azure.count("/embeddings") == azure.count("/docs/search") == 5
    # Same question, same retrieval: the numbered source context is unchanged.
    assert azure.chats[1]["user"] == azure.chats[2]["user"] == azure.chats[3]["user"]
    assert azure.chats[3]["user"].startswith("Sources:\n\n[1] source=")


@pytest.mark.parametrize("reply", [REFUND_SENTENCE, f"{REFUND_SENTENCE} [999]"])
def test_live_ask_and_agent_still_withhold_answers_with_invalid_citations(
    azure: FakeAzure, reply: str,
) -> None:
    service = build_service(ENABLED)
    service.live = azure.gateway()
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    azure.chat_content = reply
    args = (FIELDS, grant.session_handle, grant.authorization, QUESTION)
    with pytest.raises(CitationError):
        service.live_ask(*args, consent=True, cost_acknowledged=True)
    agent, _ = service.live_agent(*args, consent=True, cost_acknowledged=True)
    assert agent.stop_reason == "tool_error" and agent.tool_calls == 1
    assert agent.answer is None
    assert [c["system"] for c in azure.chats] == [
        PROBE_SYSTEM_PROMPT, LIVE_CITED_SYSTEM_PROMPT, LIVE_CITED_SYSTEM_PROMPT,
    ]
    assert azure.count("/embeddings") == azure.count("/docs/search") == 3


@pytest.mark.parametrize(
    ("reply", "outcome", "detail"),
    [
        # Verbatim sentence with the printed source number: accepted and re-numbered [1].
        ("{s} [{n}]", "verified_answer", "supported"),
        # A non-first source ([2] in the prompt) is accepted and re-numbered [1].
        ("New hires receive their equipment on the first day. [{o}]", "verified_answer",
         "supported"),
        ("{s}", "retrieval_failed", "answer_with_citations: citation_error"),
        ("{s} [9]", "retrieval_failed", "answer_with_citations: citation_error"),
        ("{s} [0]", "retrieval_failed", "answer_with_citations: citation_error"),
        ("{s} [{n}] [9]", "retrieval_failed", "answer_with_citations: citation_error"),
        ("Customers may request a full refund within 30 days. [{n}]", "rejected",
         "unsupported_claim"),
        ("{s} [{n}] Customers may request a full refund within 30 days. [{n}]", "rejected",
         "marker_mismatch"),
    ],
)
def test_orchestration_generation_contract_keeps_parser_and_verifier_strict(
    azure: FakeAzure, reply: str, outcome: str, detail: str
) -> None:
    service = build_service(ENABLED)
    service.live = azure.gateway()
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    azure.requests.clear()
    azure.chat_content = lambda user: reply.format(
        s=REFUND_SENTENCE, n=_source_number(user, "refund_policy.md"),
        o=_source_number(user, "onboarding_guide.md"),
    )
    view, _ = service.live_orchestrate(
        FIELDS, grant.session_handle, grant.authorization, QUESTION,
        consent=True, cost_acknowledged=True,
    )
    assert azure.chats[-1]["system"] == ORCHESTRATION_SYSTEM_PROMPT
    assert (azure.count("/embeddings"), azure.count("/docs/search"), azure.count("/chat/")) == (
        2, 2, 1
    )
    assert view.outcome == outcome
    if outcome == "verified_answer":
        cited = "onboarding_guide.md" if "{o}" in reply else "refund_policy.md"
        sentence = ONBOARDING_SENTENCE if "{o}" in reply else REFUND_SENTENCE
        assert view.verification_outcome == detail and view.retrieval_failure == ""
        assert view.answer is not None and view.answer.text == f"{sentence} [1]"
        assert [(c.marker, c.source) for c in view.answer.citations] == [(1, cited)]
    elif outcome == "retrieval_failed":
        assert view.retrieval_failure == detail and view.answer is None
        assert view.verification_outcome == "skipped"
    else:
        assert view.verification_outcome == detail and view.answer is None
        assert view.retrieval_failure == ""


def test_orchestration_renumbers_the_second_refund_source_without_losing_chunk_identity(
    azure: FakeAzure,
) -> None:
    service = build_service(ENABLED)
    service.live = azure.gateway()
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    azure.requests.clear()
    onboarding, refund = azure.corpus[2], azure.corpus[0]
    hits = [
        {"id": cid, "source": source, "chunk_index": index, "content": content,
         "@search.score": score}
        for (cid, source, index, content), score in ((onboarding, 0.9), (refund, 0.8))
    ]
    azure.override = lambda _sock, _host, target: (
        http_json({"value": hits}) if "/docs/search" in target else None
    )
    azure.chat_content = f"{REFUND_SENTENCE} [2]"
    view, _ = service.live_orchestrate(
        FIELDS, grant.session_handle, grant.authorization, QUESTION,
        consent=True, cost_acknowledged=True,
    )
    assert _source_number(azure.chats[-1]["user"], "refund_policy.md") == 2
    assert view.outcome == "verified_answer" and view.verification_outcome == "supported"
    assert view.answer is not None and view.answer.text == f"{REFUND_SENTENCE} [1]"
    assert [(c.marker, c.source, c.chunk_id, c.chunk_index) for c in view.answer.citations] == [
        (1, refund[1], refund[0], refund[2])
    ]
    assert (azure.count("/embeddings"), azure.count("/docs/search"), azure.count("/chat/")) == (
        2, 2, 1
    )


# -- authorization, revocation and session limits -----------------------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_authorization_binds_session_connection_and_keys(azure: FakeAzure) -> None:
    gateway = azure.gateway()
    grant = gateway.validate(connection(), None)
    assert SEARCH_KEY not in grant.authorization and OPENAI_KEY not in grant.authorization
    assert gateway.authority.verify(grant.session_handle, grant.authorization, connection())
    for name, value in [
        ("search_query_key", SEARCH_KEY + "x"), ("openai_api_key", OPENAI_KEY[:-1] + "Z"),
        ("search_index", "kb-other"), ("chat_deployment", "gpt-other"),
        ("vector_field", "other_vector"), ("search_endpoint", "https://other.search.windows.net"),
    ]:
        with pytest.raises(AuthorizationError):
            gateway.authority.verify(
                grant.session_handle, grant.authorization, connection({**FIELDS, name: value})
            )


def test_tampered_substituted_and_foreign_tokens_fail(azure: FakeAzure) -> None:
    gateway = azure.gateway()
    first = gateway.validate(connection(), None)
    second = gateway.validate(connection(), None)
    header, tag = first.authorization.split(".")
    flipped = header[:-2] + ("A" if header[-2] != "A" else "B") + header[-1]
    bad_tag = tag[:-1] + ("A" if tag[-1] != "A" else "B")
    for handle, token in [
        (first.session_handle, f"{flipped}.{tag}"),
        (first.session_handle, f"{header}.{bad_tag}"),
        (first.session_handle, second.authorization),
        (second.session_handle, first.authorization),
        (first.session_handle, "garbage"),
        (first.session_handle, "a.b.c"),
        ("forged.handle", first.authorization),
    ]:
        with pytest.raises(AuthorizationError):
            gateway.authority.verify(handle, token, connection())
    restarted = azure.gateway()
    with pytest.raises(AuthorizationError):
        restarted.authority.verify(first.session_handle, first.authorization, connection())


def test_revocation_and_revalidation_invalidate_old_tokens(azure: FakeAzure) -> None:
    gateway = azure.gateway()
    grant = gateway.validate(connection(), None)
    requests_before = len(azure.requests)
    gateway.revoke(grant.session_handle)
    gateway.revoke(grant.session_handle)  # idempotent
    assert len(azure.requests) == requests_before  # revocation never calls Azure
    with pytest.raises(AuthorizationError):
        gateway.run(grant.session_handle, grant.authorization, connection(), lambda p: None)
    renewed = gateway.validate(connection(), grant.session_handle)
    assert renewed.session_handle == grant.session_handle
    superseding = gateway.validate(connection(), renewed.session_handle)
    with pytest.raises(AuthorizationError):
        gateway.authority.verify(renewed.session_handle, renewed.authorization, connection())
    assert gateway.authority.verify(
        superseding.session_handle, superseding.authorization, connection()
    )
    with pytest.raises(AuthorizationError):
        gateway.revoke("not-a-handle")


def test_expiry_rules(azure: FakeAzure) -> None:
    clock = Clock()
    gateway = azure.gateway(clock=clock)
    grant = gateway.validate(connection(), None)
    clock.now += 901  # idle beyond 15 minutes
    with pytest.raises(AuthorizationError) as idle:
        gateway.authority.verify(grant.session_handle, grant.authorization, connection())
    assert idle.value.code == "authorization_expired"
    grant = gateway.validate(connection(), grant.session_handle)  # issued at t=1901
    session_id = gateway.authority._session_from_handle(grant.session_handle)
    for _ in range(3):  # stay active (never idle), but outlive the 30-minute token
        clock.now += 610
        with gateway.authority.admit(session_id):
            pass
    with pytest.raises(AuthorizationError) as stale:
        gateway.authority.verify(grant.session_handle, grant.authorization, connection())
    assert stale.value.code == "authorization_expired"
    clock.now = 1000 + 3600
    with pytest.raises(AuthorizationError) as gone:
        gateway.validate(connection(), grant.session_handle)
    assert gone.value.code == "session_expired"


def test_session_budget_is_server_enforced_and_survives_revalidation(azure: FakeAzure) -> None:
    clock = Clock()
    limits = LiveLimits(session_operations=3, session_lifetime_seconds=10_000)
    gateway = azure.gateway(limits, clock)
    grant = gateway.validate(connection(), None)
    for _ in range(2):
        gateway.run(grant.session_handle, grant.authorization, connection(), lambda p: None)
    with pytest.raises(LiveCapacityError) as exhausted:
        gateway.run(grant.session_handle, grant.authorization, connection(), lambda p: None)
    assert exhausted.value.code == "live_session_budget"
    with pytest.raises(LiveCapacityError):
        gateway.validate(connection(), grant.session_handle)  # revalidation cannot reset it
    gateway.revoke(grant.session_handle)  # revocation still works when exhausted
    clock.now += 3601
    renewed = gateway.validate(connection(), grant.session_handle)
    assert renewed.session.operations_remaining == 2


def test_process_window_and_capacity_fail_closed(azure: FakeAzure) -> None:
    clock = Clock()
    limits = LiveLimits(process_operations=2, max_sessions=2)
    gateway = azure.gateway(limits, clock)
    gateway.validate(connection(), None)
    gateway.validate(connection(), None)
    with pytest.raises(LiveCapacityError) as full:
        gateway.validate(connection(), None)
    assert full.value.code == "live_capacity"
    clock.now += 61
    session = gateway.authority._sessions
    first_handle = gateway.authority.handle_for(next(iter(session)))
    gateway.validate(connection(), first_handle)
    gateway.validate(connection(), first_handle)
    with pytest.raises(LiveCapacityError) as limited:
        gateway.validate(connection(), first_handle)
    assert limited.value.code == "live_rate_limited"
    clock.now += 3601
    assert gateway.validate(connection(), None).session_handle  # expired records cleaned up


def test_concurrent_admission_is_exact_and_thread_safe(azure: FakeAzure) -> None:
    limits = LiveLimits(max_concurrent=64, session_operations=10, process_operations=1000)
    gateway = azure.gateway(limits)
    grant = gateway.validate(connection(), None)

    def attempt(_index: int) -> bool:
        try:
            gateway.run(grant.session_handle, grant.authorization, connection(), lambda p: None)
        except LiveCapacityError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(attempt, range(48)))
    assert sum(results) == 9  # 10 per session, one used by validation


def test_concurrency_slots_release_and_offline_stays_available(azure: FakeAzure) -> None:
    limits = LiveLimits(max_concurrent=2)
    service = build_service(ENABLED)
    service.live = azure.gateway(limits)
    grant = service.live_validate(FIELDS, None, consent=True, cost_acknowledged=True)
    azure.gate = threading.Event()
    args = (FIELDS, grant.session_handle, grant.authorization, QUESTION)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(service.live_ask, *args, consent=True, cost_acknowledged=True)
            for _ in range(2)
        ]
        assert azure.entered.acquire(timeout=5) and azure.entered.acquire(timeout=5)
        with pytest.raises(LiveCapacityError) as busy:
            service.live_ask(*args, consent=True, cost_acknowledged=True)
        assert busy.value.code == "live_busy"
        started = time.monotonic()
        offline = service.ask(QUESTION)
        assert offline.mode == "OFFLINE" and time.monotonic() - started < 2
        azure.gate.set()
        assert all(f.result(timeout=10)[0].mode == "LIVE" for f in futures)
    azure.gate = None
    azure.override = lambda _s, _h, _t: http_json({}, status=500)
    for _ in range(3):  # failures release their slots
        with pytest.raises(LiveProviderError):
            service.live_ask(*args, consent=True, cost_acknowledged=True)


def test_operation_deadline_spans_provider_calls(azure: FakeAzure) -> None:
    limits = LiveLimits(operation_deadline_seconds=0.3)
    gateway = azure.gateway(limits)
    session, generation = gateway.authority.open_session(None)
    token = gateway.authority.issue(session, generation, connection())
    handle = gateway.authority.handle_for(session)

    def slow(sock: FakeTLSSocket, _h: str, _t: str) -> None:
        time.sleep(0.2)

    azure.override = slow
    started = time.monotonic()
    with pytest.raises(LiveProviderError) as caught:
        gateway.run(handle, token, connection(), lambda p: p.answer(QUESTION))
    assert caught.value.category == "timeout" and time.monotonic() - started < 3


def test_revoked_inflight_validation_cannot_issue_a_grant(azure: FakeAzure) -> None:
    gateway = azure.gateway()
    grant = gateway.validate(connection(), None)
    entered = threading.Event()
    released = threading.Event()

    def pause(_sock: FakeTLSSocket, _host: str, _target: str) -> None:
        entered.set()
        assert released.wait(5)

    azure.override = pause
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(gateway.validate, connection(), grant.session_handle)
        try:
            assert entered.wait(5)
            gateway.revoke(grant.session_handle)
        finally:
            released.set()
        with pytest.raises(AuthorizationError):
            future.result(timeout=5)
    with pytest.raises(AuthorizationError):
        gateway.authority.verify(grant.session_handle, grant.authorization, connection())
    assert grant.authorization not in repr(grant) and grant.session_handle not in repr(grant)


def test_tls_watchdog_owns_socket_during_handshake(
    azure: FakeAzure, monkeypatch: pytest.MonkeyPatch,
) -> None:
    interrupted = threading.Event()
    closed = threading.Event()

    def wait_for_shutdown(_sock: FakeTLSSocket) -> None:
        assert interrupted.wait(3)
        raise OSError("handshake interrupted")

    monkeypatch.setattr(FakeTLSSocket, "do_handshake", wait_for_shutdown)
    monkeypatch.setattr(FakeTLSSocket, "shutdown", lambda *_: interrupted.set())
    monkeypatch.setattr(FakeTLSSocket, "close", lambda *_: closed.set())
    gateway = azure.gateway(LiveLimits(call_deadline_seconds=0.1))
    with pytest.raises(LiveProviderError) as caught:
        gateway.validate(connection(), None)
    assert caught.value.category == "timeout"
    assert interrupted.is_set() and closed.is_set()
    assert not azure.requests


def test_watchdog_abort_is_a_timeout_even_with_a_coarse_clock(
    azure: FakeAzure, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Windows time.monotonic ticks every ~15.6 ms, so right after the watchdog fires the
    # transport's clock can still read just before the deadline. A frozen clock is the
    # limiting case: the watchdog still fires on real time, but the clock never expires.
    interrupted = threading.Event()

    def wait_for_shutdown(_sock: FakeTLSSocket) -> None:
        assert interrupted.wait(3)
        raise OSError("handshake interrupted")

    monkeypatch.setattr(FakeTLSSocket, "do_handshake", wait_for_shutdown)
    monkeypatch.setattr(FakeTLSSocket, "shutdown", lambda *_: interrupted.set())
    frozen = time.monotonic()
    limits = LiveLimits(call_deadline_seconds=0.1)
    transport = PinnedTransport(
        SEARCH_HOST, SEARCH_KEY, search_targets(connection()),
        operation_deadline=Deadline(5), limits=limits, resolver=azure.resolve,
        connector=azure.connect, tls_context=azure.context(), clock=lambda: frozen,
    )
    with pytest.raises(LiveProviderError) as caught:
        transport(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "timeout"
    assert interrupted.is_set() and not azure.requests


def test_deadline_abort_rejects_a_close_delimited_eof_with_valid_json(
    azure: FakeAzure, monkeypatch: pytest.MonkeyPatch,
) -> None:
    interrupted = threading.Event()

    class DeadlineReader(io.BytesIO):
        def read(self, size: int = -1) -> bytes:
            assert interrupted.wait(3)
            return super().read(size)

    response = (
        b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
        b'Connection: close\r\n\r\n{"value":[]}'
    )
    monkeypatch.setattr(FakeTLSSocket, "makefile", lambda *_: DeadlineReader(response))
    monkeypatch.setattr(FakeTLSSocket, "shutdown", lambda *_: interrupted.set())
    frozen = time.monotonic()
    transport = PinnedTransport(
        SEARCH_HOST, SEARCH_KEY, search_targets(connection()),
        operation_deadline=Deadline(5), limits=LiveLimits(call_deadline_seconds=0.1),
        resolver=azure.resolve, connector=azure.connect, tls_context=azure.context(),
        clock=lambda: frozen,
    )
    with pytest.raises(LiveProviderError) as caught:
        transport(SEARCH_URL, {"api-key": SEARCH_KEY}, SEARCH_PAYLOAD)
    assert caught.value.category == "timeout" and interrupted.is_set()


def test_default_tls_context_verifies_without_key_logging(azure: FakeAzure) -> None:
    con = connection()
    transport = PinnedTransport(
        con.search_host, con.search_query_key, search_targets(con),
        operation_deadline=Deadline(1), limits=LiveLimits(),
        resolver=azure.resolve, connector=azure.connect,
    )
    assert transport._context.check_hostname
    assert transport._context.verify_mode == ssl.CERT_REQUIRED
    assert transport._context.keylog_filename is None


def test_failed_new_validation_does_not_exhaust_session_records(azure: FakeAzure) -> None:
    gateway = azure.gateway(LiveLimits(max_sessions=1, process_operations=2))
    azure.override = lambda *_: http_json({}, status=401)
    with pytest.raises(LiveProviderError):
        gateway.validate(connection(), None)
    azure.override = None
    assert gateway.validate(connection(), None).authorization
    with pytest.raises(LiveCapacityError):
        gateway.validate(connection(), None)


# -- API boundary -------------------------------------------------------------------------


def live_client(
    azure: FakeAzure, limits: LiveLimits | None = None, env: dict[str, str] | None = None
) -> TestClient:
    service = build_service({**ENABLED, **(env or {})})
    service.live = azure.gateway(limits)
    return TestClient(create_app(service), raise_server_exceptions=False)


def validate_body(fields: dict[str, str] | None = None, **extra: object) -> dict[str, object]:
    return {"connection": fields or FIELDS, "consent": True, "cost_acknowledged": True, **extra}


def run_body(grant: dict[str, Any], **extra: object) -> dict[str, object]:
    return {
        **validate_body(), "session_handle": grant["session_handle"],
        "authorization": grant["authorization"], "question": QUESTION, **extra,
    }


LIVE_ROUTES = ("validate", "ask", "agent", "orchestrate", "revoke")


@pytest.mark.parametrize("flag", [None, "false", "", "yes", "TRUE1", "1"])
def test_byok_is_disabled_unless_exactly_true(
    flag: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("provider construction attempted")

    monkeypatch.setattr(byok, "build_live_pipeline", forbidden)
    env = {} if flag is None else {"KNOWLEDGE_RAG_BYOK_ENABLED": flag}
    service = build_service(env)
    assert service.live is None and service.status().byok_enabled is False
    client = TestClient(create_app(service))
    assert client.get("/api/v1/status").json()["byok_enabled"] is False
    for route in LIVE_ROUTES:
        body = {"session_handle": "x"} if route == "revoke" else (
            validate_body() if route == "validate" else run_body(
                {"session_handle": "x", "authorization": "y"}
            )
        )
        response = client.post(f"/api/v1/live/{route}", json=body)
        assert response.status_code == 403 and response.json()["error"]["code"] == "not_permitted"
        assert SEARCH_KEY not in response.text


def test_full_live_flow_over_http(azure: FakeAzure) -> None:
    client = live_client(azure)
    assert client.get("/api/v1/status").json()["byok_enabled"] is True
    grant = client.post("/api/v1/live/validate", json=validate_body()).json()
    assert grant["mode"] == "LIVE" and grant["resources"]["search_host"] == SEARCH_HOST
    assert grant["live_session"]["operations_remaining"] == 19
    ask = client.post("/api/v1/live/ask", json=run_body(grant)).json()
    assert ask["mode"] == "LIVE" and ask["citations"][0]["source"] == "refund_policy.md"
    agent = client.post("/api/v1/live/agent", json=run_body(grant)).json()
    assert agent["stop_reason"] == "final_answer" and agent["tool_calls"] == 1
    orchestration = client.post("/api/v1/live/orchestrate", json=run_body(grant)).json()
    assert orchestration["outcome"] == "verified_answer"
    assert orchestration["live_session"]["operations_remaining"] == 16
    revoke = client.post("/api/v1/live/revoke", json={"session_handle": grant["session_handle"]})
    assert revoke.json() == {"revoked": True}
    replay = client.post("/api/v1/live/ask", json=run_body(grant))
    assert replay.status_code == 403 and replay.json()["error"]["code"] == "authorization_invalid"
    again = client.post("/api/v1/live/revoke", json={"session_handle": grant["session_handle"]})
    assert again.status_code == 200
    offline = client.post("/api/v1/ask", json={"question": QUESTION}).json()
    assert offline["mode"] == "OFFLINE"
    assert client.get("/api/v1/evaluation").json()["evidence_label"] == "OFFLINE"


@pytest.mark.parametrize(
    "body",
    [
        {"connection": FIELDS, "cost_acknowledged": True},
        {"connection": FIELDS, "consent": False, "cost_acknowledged": True},
        {"connection": FIELDS, "consent": True},
        {"connection": FIELDS, "consent": True, "cost_acknowledged": False},
        {"connection": FIELDS, "consent": "true", "cost_acknowledged": True},
        {"connection": FIELDS, "consent": 1, "cost_acknowledged": True},
        {"connection": FIELDS, "consent": True, "cost_acknowledged": 1.0},
    ],
)
def test_missing_consent_or_cost_acknowledgement_makes_no_provider_call(
    azure: FakeAzure, body: dict[str, object]
) -> None:
    response = live_client(azure).post("/api/v1/live/validate", json=body)
    assert response.status_code == 422 and azure.requests == [] and azure.resolutions == []
    assert SEARCH_KEY not in response.text and OPENAI_KEY not in response.text


def test_service_enforces_consent_independently(azure: FakeAzure) -> None:
    service = build_service(ENABLED)
    service.live = azure.gateway()
    for consent, cost in [(False, True), (True, False)]:
        with pytest.raises(LiveConsentError):
            service.live_validate(FIELDS, None, consent=consent, cost_acknowledged=cost)
    assert azure.requests == []


def test_live_operation_requires_boolean_consent_after_validation(azure: FakeAzure) -> None:
    client = live_client(azure)
    grant = client.post("/api/v1/live/validate", json=validate_body()).json()
    before = len(azure.requests)
    body = {**run_body(grant), "cost_acknowledged": 1}
    result = client.post("/api/v1/live/ask", json=body)
    assert result.status_code == 422 and len(azure.requests) == before


@pytest.mark.parametrize(
    "fields",
    [
        {**FIELDS, "search_endpoint": "https://169.254.169.254"},
        {**FIELDS, "openai_endpoint": "https://evil.example"},
        {**FIELDS, "search_index": "../x"},
        {**FIELDS, "extra_header": "x"},
        {**FIELDS, "search_query_key": 12345},
        {k: v for k, v in FIELDS.items() if k != "openai_api_key"},
    ],
)
def test_bad_connections_fail_closed_without_echo(
    azure: FakeAzure, fields: dict[str, object]
) -> None:
    response = live_client(azure).post("/api/v1/live/validate", json=validate_body(fields))
    assert response.status_code in (400, 422)
    assert azure.requests == [] and azure.resolutions == []
    for secret in (SEARCH_KEY, OPENAI_KEY, "169.254", "evil.example", "extra_header"):
        assert secret not in response.text


def test_provider_failures_are_sanitized_and_never_fall_back(
    azure: FakeAzure, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    client = live_client(azure)
    grant = client.post("/api/v1/live/validate", json=validate_body()).json()
    leaked = json.dumps({"error": f"bad key {OPENAI_KEY} {SEARCH_KEY}"}).encode()
    azure.override = lambda _s, _h, _t: http_bytes(leaked, status=401)
    response = client.post("/api/v1/live/ask", json=run_body(grant))
    assert response.status_code == 502
    assert response.json() == {
        "error": {"code": "live_auth_failed", "message": "Azure rejected the supplied credentials."}
    }
    for text in (response.text, caplog.text):
        for secret in (SEARCH_KEY, OPENAI_KEY, grant["authorization"]):
            assert secret not in text
    assert "OFFLINE" not in response.text


CANARY = (
    f"canary {SEARCH_KEY} {OPENAI_KEY} Authorization: Bearer canary-bearer-0000 "
    f"https://{SEARCH_HOST}/indexes/kb-index?api-key=canary-url-key raw-provider-payload"
)
CANARY_BODY = json.dumps({"error": {"message": CANARY}}).encode()


def fail_nth(azure: FakeAzure, kind: str, nth: int, response: bytes) -> None:
    """Make the ``nth`` request whose target contains ``kind`` return ``response``."""
    azure.override = lambda _s, _h, target: (
        response if kind in target and azure.count(kind) == nth else None
    )


@pytest.mark.parametrize(
    ("kind", "nth", "response", "chat", "diagnostic", "calls"),
    [
        ("/docs/search", 1, http_bytes(CANARY_BODY, 429), None,
         "search_knowledge_base: throttled", (1, 1, 0)),
        ("/embeddings", 1, http_bytes(CANARY_BODY, content_type="text/html"), None,
         "search_knowledge_base: invalid_response", (1, 0, 0)),
        ("/embeddings", 2, http_bytes(CANARY_BODY, 401), None,
         "answer_with_citations: auth_failed", (2, 1, 0)),
        ("/chat/", 1, http_bytes(CANARY_BODY, 503), None,
         "answer_with_citations: upstream_error", (2, 2, 1)),
        # A well-formed but wrong embedding reply raises an uncategorized ProviderError.
        ("/embeddings", 1, http_json({"data": [], "detail": CANARY}), None,
         "search_knowledge_base: unknown", (1, 0, 0)),
        # The model cites a source that was not provided: CitationError.
        ("", 0, b"", f"{CANARY} [7]", "answer_with_citations: citation_error", (2, 2, 1)),
    ],
)
def test_live_retrieval_failure_is_classified_end_to_end_without_leaks(
    azure: FakeAzure, caplog: pytest.LogCaptureFixture, kind: str, nth: int,
    response: bytes, chat: str | None, diagnostic: str, calls: tuple[int, int, int],
) -> None:
    caplog.set_level(logging.DEBUG)
    client = live_client(azure)
    grant = client.post("/api/v1/live/validate", json=validate_body()).json()
    azure.requests.clear()
    if kind:
        fail_nth(azure, kind, nth, response)
    azure.chat_content = chat
    result = client.post("/api/v1/live/orchestrate", json=run_body(grant))
    assert result.status_code == 200
    body = result.json()
    # Fail closed exactly as before: no answer, verification skipped, same error text.
    assert body["outcome"] == "retrieval_failed" and body["answer"] is None
    assert body["retrieval_stop_reason"] == "tool_error"
    assert body["verification_outcome"] == "skipped" and body["verification_detail"] == ""
    assert body["error"] == "retrieval stopped: tool_error"
    assert [r["detail"] for r in body["roles"]] == ["tool_error", "retrieval did not complete"]
    assert body["retrieval_failure"] == diagnostic
    assert body["mode"] == "LIVE"
    # Diagnostics add no provider activity.
    assert (azure.count("/embeddings"), azure.count("/docs/search"), azure.count("/chat/")) == calls
    sequence = ["/embeddings", "/docs/search", "/embeddings", "/docs/search", "/chat/"]
    assert all(part in request["target"] for part, request in zip(
        sequence[:sum(calls)], azure.requests, strict=True,
    ))
    for text in (result.text, caplog.text):
        for secret in (SEARCH_KEY, OPENAI_KEY, "canary", "Bearer", "api-key", SEARCH_HOST,
                       "raw-provider-payload", "[7]", QUESTION, grant["authorization"]):
            assert secret not in text


def test_retrieval_failure_classification_uses_trusted_structure_only() -> None:
    tampered = LiveProviderError("throttled")
    tampered.category = f"leak {SEARCH_KEY}"
    assert classify_tool_failure(LiveProviderError("timeout")) == "unknown"
    assert _classify_live_tool_failure(LiveProviderError("timeout")) == "timeout"
    assert _classify_live_tool_failure(LiveProviderError(f"bogus {OPENAI_KEY}")) == "upstream_error"
    assert _classify_live_tool_failure(tampered) == "unknown"
    vars(tampered)["category"] = []
    assert _classify_live_tool_failure(tampered) == "unknown"
    assert _classify_live_tool_failure(
        ProviderError("Azure request failed with HTTP 429")
    ) == "unknown"
    assert _classify_live_tool_failure(CitationError(CANARY)) == "citation_error"
    assert _classify_live_tool_failure(RagError(CANARY)) == "unknown"


def test_reused_orchestrator_isolates_overlapping_failures_and_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline = build_offline_pipeline()
    pipeline.ingest([Document("refund_policy.md", SAMPLE_DOCUMENTS["refund_policy.md"])])
    embed = pipeline.embedder.embed

    def scripted_embed(texts: Sequence[str]) -> list[list[float]]:
        if texts[0] == "Timed-out test question":
            raise LiveProviderError("timeout")
        if texts[0] == "Unclassified test question":
            raise ProviderError(CANARY)
        return embed(texts)

    monkeypatch.setattr(pipeline.embedder, "embed", scripted_embed)
    orchestrator = Orchestrator(pipeline, failure_classifier=_classify_live_tool_failure)
    run = orchestrator.retrieval_agent.run
    barrier = threading.Barrier(3, timeout=5)

    def synchronized_run(question: str) -> AgentRun:
        result = run(question)
        barrier.wait()
        return result

    with monkeypatch.context() as patcher:
        patcher.setattr(orchestrator.retrieval_agent, "run", synchronized_run)
        with ThreadPoolExecutor(max_workers=3) as pool:
            timed_out, unknown, success = pool.map(orchestrator.run, (
                "Timed-out test question", "Unclassified test question", QUESTION,
            ))

    assert timed_out.retrieval_failure == "search_knowledge_base: timeout"
    assert unknown.retrieval_failure == "search_knowledge_base: unknown"
    for failure in (timed_out, unknown):
        assert failure.answer is None and failure.verification is None
        assert failure.error == "retrieval stopped: tool_error"
    assert success.outcome == "verified_answer" and success.retrieval_failure == ""
    assert orchestrator.run("Timed-out test question").retrieval_failure.endswith(": timeout")
    later = orchestrator.run(QUESTION)
    assert later.outcome == "verified_answer" and later.retrieval_failure == ""


def test_environment_credentials_are_never_used(azure: FakeAzure) -> None:
    env = {
        "AZURE_SEARCH_API_KEY": "ENVcanary-search-key-000000",
        "AZURE_OPENAI_API_KEY": "ENVcanary-openai-key-000000",
        "AZURE_SEARCH_ENDPOINT": "https://owner.search.windows.net",
        "AZURE_OPENAI_ENDPOINT": "https://owner.openai.azure.com",
    }
    client = live_client(azure, env=env)
    grant = client.post("/api/v1/live/validate", json=validate_body()).json()
    response = client.post("/api/v1/live/ask", json=run_body(grant))
    assert response.status_code == 200
    assert {r["api_key"] for r in azure.requests} == {SEARCH_KEY, OPENAI_KEY}
    assert {r["host"] for r in azure.requests} == {SEARCH_HOST, OPENAI_HOST}
    assert all("ENVcanary" not in json.dumps(r["headers"]) for r in azure.requests)


def test_revocation_survives_live_and_api_rate_exhaustion(
    azure: FakeAzure, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api_module, "RATE_LIMIT_REQUESTS", 2)
    client = live_client(azure, LiveLimits(session_operations=1))
    grant = client.post("/api/v1/live/validate", json=validate_body()).json()
    exhausted = client.post("/api/v1/live/ask", json=run_body(grant))
    assert exhausted.status_code == 429
    assert client.post("/api/v1/ask", json={"question": QUESTION}).status_code == 429
    revoke = client.post("/api/v1/live/revoke", json={"session_handle": grant["session_handle"]})
    assert revoke.status_code == 200 and revoke.json() == {"revoked": True}


def test_revocation_has_independent_rate_and_small_body_limits(
    azure: FakeAzure, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(api_module, "REVOKE_RATE_LIMIT_REQUESTS", 2)
    client = live_client(azure)
    grant = client.post("/api/v1/live/validate", json=validate_body()).json()
    path = "/api/v1/live/revoke"
    assert client.post(path, content=b"x" * 513).status_code == 413
    assert client.post(path, json={"session_handle": grant["session_handle"]}).status_code == 200
    assert client.post(path, json={"session_handle": grant["session_handle"]}).status_code == 429
    assert client.get("/api/v1/status").status_code == 200


def test_cross_session_isolation_under_concurrency(azure: FakeAzure) -> None:
    limits = LiveLimits(max_concurrent=64, process_operations=1000, session_operations=100)
    client = live_client(azure, limits)
    grants = {
        name: client.post("/api/v1/live/validate", json=validate_body(fields)).json()
        for name, fields in (("a", FIELDS), ("b", OTHER_FIELDS))
    }
    swapped = client.post(
        "/api/v1/live/ask",
        json={**run_body(grants["a"]), "connection": OTHER_FIELDS},
    )
    assert swapped.status_code == 403
    crossed = client.post(
        "/api/v1/live/ask",
        json={**run_body(grants["b"]), "session_handle": grants["a"]["session_handle"]},
    )
    assert crossed.status_code == 403

    def call(name: str) -> int:
        fields = FIELDS if name == "a" else OTHER_FIELDS
        body = {**run_body(grants[name]), "connection": fields}
        return client.post("/api/v1/live/ask", json=body).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(call, ["a", "b"] * 16))
    assert codes == [200] * 32
    hosts = {
        SEARCH_HOST: SEARCH_KEY, OPENAI_HOST: OPENAI_KEY,
        "fabrikam.search.windows.net": OTHER_FIELDS["search_query_key"],
        "fabrikam.cognitiveservices.azure.com": OTHER_FIELDS["openai_api_key"],
    }
    for request in azure.requests:
        assert request["api_key"] == hosts[request["host"]]


def test_api_client_keeps_no_secrets(azure: FakeAzure) -> None:
    client = ApiClient(live_client(azure))
    grant = client.live_validate(dict(FIELDS), None)
    client.live_ask(dict(FIELDS), grant["session_handle"], grant["authorization"], QUESTION)
    client.live_revoke(grant["session_handle"])
    state = repr(vars(client)) + repr(dict(client._client.headers)) + repr(client._client.cookies)
    for secret in (SEARCH_KEY, OPENAI_KEY, grant["authorization"], grant["session_handle"]):
        assert secret not in state


def test_offline_contract_is_unchanged_with_byok_enabled(azure: FakeAzure) -> None:
    client = live_client(azure)
    status = client.get("/api/v1/status").json()
    assert status["mode"] == "offline" and status["indexed_chunks"] == 0
    client.post("/api/v1/ingest/samples", json={"names": list(SAMPLE_DOCUMENTS)})
    body = client.post("/api/v1/ask", json={"question": QUESTION}).json()
    assert body["mode"] == "OFFLINE" and body["citations"][0]["source"] == "refund_policy.md"
    assert azure.requests == []


# -- Step 53: per-caller public admission (UI boundary) -----------------------------------


def test_caller_network_uses_only_the_ingress_appended_rightmost_entry() -> None:
    real = "198.51.100.23"
    assert byok.caller_network([real]) == real
    # Client-supplied entries precede the ingress entry and are ignored, however varied.
    for spoof in ("1.2.3.4", "10.0.0.1, 8.8.8.8", "garbage", "", "::1", "x" * 9000):
        assert byok.caller_network([f"{spoof}, {real}"]) == real
    # A repeated header: the ingress entry is the last entry of the last value.
    assert byok.caller_network(["203.0.113.9", f"7.7.7.7,{real}"]) == real


@pytest.mark.parametrize(
    "values",
    [None, [], "198.51.100.23", [""], ["1.2.3.4, "], ["not-an-ip"], ["1.2.3.4:443"],
     ["fe80::1%eth0"], [123], ["1.2.3.4, " + "9" * 9000], ["::ffff:127.0.0.1"],
     ["::1"], ["::"], ["ff02::1"], ["198.51.100.23", "malformed"]],
)
def test_caller_network_maps_missing_or_malformed_to_one_shared_bucket(values: object) -> None:
    assert byok.caller_network(values) == byok.UNIDENTIFIED_CALLER


def test_caller_network_groups_ipv6_by_64_and_unmaps_ipv4() -> None:
    a = byok.caller_network(["2001:4860:1:2:aaaa::1"])
    b = byok.caller_network(["[2001:4860:1:2:bbbb::9]"])
    assert a == b == "2001:4860:1:2::/64"
    assert byok.caller_network(["2001:4860:1:3::1"]) != a
    assert byok.caller_network(["::ffff:198.51.100.23"]) == "198.51.100.23"


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_caller_throttle_enforces_every_budget_per_caller() -> None:
    clock = _Clock()
    throttle = byok.CallerThrottle(
        (byok.CallerBudget(3, 60.0), byok.CallerBudget(5, 3600.0)), clock=clock
    )
    for _ in range(3):
        throttle.admit("198.51.100.23")
    with pytest.raises(byok.CallerLimitError) as minute:
        throttle.admit("198.51.100.23")
    assert minute.value.code == "caller_rate_limited" and 1 <= minute.value.retry_after <= 61
    throttle.admit("203.0.113.9")  # another caller has its own budget
    clock.now += 60
    throttle.admit("198.51.100.23")
    throttle.admit("198.51.100.23")
    with pytest.raises(byok.CallerLimitError):  # hourly budget (5) now binds
        throttle.admit("198.51.100.23")
    clock.now += 3600
    throttle.admit("198.51.100.23")


def test_rotating_spoofed_entries_cannot_mint_fresh_budgets() -> None:
    throttle = byok.CallerThrottle((byok.CallerBudget(2, 60.0),))
    real = "198.51.100.23"
    throttle.admit(byok.caller_network([f"1.1.1.1, {real}"]))
    throttle.admit(byok.caller_network([f"2.2.2.2, {real}"]))
    with pytest.raises(byok.CallerLimitError):
        throttle.admit(byok.caller_network([f"3.3.3.3, {real}"]))
    assert len(throttle) == 1


def test_caller_throttle_state_is_bounded_fails_closed_and_stores_no_addresses() -> None:
    clock = _Clock()
    throttle = byok.CallerThrottle((byok.CallerBudget(1, 60.0),), max_callers=3, clock=clock)
    for n in range(3):
        throttle.admit(f"198.51.100.{n}")
    with pytest.raises(byok.CallerLimitError) as full:
        throttle.admit("198.51.100.99")
    assert full.value.code == "caller_capacity" and len(throttle) == 3
    with pytest.raises(byok.CallerLimitError):  # active callers are never evicted
        throttle.admit("198.51.100.0")
    clock.now += 60
    throttle.admit("198.51.100.99")  # expired callers are pruned when full
    assert len(throttle) == 1
    stored = repr(throttle) + repr(list(throttle._calls))
    assert "198.51.100" not in stored
    assert all(isinstance(k, bytes) and len(k) == 16 for k in throttle._calls)
    # Distinct processes key the same address differently (random HMAC key).
    other = byok.CallerThrottle((byok.CallerBudget(1, 60.0),))
    other.admit("198.51.100.99")
    assert set(other._calls).isdisjoint(throttle._calls)


def test_caller_errors_are_fixed_and_contain_no_caller_data() -> None:
    for code in ("caller_rate_limited", "caller_busy", "caller_capacity", "unknown"):
        error = byok.CallerLimitError(code)
        assert error.code in {"caller_rate_limited", "caller_busy", "caller_capacity"}
        assert "198.51" not in error.public_message and str(error) == error.public_message


def test_caller_in_flight_slot_is_exclusive_and_always_released() -> None:
    throttle = byok.CallerThrottle((byok.CallerBudget(10, 60.0),), max_in_flight=1)
    with throttle.in_flight("198.51.100.23"):
        with pytest.raises(byok.CallerLimitError) as busy:
            with throttle.in_flight("198.51.100.23"):
                pass
        assert busy.value.code == "caller_busy"
        with throttle.in_flight("203.0.113.9"):  # other callers are unaffected
            pass
    with pytest.raises(RuntimeError):
        with throttle.in_flight("198.51.100.23"):
            raise RuntimeError("provider failure")
    with throttle.in_flight("198.51.100.23"):  # released on the error path
        pass
    assert throttle._in_flight == {}
    unlimited = byok.CallerThrottle((byok.CallerBudget(2, 60.0),))
    with unlimited.in_flight("x"), unlimited.in_flight("x"):
        pass


def test_caller_in_flight_is_counted_and_retained_until_release() -> None:
    clock = _Clock()
    throttle = byok.CallerThrottle(
        (byok.CallerBudget(2, 60.0),), max_callers=1, max_in_flight=1, clock=clock,
    )
    caller = "198.51.100.23"
    with throttle.in_flight(caller):
        with pytest.raises(byok.CallerLimitError) as busy, throttle.in_flight(caller):
            pytest.fail("A busy caller received a slot")
        assert busy.value.code == "caller_busy"
    with pytest.raises(RuntimeError), throttle.in_flight(caller):
        raise RuntimeError("provider failure")
    with pytest.raises(byok.CallerLimitError) as limited, throttle.in_flight(caller):
        pytest.fail("The caller exceeded its budget")
    assert limited.value.code == "caller_rate_limited"
    clock.now += 60
    with throttle.in_flight(caller):
        clock.now += 60
        with pytest.raises(byok.CallerLimitError) as full, throttle.in_flight("203.0.113.9"):
            pytest.fail("A caller with an active slot was evicted")
        assert full.value.code == "caller_capacity"
    with throttle.in_flight("203.0.113.9"):
        assert len(throttle) == 1


def test_caller_admission_is_safe_under_concurrency() -> None:
    throttle = byok.CallerThrottle((byok.CallerBudget(10, 60.0),))
    barrier = threading.Barrier(40)

    def attempt(_: int) -> bool:
        barrier.wait()
        try:
            throttle.admit("198.51.100.23")
        except byok.CallerLimitError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=40) as pool:
        results = list(pool.map(attempt, range(40)))
    assert results.count(True) == 10


def test_caller_throttle_rejects_invalid_budgets() -> None:
    for budgets in ((), (byok.CallerBudget(0, 60.0),), (byok.CallerBudget(1, 0.0),)):
        with pytest.raises(ValueError):
            byok.CallerThrottle(budgets)
