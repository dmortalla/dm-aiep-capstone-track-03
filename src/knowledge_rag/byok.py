"""LIVE BYOK: request-scoped, read-only Azure execution with user-supplied keys.

Design (LIVE-01):

- A :class:`LiveConnection` is validated from user input. Endpoints must be
  ``https`` origins in the approved Azure commercial families
  (``*.search.windows.net``, ``*.openai.azure.com``,
  ``*.cognitiveservices.azure.com``). Identifiers are bounded and path-safe.
  Keys are opaque: never normalized, never in ``repr``.
- Every LIVE operation builds its own pipeline from the request connection
  only, reusing the accepted C01 adapters through their injectable ``post``
  transport. Nothing reads environment variables, and nothing is cached
  between requests or sessions.
- :class:`PinnedTransport` is that transport. It accepts only the exact
  provider operations it was built for, and only that provider's own key.
  It resolves DNS once, rejects any non-public address, and connects to the
  vetted IP with TLS certificate and hostname verification for the original
  Azure hostname. It never follows redirects, never retries and ignores proxy
  settings. It caps request and response sizes and enforces a total deadline
  covering DNS, connect, TLS, headers and body.
- Search is read-only twice over. :class:`ReadOnlySearchIndex` refuses
  ``upsert``, and the transport allows only ``docs/search``.
- :class:`LiveAuthority` keeps the minimum credential-free metadata per
  server-generated session: authorization generation and nonce, expiry
  times and operation timestamps. Tokens are HMAC-bound to the session, the
  generation, the nonce, the issue and expiry times and the exact connection,
  keys included. Revocation is immediate and server-side. Capacity is bounded
  and fails closed.

A session handle identifies a browser session's LIVE context. It is not an
authenticated person.
"""

import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import secrets
import socket
import ssl
import struct
import threading
import time
import urllib.parse
from collections import deque
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from knowledge_rag.azure import (
    AzureAISearchIndex,
    AzureOpenAIChatProvider,
    AzureOpenAIEmbeddingProvider,
    JsonPost,
)
from knowledge_rag.config import DEFAULT_OPENAI_API_VERSION, DEFAULT_SEARCH_API_VERSION
from knowledge_rag.errors import ProviderError, RagError
from knowledge_rag.models import SearchHit
from knowledge_rag.pipeline import PipelineConfig, RagPipeline

SEARCH_API_VERSION = DEFAULT_SEARCH_API_VERSION
OPENAI_API_VERSION = DEFAULT_OPENAI_API_VERSION
LIVE_PIPELINE_CONFIG = PipelineConfig(chunk_size=800, chunk_overlap=100, top_k=3, min_score=0.0)
CHAT_MAX_TOKENS = 500
PROBE_TEXT = "connection check"
PROBE_SYSTEM_PROMPT = "You are a connectivity probe."
PROBE_USER_PROMPT = "Reply with exactly: OK"


@dataclass(frozen=True, slots=True)
class LiveLimits:
    """LIVE resource limits (approved Step 36 defaults)."""

    max_concurrent: int = 2
    process_operations: int = 30
    process_window_seconds: float = 60.0
    session_operations: int = 20
    session_window_seconds: float = 3600.0
    authorization_ttl_seconds: float = 1800.0
    idle_timeout_seconds: float = 900.0
    session_lifetime_seconds: float = 3600.0
    max_sessions: int = 1000
    connect_timeout_seconds: float = 10.0
    call_deadline_seconds: float = 20.0
    operation_deadline_seconds: float = 60.0
    max_request_bytes: int = 256 * 1024
    max_response_bytes: int = 2 * 1024 * 1024


# -- errors ---------------------------------------------------------------------------


class LiveError(RagError):
    """Base class for LIVE errors with a fixed public code and message."""

    http_status = 400
    code = "live_error"
    public_message = "The LIVE request could not be completed."


class EndpointRejectedError(LiveError):
    """The connection settings violate the endpoint or identifier rules."""

    code = "endpoint_rejected"
    public_message = "The LIVE connection settings were rejected."


class LiveConsentError(LiveError):
    """Execution consent or provider-cost acknowledgement is missing."""

    code = "consent_required"
    public_message = "Explicit execution consent and cost acknowledgement are required."


class LiveOperationNotPermittedError(LiveError):
    """A write or administrative Search operation was attempted."""

    http_status = 403
    code = "live_read_only"
    public_message = "LIVE mode is read-only."


_AUTHORIZATION_MESSAGES = {
    "authorization_invalid": "The LIVE authorization is invalid or was revoked. Validate again.",
    "authorization_expired": "The LIVE authorization expired. Validate again.",
    "session_expired": "The LIVE session expired. Start a new LIVE session.",
}


class AuthorizationError(LiveError):
    """The LIVE authorization is invalid, revoked or expired."""

    http_status = 403

    def __init__(self, code: str = "authorization_invalid") -> None:
        """Create the error for one of the fixed authorization codes."""
        self.code = code if code in _AUTHORIZATION_MESSAGES else "authorization_invalid"
        self.public_message = _AUTHORIZATION_MESSAGES[self.code]
        super().__init__(self.public_message)


_CAPACITY_MESSAGES = {
    "live_busy": "LIVE capacity is busy. Try again shortly.",
    "live_rate_limited": "Too many LIVE operations right now. Try again shortly.",
    "live_session_budget": "This session reached its hourly LIVE operation budget.",
    "live_capacity": "LIVE sessions are at capacity. Try again later.",
}


class LiveCapacityError(LiveError):
    """A LIVE concurrency, rate, session-budget or metadata limit was reached."""

    http_status = 429

    def __init__(self, code: str, retry_after: int = 10) -> None:
        """Create the error for one of the fixed capacity codes."""
        self.code = code if code in _CAPACITY_MESSAGES else "live_busy"
        self.public_message = _CAPACITY_MESSAGES[self.code]
        self.retry_after = max(1, int(retry_after))
        super().__init__(self.public_message)


_PROVIDER_MESSAGES = {
    "auth_failed": "Azure rejected the supplied credentials.",
    "not_found": "The Azure resource, index or deployment was not found.",
    "bad_request": "Azure rejected the request. Check the index schema and deployments.",
    "throttled": "Azure throttled the request. Try again later.",
    "upstream_error": "Azure returned an error.",
    "redirect_rejected": "Azure returned a redirect, which is never followed.",
    "timeout": "The Azure request exceeded its time limit.",
    "network_error": "The Azure endpoint could not be reached.",
    "tls_failed": "TLS verification with the Azure endpoint failed.",
    "dns_rejected": "The Azure endpoint resolved to a disallowed address.",
    "dns_busy": "Too many pending address lookups. Try again shortly.",
    "request_too_large": "The LIVE request exceeded its size limit.",
    "response_too_large": "The Azure response exceeded its size limit.",
    "invalid_response": "Azure returned an unsupported response.",
    "operation_rejected": "The request destination is not an approved LIVE operation.",
}


class LiveProviderError(ProviderError):
    """A categorized, sanitized LIVE provider failure."""

    def __init__(self, category: str) -> None:
        """Create the error for one of the fixed provider categories."""
        self.category = category if category in _PROVIDER_MESSAGES else "upstream_error"
        self.code = f"live_{self.category}"
        self.public_message = _PROVIDER_MESSAGES[self.category]
        self.http_status = 504 if self.category == "timeout" else 502
        super().__init__(self.public_message)


# -- connection contract ----------------------------------------------------------------

_SEARCH_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,58}[a-z0-9])?\.search\.windows\.net")
_OPENAI_HOST = re.compile(
    r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?\.(?:openai\.azure\.com|cognitiveservices\.azure\.com)"
)
_INDEX_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,126}[a-z0-9])?")
_DEPLOYMENT = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,62}[A-Za-z0-9_-])?")
_VECTOR_FIELD = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,127}")
_KEY = re.compile(r"[\x21-\x7e]{16,256}")
MAX_ENDPOINT_CHARS = 200


def _approved_host(endpoint: object, pattern: re.Pattern[str]) -> str:
    if (
        not isinstance(endpoint, str)
        or not 0 < len(endpoint) <= MAX_ENDPOINT_CHARS
        or any(not 0x21 <= ord(char) <= 0x7E for char in endpoint)
        or "\\" in endpoint
    ):
        raise EndpointRejectedError()
    try:
        parts = urllib.parse.urlsplit(endpoint)
        port = parts.port
    except ValueError:
        raise EndpointRejectedError() from None
    if (
        parts.scheme != "https"
        or "@" in parts.netloc
        or parts.query
        or parts.fragment
        or "?" in endpoint
        or "#" in endpoint
        or parts.path not in ("", "/")
        or port not in (None, 443)
    ):
        raise EndpointRejectedError()
    host = parts.netloc[:-4] if parts.netloc.endswith(":443") else parts.netloc
    if not pattern.fullmatch(host):
        raise EndpointRejectedError()
    return host


def _identifier(value: object, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value) or ".." in value:
        raise EndpointRejectedError()
    return value


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class LiveConnection:
    """A validated BYOK connection. Keys never appear in ``repr`` or ``str``."""

    search_host: str
    search_index: str
    search_query_key: str
    openai_host: str
    openai_api_key: str
    embedding_deployment: str
    chat_deployment: str
    vector_field: str = "content_vector"

    @classmethod
    def from_fields(
        cls,
        *,
        search_endpoint: object,
        search_index: object,
        search_query_key: object,
        openai_endpoint: object,
        openai_api_key: object,
        embedding_deployment: object,
        chat_deployment: object,
        vector_field: object = "content_vector",
    ) -> "LiveConnection":
        """Validate user-supplied connection fields.

        Returns:
            The validated connection.

        Raises:
            EndpointRejectedError: If any field violates the LIVE rules. The
                error never names or echoes the offending value.
        """
        keys = []
        for key in (search_query_key, openai_api_key):
            if not isinstance(key, str) or not _KEY.fullmatch(key):
                raise EndpointRejectedError()
            keys.append(key)
        return cls(
            search_host=_approved_host(search_endpoint, _SEARCH_HOST),
            search_index=_identifier(search_index, _INDEX_NAME),
            search_query_key=keys[0],
            openai_host=_approved_host(openai_endpoint, _OPENAI_HOST),
            openai_api_key=keys[1],
            embedding_deployment=_identifier(embedding_deployment, _DEPLOYMENT),
            chat_deployment=_identifier(chat_deployment, _DEPLOYMENT),
            vector_field=_identifier(vector_field, _VECTOR_FIELD),
        )

    def __repr__(self) -> str:
        """Describe the connection without its keys."""
        return (
            f"LiveConnection(search_host={self.search_host!r}, "
            f"search_index={self.search_index!r}, openai_host={self.openai_host!r}, "
            f"embedding_deployment={self.embedding_deployment!r}, "
            f"chat_deployment={self.chat_deployment!r}, vector_field={self.vector_field!r}, "
            "keys=<redacted>)"
        )

    __str__ = __repr__

    def resources(self) -> dict[str, str]:
        """Return the non-secret identifiers shown to the user."""
        return {
            "search_host": self.search_host,
            "search_index": self.search_index,
            "openai_host": self.openai_host,
            "embedding_deployment": self.embedding_deployment,
            "chat_deployment": self.chat_deployment,
            "vector_field": self.vector_field,
        }

    def canonical(self) -> bytes:
        """Return an unambiguous, length-prefixed encoding of every field.

        Keys are encoded exactly as supplied, so distinct keys never share a
        binding.
        """
        parts = (
            "live-connection-v1",
            self.search_host,
            self.search_index,
            self.search_query_key,
            self.openai_host,
            self.openai_api_key,
            self.embedding_deployment,
            self.chat_deployment,
            self.vector_field,
        )
        out = bytearray()
        for part in parts:
            encoded = part.encode("utf-8")
            out += struct.pack("!I", len(encoded)) + encoded
        return bytes(out)


def search_targets(connection: LiveConnection) -> frozenset[str]:
    """Return the only Search operation LIVE may call: ``docs/search``."""
    index = urllib.parse.quote(connection.search_index, safe="")
    version = urllib.parse.quote(SEARCH_API_VERSION)
    return frozenset({f"/indexes/{index}/docs/search?api-version={version}"})


def openai_targets(connection: LiveConnection) -> frozenset[str]:
    """Return the only OpenAI operations LIVE may call: embeddings and chat."""
    version = urllib.parse.quote(OPENAI_API_VERSION)
    embed = urllib.parse.quote(connection.embedding_deployment, safe="")
    chat = urllib.parse.quote(connection.chat_deployment, safe="")
    return frozenset(
        {
            f"/openai/deployments/{embed}/embeddings?api-version={version}",
            f"/openai/deployments/{chat}/chat/completions?api-version={version}",
        }
    )


# -- network safety -----------------------------------------------------------------

_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(net)
    for net in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
        "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16",
        "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4",
        "255.255.255.255/32", "168.63.129.16/32",
        "::/128", "::1/128", "::ffff:0:0/96", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64",
        "2001::/23", "2001:db8::/32", "2002::/16", "fc00::/7", "fe80::/10", "fec0::/10",
        "ff00::/8",
    )
)


def is_safe_address(text: str) -> bool:
    """Return whether an address is an ordinary public unicast address.

    Explicit special-use blocks are checked in addition to the ``ipaddress``
    flags, and every IPv4-mapped or IPv4-embedding IPv6 form is rejected.
    The Azure platform address 168.63.129.16 is also rejected.
    """
    if not isinstance(text, str) or "%" in text:
        return False
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    if any(address.version == net.version and address in net for net in _BLOCKED_NETWORKS):
        return False
    return address.is_global and not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )


Resolver = Callable[[str, float], list[str]]
Connector = Callable[[tuple[str, int], float], socket.socket]


def system_resolve(host: str) -> list[str]:
    """Resolve a hostname to unique addresses with the system resolver."""
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


class BoundedResolver:
    """Run lookups in at most ``max_pending`` threads, with a caller timeout.

    A lookup that outlives its caller keeps its slot until it finishes, so
    abandoned background work can never exceed ``max_pending`` threads. When
    no slot is free the lookup fails immediately instead of queueing.
    """

    def __init__(self, resolve: Callable[[str], list[str]], max_pending: int = 4) -> None:
        """Wrap a blocking resolver."""
        self._resolve = resolve
        self._slots = threading.BoundedSemaphore(max_pending)

    def __call__(self, host: str, timeout: float) -> list[str]:
        """Resolve ``host`` within ``timeout`` seconds.

        Raises:
            LiveProviderError: ``dns_busy``, ``timeout`` or ``network_error``.
        """
        if timeout <= 0:
            raise LiveProviderError("timeout")
        if not self._slots.acquire(blocking=False):
            raise LiveProviderError("dns_busy")
        done = threading.Event()
        result: dict[str, list[str]] = {}

        def work() -> None:
            try:
                result["addresses"] = list(self._resolve(host))
            except Exception:  # noqa: BLE001, S110 - any lookup failure is reported below
                pass
            finally:
                done.set()
                self._slots.release()

        try:
            threading.Thread(target=work, name="byok-dns", daemon=True).start()
        except RuntimeError:
            self._slots.release()
            raise LiveProviderError("dns_busy") from None
        if not done.wait(timeout):
            raise LiveProviderError("timeout")
        addresses = result.get("addresses")
        if not addresses:
            raise LiveProviderError("network_error")
        return addresses


DEFAULT_RESOLVER = BoundedResolver(system_resolve, max_pending=4)


def _default_connector(address: tuple[str, int], timeout: float) -> socket.socket:
    family = socket.AF_INET6 if ":" in address[0] else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect(address)
        return sock
    except BaseException:
        sock.close()
        raise


class Deadline:
    """A monotonic deadline shared by every provider call in one operation."""

    def __init__(self, seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        """Start the deadline now."""
        self._clock = clock
        self._end = clock() + seconds

    def remaining(self) -> float:
        """Return the seconds left (negative once expired)."""
        return self._end - self._clock()


class _PinnedConnection(http.client.HTTPSConnection):
    """HTTPS to a pre-vetted IP, verifying TLS for the original hostname."""

    def __init__(
        self,
        host: str,
        address: str,
        context: ssl.SSLContext,
        connector: Connector,
        timeout: float,
        remaining: Callable[[], float],
    ) -> None:
        super().__init__(host, 443, timeout=timeout, context=context)
        self._address = address
        self._connector = connector
        self._remaining = remaining
        self._raw: socket.socket | None = None
        self._tls: socket.socket | None = None
        self.deadline_aborted = threading.Event()

    def connect(self) -> None:
        """Connect to the vetted address. No DNS lookup happens here."""
        raw = self._connector((self._address, 443), self.timeout)
        self._raw = raw
        try:
            self._remaining()
            tls = self._context.wrap_socket(  # type: ignore[attr-defined]
                raw, server_hostname=self.host, do_handshake_on_connect=False,
            )
            self._tls = tls
            tls.settimeout(min(self.timeout, self._remaining()))
            tls.do_handshake()
            tls.settimeout(self._remaining())
            self.sock = tls
        except BaseException:
            if self._tls is not None:
                self._tls.close()
            raw.close()
            raise

    def set_io_timeout(self, seconds: float) -> None:
        if self.sock is not None:
            self.sock.settimeout(max(0.01, seconds))

    def abort(self) -> None:
        """Interrupt blocked I/O once the total deadline passes."""
        self.deadline_aborted.set()  # publish before interrupting the socket
        for sock in (self._tls, self.sock, self._raw):
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


_STATUS_CATEGORIES = {
    400: "bad_request",
    401: "auth_failed",
    403: "auth_failed",
    404: "not_found",
    429: "throttled",
}


class PinnedTransport:
    """JSON POST transport bound to one Azure host, one key and fixed operations.

    It is used as the ``post`` callable of the C01 Azure adapters.

    Args:
        host: Approved Azure hostname.
        api_key: The key for this host only.
        targets: Exact ``path?query`` strings this transport may call.
        operation_deadline: Deadline shared by the whole LIVE operation.
        limits: Size and time limits.
        resolver: ``(host, timeout) -> addresses``; defaults to the bounded
            system resolver.
        connector: ``((ip, port), timeout) -> socket``.
        tls_context: TLS context; it must verify certificates and hostnames.
        clock: Monotonic clock.
    """

    def __init__(
        self,
        host: str,
        api_key: str,
        targets: frozenset[str],
        *,
        operation_deadline: Deadline,
        limits: LiveLimits,
        resolver: Resolver | None = None,
        connector: Connector | None = None,
        tls_context: ssl.SSLContext | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Bind the transport; refuses an unverified TLS context."""
        context = tls_context
        if context is None:
            # Preserve certificate verification without inheriting TLS key logging.
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.load_default_certs()
        if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
            raise ValueError("LIVE transport requires certificate and hostname verification")
        self._host = host
        self._key = api_key
        self._targets = targets
        self._deadline = operation_deadline
        self._limits = limits
        self._resolver = resolver if resolver is not None else DEFAULT_RESOLVER
        self._connector = connector if connector is not None else _default_connector
        self._context = context
        self._clock = clock

    def __repr__(self) -> str:
        """Describe the transport without its key."""
        return f"PinnedTransport(host={self._host!r}, key=<redacted>)"

    def __call__(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> dict[str, Any]:
        """POST ``payload`` to an approved operation and return the JSON object.

        Raises:
            LiveProviderError: For every failure, with a fixed category.
        """
        target = self._check_destination(url, headers)
        try:
            body = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")
        except (TypeError, ValueError):
            raise LiveProviderError("request_too_large") from None
        if len(body) > self._limits.max_request_bytes:
            raise LiveProviderError("request_too_large")
        budget = min(self._limits.call_deadline_seconds, self._deadline.remaining())
        if budget <= 0:
            raise LiveProviderError("timeout")
        return self._exchange(target, body, self._clock() + budget)

    def _check_destination(self, url: str, headers: Mapping[str, str]) -> str:
        try:
            parts = urllib.parse.urlsplit(url)
            port = parts.port
        except (TypeError, ValueError):
            raise LiveProviderError("operation_rejected") from None
        target = parts.path + (f"?{parts.query}" if parts.query else "")
        supplied = headers.get("api-key") if isinstance(headers, Mapping) else None
        if (
            parts.scheme != "https"
            or parts.netloc not in (self._host, f"{self._host}:443")
            or port not in (None, 443)
            or parts.fragment
            or target not in self._targets
            or set(headers) != {"api-key"}
            or not isinstance(supplied, str)
            or not hmac.compare_digest(supplied.encode("utf-8"), self._key.encode("utf-8"))
        ):
            raise LiveProviderError("operation_rejected")
        return target

    def _left(self, deadline: float) -> float:
        left = deadline - self._clock()
        if left <= 0:
            raise LiveProviderError("timeout")
        return left

    def _exchange(self, target: str, body: bytes, deadline: float) -> dict[str, Any]:
        lookup = min(self._limits.connect_timeout_seconds, self._left(deadline))
        addresses = self._resolver(self._host, lookup)
        if not addresses or not all(is_safe_address(a) for a in addresses):
            raise LiveProviderError("dns_rejected")
        connect_budget = min(self._limits.connect_timeout_seconds, self._left(deadline))
        connection = _PinnedConnection(
            self._host, addresses[0], self._context, self._connector, connect_budget,
            lambda: self._left(deadline),
        )
        watchdog = threading.Timer(max(0.0, deadline - self._clock()), connection.abort)
        watchdog.daemon = True
        watchdog.start()
        response = None
        try:
            try:
                connection.request(
                    "POST",
                    target,
                    body=body,
                    headers={
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "api-key": self._key,
                    },
                )
                connection.set_io_timeout(self._left(deadline))
                response = connection.getresponse()
                if 300 <= response.status < 400:
                    raise LiveProviderError("redirect_rejected")
                if response.status != 200:
                    category = _STATUS_CATEGORIES.get(response.status, "upstream_error")
                    raise LiveProviderError(category)
                content_type = (response.getheader("Content-Type") or "").lower()
                data = self._read_capped(response, deadline)
            except LiveProviderError:
                raise
            except ssl.SSLCertVerificationError:
                raise LiveProviderError("tls_failed") from None
            except TimeoutError:  # socket.timeout: connect, TLS or read inactivity
                raise LiveProviderError("timeout") from None
            except (OSError, http.client.HTTPException, ValueError):
                # A coarse clock (about 15.6 ms on Windows) can still read just before
                # the deadline after the watchdog fired, so the abort flag decides too.
                expired = connection.deadline_aborted.is_set() or self._clock() >= deadline
                raise LiveProviderError("timeout" if expired else "network_error") from None
        finally:
            watchdog.cancel()
            if response is not None:
                response.close()
            connection.close()
            watchdog.join()
        if connection.deadline_aborted.is_set():
            # A close-delimited read can end at EOF instead of raising on shutdown.
            raise LiveProviderError("timeout")
        self._left(deadline)
        if not content_type.startswith("application/json"):
            raise LiveProviderError("invalid_response")
        try:
            decoded = json.loads(data)
        except (ValueError, RecursionError):
            raise LiveProviderError("invalid_response") from None
        if not isinstance(decoded, dict):
            raise LiveProviderError("invalid_response")
        self._left(deadline)
        return decoded

    def _read_capped(self, response: http.client.HTTPResponse, deadline: float) -> bytes:
        cap = self._limits.max_response_bytes
        declared = response.getheader("Content-Length")
        if declared is not None:
            try:
                if int(declared) > cap:
                    raise LiveProviderError("response_too_large")
            except ValueError:
                raise LiveProviderError("invalid_response") from None
        chunks: list[bytes] = []
        total = 0
        while True:
            self._left(deadline)
            chunk = response.read(min(65536, cap + 1 - total))
            if not chunk:
                break
            total += len(chunk)
            if total > cap:
                raise LiveProviderError("response_too_large")
            chunks.append(chunk)
        return b"".join(chunks)


TransportFactory = Callable[[str, str, frozenset[str], Deadline], JsonPost]


def pinned_transport_factory(limits: LiveLimits) -> TransportFactory:
    """Return the production factory building :class:`PinnedTransport` objects."""

    def factory(
        host: str, api_key: str, targets: frozenset[str], deadline: Deadline
    ) -> JsonPost:
        return PinnedTransport(
            host, api_key, targets, operation_deadline=deadline, limits=limits
        )

    return factory


# -- read-only pipeline -------------------------------------------------------------------


class ReadOnlySearchIndex:
    """Search index wrapper that refuses every write."""

    def __init__(self, inner: AzureAISearchIndex) -> None:
        """Wrap an Azure Search index."""
        self._inner = inner

    def upsert(self, *_args: object, **_kwargs: object) -> None:
        """Refuse writes: LIVE never modifies the user's index."""
        raise LiveOperationNotPermittedError()

    def search(self, vector: list[float], top_k: int) -> list[SearchHit]:
        """Delegate a read-only vector query."""
        return self._inner.search(vector, top_k)


@dataclass(frozen=True, slots=True)
class LivePipeline:
    """A request-scoped pipeline and its connectivity probe."""

    pipeline: RagPipeline
    probe: Callable[[], None]


def build_live_pipeline(
    connection: LiveConnection, deadline: Deadline, factory: TransportFactory
) -> LivePipeline:
    """Build a read-only Azure pipeline from one connection.

    Each provider gets its own transport bound to its own host, key and
    operations. Nothing here reads the environment or makes a network call.
    """
    search_post = factory(
        connection.search_host, connection.search_query_key, search_targets(connection), deadline
    )
    openai_post = factory(
        connection.openai_host, connection.openai_api_key, openai_targets(connection), deadline
    )
    search_endpoint = f"https://{connection.search_host}"
    openai_endpoint = f"https://{connection.openai_host}"
    embedder = AzureOpenAIEmbeddingProvider(
        openai_endpoint, connection.openai_api_key, connection.embedding_deployment,
        OPENAI_API_VERSION, post=openai_post,
    )
    index = ReadOnlySearchIndex(
        AzureAISearchIndex(
            search_endpoint, connection.search_query_key, connection.search_index,
            SEARCH_API_VERSION, vector_field=connection.vector_field, post=search_post,
        )
    )
    chat = AzureOpenAIChatProvider(
        openai_endpoint, connection.openai_api_key, connection.chat_deployment,
        OPENAI_API_VERSION, max_tokens=CHAT_MAX_TOKENS, post=openai_post,
    )
    probe_chat = AzureOpenAIChatProvider(
        openai_endpoint, connection.openai_api_key, connection.chat_deployment,
        OPENAI_API_VERSION, max_tokens=16, post=openai_post,
    )

    def probe() -> None:
        vectors = embedder.embed([PROBE_TEXT])
        index.search(vectors[0], 1)
        probe_chat.complete(PROBE_SYSTEM_PROMPT, PROBE_USER_PROMPT)

    return LivePipeline(RagPipeline(embedder, index, chat, LIVE_PIPELINE_CONFIG), probe)


# -- authorization, revocation and limits ------------------------------------------------

_TOKEN_HEADER = struct.Struct("!16sQ16sdd")  # session, generation, nonce, issued, expires


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: object, size: int) -> bytes:
    if not isinstance(text, str) or len(text) > 512 or not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise AuthorizationError()
    try:
        data = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except ValueError:
        raise AuthorizationError() from None
    if len(data) != size:
        raise AuthorizationError()
    return data


@dataclass(slots=True)
class _SessionRecord:
    created: float
    last_activity: float
    generation: int = 0
    nonce: bytes | None = None
    expires: float = 0.0
    operations: deque[float] = field(default_factory=deque)


@dataclass(frozen=True, slots=True)
class LiveSessionInfo:
    """Non-secret LIVE session state reported to the user."""

    operations_remaining: int
    authorization_expires_in: int
    session_expires_in: int
    idle_timeout: int


class LiveAuthority:
    """Bounded, credential-free authorization metadata and LIVE admission.

    Records hold only timestamps, a generation counter and a random nonce.
    They never hold keys, documents, answers or clients.
    """

    def __init__(self, limits: LiveLimits, clock: Callable[[], float] = time.monotonic) -> None:
        """Create the authority with a fresh process-local signing key."""
        self._limits = limits
        self._clock = clock
        self._key = secrets.token_bytes(32)
        self._lock = threading.RLock()
        self._sessions: dict[bytes, _SessionRecord] = {}
        self._process_ops: deque[float] = deque()
        self._slots = threading.BoundedSemaphore(limits.max_concurrent)

    def __repr__(self) -> str:
        """Describe the authority without its key or records."""
        return f"LiveAuthority(sessions={len(self._sessions)})"

    def _mac(self, purpose: bytes, data: bytes) -> bytes:
        return hmac.new(self._key, purpose + b"\x00" + data, hashlib.sha256).digest()

    def handle_for(self, session_id: bytes) -> str:
        """Return the session handle: the session ID plus its MAC."""
        return f"{_b64(session_id)}.{_b64(self._mac(b'handle', session_id))}"

    def _session_from_handle(self, handle: object) -> bytes:
        if not isinstance(handle, str) or handle.count(".") != 1:
            raise AuthorizationError()
        raw_id, raw_mac = handle.split(".")
        session_id = _unb64(raw_id, 16)
        if not hmac.compare_digest(_unb64(raw_mac, 32), self._mac(b"handle", session_id)):
            raise AuthorizationError()
        return session_id

    def _expired(self, record: _SessionRecord, now: float) -> bool:
        return now - record.created >= self._limits.session_lifetime_seconds

    def _cleanup(self, now: float) -> None:
        for session_id in [s for s, r in self._sessions.items() if self._expired(r, now)]:
            del self._sessions[session_id]

    def open_session(self, handle: str | None) -> tuple[bytes, int]:
        """Return the session for a validation, revoking any current authorization.

        Raises:
            AuthorizationError: If the handle is invalid or its session expired.
            LiveCapacityError: If no new session can be stored (fail closed).
        """
        now = self._clock()
        with self._lock:
            if handle is not None:
                session_id = self._session_from_handle(handle)
                record = self._sessions.get(session_id)
                if record is None or self._expired(record, now):
                    raise AuthorizationError("session_expired")
                record.generation += 1
                record.nonce = None
                return session_id, record.generation
            self._cleanup(now)
            if len(self._sessions) >= self._limits.max_sessions:
                raise LiveCapacityError("live_capacity", retry_after=60)
            session_id = secrets.token_bytes(16)
            self._sessions[session_id] = _SessionRecord(created=now, last_activity=now)
            return session_id, 0

    def _check_generation(self, session_id: bytes, generation: int) -> _SessionRecord:
        record = self._sessions.get(session_id)
        if record is None or self._expired(record, self._clock()):
            raise AuthorizationError("session_expired")
        if record.generation != generation:
            raise AuthorizationError()
        return record

    def discard_unissued(self, session_id: bytes) -> None:
        """Drop a new session that never returned a handle to its caller."""
        with self._lock:
            self._sessions.pop(session_id, None)

    def issue(self, session_id: bytes, generation: int, connection: LiveConnection) -> str:
        """Issue a fresh authorization, superseding any previous one."""
        with self._lock:
            record = self._check_generation(session_id, generation)
            now = self._clock()
            record.generation += 1
            record.nonce = secrets.token_bytes(16)
            record.expires = now + self._limits.authorization_ttl_seconds
            record.last_activity = now
            header = _TOKEN_HEADER.pack(
                session_id, record.generation, record.nonce, now, record.expires
            )
        tag = self._mac(b"authorization", header + connection.canonical())
        return f"{_b64(header)}.{_b64(tag)}"

    def verify(self, handle: str, token: str, connection: LiveConnection) -> bytes:
        """Verify an authorization for this session and exact connection.

        Raises:
            AuthorizationError: If it is invalid, revoked, superseded or expired.
        """
        session_id = self._session_from_handle(handle)
        if not isinstance(token, str) or token.count(".") != 1:
            raise AuthorizationError()
        raw_header, raw_tag = token.split(".")
        header = _unb64(raw_header, _TOKEN_HEADER.size)
        tag = _unb64(raw_tag, 32)
        expected = self._mac(b"authorization", header + connection.canonical())
        valid_tag = hmac.compare_digest(tag, expected)
        token_session, generation, nonce, _issued, expires = _TOKEN_HEADER.unpack(header)
        same_session = hmac.compare_digest(token_session, session_id)
        if not (valid_tag and same_session):
            raise AuthorizationError()
        now = self._clock()
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None or self._expired(record, now):
                raise AuthorizationError("session_expired")
            if (
                record.nonce is None
                or generation != record.generation
                or not hmac.compare_digest(nonce, record.nonce)
            ):
                raise AuthorizationError()
            if now >= expires or now - record.last_activity >= self._limits.idle_timeout_seconds:
                record.nonce = None
                raise AuthorizationError("authorization_expired")
        return session_id

    def revoke(self, handle: str) -> None:
        """Revoke the session's current authorization. Idempotent; no provider call.

        Raises:
            AuthorizationError: If the handle itself is not genuine.
        """
        session_id = self._session_from_handle(handle)
        with self._lock:
            record = self._sessions.get(session_id)
            if record is not None:
                record.generation += 1
                record.nonce = None

    @contextmanager
    def admit(
        self, session_id: bytes, *, check: Callable[[], object] | None = None
    ) -> Iterator[None]:
        """Admit one LIVE operation against every LIVE limit, or refuse it.

        The concurrency slot is released on every exit path. An admitted
        operation counts toward the session and process budgets even if it
        then fails.
        """
        if not self._slots.acquire(blocking=False):
            raise LiveCapacityError("live_busy", retry_after=5)
        try:
            limits = self._limits
            with self._lock:
                if check is not None:
                    check()
                now = self._clock()
                record = self._sessions.get(session_id)
                if record is None or self._expired(record, now):
                    raise AuthorizationError("session_expired")
                session_window = limits.session_window_seconds
                process_window = limits.process_window_seconds
                while record.operations and now - record.operations[0] >= session_window:
                    record.operations.popleft()
                while self._process_ops and now - self._process_ops[0] >= process_window:
                    self._process_ops.popleft()
                if len(record.operations) >= limits.session_operations:
                    wait = limits.session_window_seconds - (now - record.operations[0])
                    raise LiveCapacityError("live_session_budget", retry_after=int(wait) + 1)
                if len(self._process_ops) >= limits.process_operations:
                    wait = limits.process_window_seconds - (now - self._process_ops[0])
                    raise LiveCapacityError("live_rate_limited", retry_after=int(wait) + 1)
                record.operations.append(now)
                self._process_ops.append(now)
                record.last_activity = now
            yield
        finally:
            self._slots.release()

    @contextmanager
    def admit_validation(self, session_id: bytes, generation: int) -> Iterator[None]:
        """Admit only the validation attempt that still owns this generation."""
        with self.admit(session_id, check=lambda: self._check_generation(session_id, generation)):
            yield

    @contextmanager
    def admit_authorized(
        self, handle: str, token: str, connection: LiveConnection
    ) -> Iterator[bytes]:
        """Verify and admit atomically with respect to revocation."""
        session_id = self._session_from_handle(handle)
        with self.admit(session_id, check=lambda: self.verify(handle, token, connection)):
            yield session_id

    def session_info(self, session_id: bytes) -> LiveSessionInfo:
        """Report remaining budget and expiry for a session."""
        now = self._clock()
        limits = self._limits
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return LiveSessionInfo(0, 0, 0, int(limits.idle_timeout_seconds))
            used = sum(now - t < limits.session_window_seconds for t in record.operations)
            return LiveSessionInfo(
                operations_remaining=max(0, limits.session_operations - used),
                authorization_expires_in=max(0, int(record.expires - now)) if record.nonce else 0,
                session_expires_in=max(
                    0, int(limits.session_lifetime_seconds - (now - record.created))
                ),
                idle_timeout=int(limits.idle_timeout_seconds),
            )


# -- per-caller public admission (UI boundary) -------------------------------------------
#
# The API sees only the Streamlit container, so per-caller fairness is enforced in the
# Streamlit server, the only tier that receives ingress metadata. Azure Container Apps
# ingress appends the address it observed to X-Forwarded-For. Microsoft documents that
# only the rightmost value is provided by the platform; every earlier value is
# client-controlled. Only that rightmost value is used. It identifies a network address,
# not a person: visitors behind one NAT share a budget, and a distributed client is limited
# only by the process-wide LIVE and API limits, which remain in force.

UNIDENTIFIED_CALLER = "unidentified"
_CALLER_MESSAGES = {
    "caller_rate_limited": "Too many requests from your network address. Try again shortly.",
    "caller_busy": "A LIVE request from your network address is still running. Try again "
    "shortly.",
    "caller_capacity": "The demo is handling too many visitors. Try again later.",
}


class CallerLimitError(RagError):
    """A per-caller request limit was reached. Fixed code and message, no caller data."""

    def __init__(self, code: str, retry_after: int = 10) -> None:
        """Create the error for one of the fixed per-caller codes."""
        self.code = code if code in _CALLER_MESSAGES else "caller_rate_limited"
        self.public_message = _CALLER_MESSAGES[self.code]
        self.retry_after = max(1, int(retry_after))
        super().__init__(self.public_message)


def caller_network(forwarded_for: object) -> str:
    """Return the ingress-observed caller network from X-Forwarded-For values.

    Only the rightmost entry of the last header value is read: Azure Container Apps
    ingress appends it, and every earlier entry is client-controlled. IPv4 (including
    IPv4-mapped IPv6) is kept as one address; IPv6 is grouped by /64, the smallest
    prefix a single client normally controls. Anything missing or malformed maps to
    one shared :data:`UNIDENTIFIED_CALLER` bucket, so it can never mint fresh budgets.
    """
    if not isinstance(forwarded_for, list | tuple) or not forwarded_for:
        return UNIDENTIFIED_CALLER
    last = forwarded_for[-1]
    if not isinstance(last, str):
        return UNIDENTIFIED_CALLER
    text = last[last.rfind(",") + 1:].strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    if not text or len(text) > 45 or "%" in text:
        return UNIDENTIFIED_CALLER
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return UNIDENTIFIED_CALLER
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if address.is_loopback or address.is_unspecified or address.is_multicast:
        return UNIDENTIFIED_CALLER
    if isinstance(address, ipaddress.IPv6Address):
        return str(ipaddress.IPv6Network((address, 64), strict=False))
    return str(address)


@dataclass(frozen=True, slots=True)
class CallerBudget:
    """At most ``limit`` admissions per caller per rolling ``window_seconds``."""

    limit: int
    window_seconds: float


class CallerThrottle:
    """Bounded, thread-safe per-caller rate and in-flight limits.

    Callers are stored only as HMAC digests under a random process-local key, never
    as raw addresses. At most ``max_callers`` callers are tracked. When full, expired
    callers are pruned; if none can be pruned, new callers are refused (fail closed)
    and no active caller is evicted, so rotating addresses cannot reset a budget.
    """

    def __init__(
        self,
        budgets: tuple[CallerBudget, ...],
        *,
        max_callers: int = 2048,
        max_in_flight: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the throttle."""
        if not budgets or any(b.limit < 1 or b.window_seconds <= 0 for b in budgets):
            raise ValueError("At least one positive caller budget is required")
        self._budgets = budgets
        self._horizon = max(b.window_seconds for b in budgets)
        self._max_callers = max_callers
        self._max_in_flight = max_in_flight
        self._clock = clock
        self._key = secrets.token_bytes(32)
        self._lock = threading.Lock()
        self._calls: dict[bytes, deque[float]] = {}
        self._in_flight: dict[bytes, int] = {}

    def __repr__(self) -> str:
        """Describe the throttle without caller data."""
        return f"CallerThrottle(callers={len(self._calls)})"

    def __len__(self) -> int:
        """Return the number of tracked callers."""
        return len(self._calls)

    def _digest(self, network: str) -> bytes:
        return hmac.new(self._key, network.encode("utf-8"), hashlib.sha256).digest()[:16]

    def _prune(self, now: float) -> None:
        expired = [
            digest for digest, calls in self._calls.items()
            if digest not in self._in_flight and now - calls[-1] >= self._horizon
        ]
        for digest in expired:
            del self._calls[digest]

    def admit(self, network: str) -> None:
        """Count one request for ``network`` against every budget, or refuse it.

        Raises:
            CallerLimitError: ``caller_rate_limited`` or ``caller_capacity``.
        """
        digest = self._digest(network)
        with self._lock:
            self._admit(digest)

    def _admit(self, digest: bytes) -> None:
        """Count a request while holding the throttle lock."""
        now = self._clock()
        calls = self._calls.get(digest)
        if calls is None:
            if len(self._calls) >= self._max_callers:
                self._prune(now)
            if len(self._calls) >= self._max_callers:
                raise CallerLimitError("caller_capacity", retry_after=60)
            calls = self._calls[digest] = deque()
        while calls and now - calls[0] >= self._horizon:
            calls.popleft()
        for budget in self._budgets:
            recent = [t for t in calls if now - t < budget.window_seconds]
            if len(recent) >= budget.limit:
                wait = budget.window_seconds - (now - recent[0])
                raise CallerLimitError("caller_rate_limited", retry_after=int(wait) + 1)
        calls.append(now)

    @contextmanager
    def in_flight(self, network: str) -> Iterator[None]:
        """Admit the request and hold an in-flight slot for the duration of the block.

        Raises:
            CallerLimitError: the caller is busy or a budget or capacity is exhausted.
        """
        if self._max_in_flight is None:
            self.admit(network)
            yield
            return
        digest = self._digest(network)
        with self._lock:
            held = self._in_flight.get(digest, 0)
            if held >= self._max_in_flight:
                raise CallerLimitError("caller_busy", retry_after=5)
            self._admit(digest)
            self._in_flight[digest] = held + 1
        try:
            yield
        finally:
            with self._lock:
                left = self._in_flight[digest] - 1
                if left:
                    self._in_flight[digest] = left
                else:
                    del self._in_flight[digest]


@dataclass(frozen=True, slots=True)
class LiveGrant:
    """The result of a successful validation."""

    session_handle: str = field(repr=False)
    authorization: str = field(repr=False)
    session: LiveSessionInfo
    resources: Mapping[str, str]


class LiveGateway:
    """Entry point for LIVE validation, execution and revocation.

    Args:
        limits: LIVE limits.
        transport_factory: Builds per-provider transports; defaults to
            :class:`PinnedTransport`. Tests inject a factory backed by a
            simulated network.
        clock: Monotonic clock for authorization metadata.
    """

    def __init__(
        self,
        limits: LiveLimits | None = None,
        transport_factory: TransportFactory | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the gateway and its authority."""
        self.limits = limits if limits is not None else LiveLimits()
        self.authority = LiveAuthority(self.limits, clock)
        self._factory = (
            transport_factory
            if transport_factory is not None
            else pinned_transport_factory(self.limits)
        )

    def __repr__(self) -> str:
        """Describe the gateway without secrets."""
        return f"LiveGateway({self.authority!r})"

    def validate(self, connection: LiveConnection, handle: str | None) -> LiveGrant:
        """Probe the connection (paid) and issue an authorization on success.

        Any previous authorization for the session is revoked first, so a
        failed validation leaves no usable authorization behind.
        """
        session_id, generation = self.authority.open_session(handle)
        try:
            with self.authority.admit_validation(session_id, generation):
                deadline = Deadline(self.limits.operation_deadline_seconds)
                build_live_pipeline(connection, deadline, self._factory).probe()
                if deadline.remaining() <= 0:
                    raise LiveProviderError("timeout")
            token = self.authority.issue(session_id, generation, connection)
        except Exception:
            if handle is None:
                self.authority.discard_unissued(session_id)
            raise
        return LiveGrant(
            session_handle=self.authority.handle_for(session_id),
            authorization=token,
            session=self.authority.session_info(session_id),
            resources=connection.resources(),
        )

    def run[T](
        self,
        handle: str,
        token: str,
        connection: LiveConnection,
        operation: Callable[[RagPipeline], T],
    ) -> tuple[T, LiveSessionInfo]:
        """Run one authorized, admitted, request-scoped LIVE operation."""
        with self.authority.admit_authorized(handle, token, connection) as session_id:
            deadline = Deadline(self.limits.operation_deadline_seconds)
            result = operation(build_live_pipeline(connection, deadline, self._factory).pipeline)
            if deadline.remaining() <= 0:
                raise LiveProviderError("timeout")
        return result, self.authority.session_info(session_id)

    def revoke(self, handle: str) -> None:
        """Revoke the session's authorization without any provider call."""
        self.authority.revoke(handle)
