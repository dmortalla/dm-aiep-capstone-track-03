"""FastAPI backend: HTTP translation over :mod:`knowledge_rag.service`.

Handlers validate requests with strict pydantic models, call the service,
and return JSON. They contain no RAG, agent, orchestration, or evaluation
logic. Errors are mapped to fixed, sanitized responses:

======================  ======  ===============================================
Condition               Status  Body ``error.code``
======================  ======  ===============================================
Request validation      422     ``invalid_request`` (field paths only, no input)
Body over size budget   413     ``request_too_large`` (checked before parsing)
Request rate exceeded   429     ``rate_limited`` (with ``Retry-After``)
InvalidInputError       400     ``invalid_input``
Operation not permitted 403     ``not_permitted`` (public-demo restrictions)
CitationError           502     ``answer_rejected``
ProviderError           502     ``provider_unavailable`` (no upstream detail)
ServiceUnavailableError 503     ``service_unavailable``
Anything else           500     ``internal_error``
======================  ======  ===============================================

FastAPI's built-in OpenTelemetry instrumentation is explicitly disabled. That
includes OTLP auto-configuration from environment variables, so no telemetry
leaves the process.

Every request except the ``/health`` and ``/ready`` probes counts against one
process-wide sliding-window limit (:data:`RATE_LIMIT_REQUESTS` per
:data:`RATE_LIMIT_WINDOW_SECONDS`). In the deployed topology the Streamlit
container is the API's only client, so client addresses carry no
information and a global budget is the honest bound. It caps CPU and queueing
from one abusive visitor, at the price that such a visitor can briefly
degrade the demo for others.

Run locally: ``uvicorn knowledge_rag.api:app --host 127.0.0.1 --port 8000``
"""

import logging
import math
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict
from threading import Lock
from typing import Annotated, Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from knowledge_rag.errors import CitationError, InvalidInputError, ProviderError
from knowledge_rag.models import Document
from knowledge_rag.service import (
    MAX_DOCUMENT_CHARS,
    MAX_DOCUMENTS_PER_INGEST,
    MAX_SOURCE_CHARS,
    KnowledgeService,
    OperationNotPermittedError,
    ServiceUnavailableError,
    build_service,
)

API_VERSION = "0.7.0"
MAX_REQUEST_BYTES = 2_500_000
RATE_LIMIT_REQUESTS = 120
RATE_LIMIT_WINDOW_SECONDS = 60.0
_UNMETERED_PATHS = frozenset({"/health", "/ready"})
_VALIDATION_FIELDS = frozenset(
    {"body", "question", "top_k", "names", "documents", "source", "text"}
)
TELEMETRY_DISABLED: dict[str, bool] = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}
_log = logging.getLogger("knowledge_rag.api")

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class QuestionRequest(_Strict):
    """A question for the ask, agent, or orchestration endpoints."""

    question: Question


class AskRequest(QuestionRequest):
    """A C01 question with a requested retrieval depth."""

    top_k: int = Field(default=3, ge=1, le=5)


class SampleIngestRequest(_Strict):
    """Approved sample documents to ingest, by name."""

    names: list[Annotated[str, StringConstraints(min_length=1, max_length=MAX_SOURCE_CHARS)]] = (
        Field(min_length=1, max_length=MAX_DOCUMENTS_PER_INGEST)
    )


class DocumentIn(_Strict):
    """One caller-supplied text document."""

    source: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_SOURCE_CHARS)
    ]
    text: Annotated[str, StringConstraints(min_length=1, max_length=MAX_DOCUMENT_CHARS)]


class DocumentIngestRequest(_Strict):
    """Caller-supplied documents to ingest."""

    documents: list[DocumentIn] = Field(min_length=1, max_length=MAX_DOCUMENTS_PER_INGEST)


def _error(
    status: int,
    code: str,
    message: str,
    fields: list[dict[str, object]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, object] = {"code": code, "message": message}
    if fields is not None:
        error["fields"] = fields
    return JSONResponse(status_code=status, content={"error": error}, headers=headers)


class RateLimiter:
    """Process-wide sliding-window request budget.

    Args:
        limit: Requests allowed per window.
        window: Window length in seconds.
        clock: Monotonic clock, injectable for tests.
    """

    def __init__(
        self, limit: int, window: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit = limit
        self._window = window
        self._clock = clock
        self._hits: deque[float] = deque()
        self._lock = Lock()

    def allow(self) -> bool:
        """Record a request if the budget allows it.

        Returns:
            ``True`` if the request may proceed.
        """
        with self._lock:
            now = self._clock()
            while self._hits and now - self._hits[0] >= self._window:
                self._hits.popleft()
            if len(self._hits) >= self._limit:
                return False
            self._hits.append(now)
            return True

    def retry_after(self) -> int:
        """Return whole seconds until the oldest counted request leaves the window."""
        with self._lock:
            if not self._hits:
                return 1
            return max(1, math.ceil(self._window - (self._clock() - self._hits[0])))


class _HttpBoundary:
    def __init__(self, app: ASGIApp, limiter: RateLimiter) -> None:
        self.app = app
        self.limiter = limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_probe = scope["method"] == "GET" and scope["path"] in _UNMETERED_PATHS
        if not is_probe and not self.limiter.allow():
            retry = {"Retry-After": str(self.limiter.retry_after())}
            await _error(
                429, "rate_limited", "Too many requests. Try again shortly.", headers=retry
            )(scope, receive, send)
            return

        started = False

        async def track_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            if scope["method"] == "POST":
                body = bytearray()
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > MAX_REQUEST_BYTES:
                        await _error(413, "request_too_large", "Request body is too large.")(
                            scope, receive, track_send
                        )
                        return
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
                original_receive = receive
                replay: Message = {"type": "http.request", "body": bytes(body), "more_body": False}

                async def receive_body() -> Message:
                    if replay:
                        message = dict(replay)
                        replay.clear()
                        return message
                    return await original_receive()

                receive = receive_body
            await self.app(scope, receive, track_send)
        except Exception:
            _log.error("unhandled error while handling request")
            if started:
                raise RuntimeError("HTTP response could not complete") from None
            await _error(500, "internal_error", "Internal server error.")(scope, receive, send)


def create_app(service: KnowledgeService | None = None) -> FastAPI:
    """Create the FastAPI application.

    Args:
        service: Service instance; defaults to :func:`build_service` from the
            process environment.

    Returns:
        The configured application.
    """
    svc = service if service is not None else build_service()
    public = svc.public_demo
    app = FastAPI(
        title="Knowledge Intelligence API",
        version=API_VERSION,
        telemetry=TELEMETRY_DISABLED,
        # The public demo exposes no interactive docs or schema routes.
        docs_url=None if public else "/docs",
        redoc_url=None if public else "/redoc",
        openapi_url=None if public else "/openapi.json",
    )
    app.add_middleware(
        _HttpBoundary, limiter=RateLimiter(RATE_LIMIT_REQUESTS, RATE_LIMIT_WINDOW_SECONDS)
    )
    app.state.service = svc

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {
                "loc": [
                    p if isinstance(p, int) or p in _VALIDATION_FIELDS else "field"
                    for p in e.get("loc", ())[:6]
                ],
                "type": str(e.get("type", ""))[:64],
            }
            for e in exc.errors()[:20]
        ]
        return _error(422, "invalid_request", "Request validation failed.", fields=fields)

    @app.exception_handler(ServiceUnavailableError)
    async def _unavailable(_request: Request, exc: ServiceUnavailableError) -> JSONResponse:
        return _error(503, "service_unavailable", str(exc))

    @app.exception_handler(InvalidInputError)
    async def _invalid(_request: Request, _exc: InvalidInputError) -> JSONResponse:
        return _error(400, "invalid_input", "The request violates application input rules.")

    @app.exception_handler(OperationNotPermittedError)
    async def _not_permitted(_request: Request, _exc: OperationNotPermittedError) -> JSONResponse:
        return _error(403, "not_permitted", "This operation is disabled in this deployment.")

    @app.exception_handler(CitationError)
    async def _citation(_request: Request, _exc: CitationError) -> JSONResponse:
        return _error(502, "answer_rejected", "The generated answer failed citation checks.")

    @app.exception_handler(ProviderError)
    async def _provider(_request: Request, _exc: ProviderError) -> JSONResponse:
        _log.warning("provider error while handling request")
        return _error(502, "provider_unavailable", "An upstream provider request failed.")

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is serving HTTP."""
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> JSONResponse:
        """Readiness: 200 only when domain operations can run."""
        status = svc.status()
        body = {
            "ready": status.ready,
            "mode": status.mode.value,
            "evidence_label": status.evidence_label,
            "detail": status.detail,
            "missing_settings": list(status.missing_settings),
            "public_demo": status.public_demo,
        }
        return JSONResponse(status_code=200 if status.ready else 503, content=body)

    @app.get("/api/v1/status")
    def status() -> dict[str, Any]:
        """Mode, readiness, index size, and approved samples."""
        s = svc.status()
        return {
            "api_version": API_VERSION,
            "mode": s.mode.value,
            "evidence_label": s.evidence_label,
            "ready": s.ready,
            "detail": s.detail,
            "indexed_chunks": s.indexed_chunks,
            "samples": list(s.samples),
            "missing_settings": list(s.missing_settings),
            "public_demo": s.public_demo,
        }

    @app.post("/api/v1/ingest/samples")
    def ingest_samples(body: SampleIngestRequest) -> dict[str, Any]:
        """Ingest approved sample documents by name."""
        chunks = svc.ingest_samples(body.names)
        return {"mode": svc.evidence_label, "ingested": body.names, "chunks": chunks}

    @app.post("/api/v1/ingest/documents")
    def ingest_documents(body: DocumentIngestRequest) -> dict[str, Any]:
        """Ingest caller-supplied text documents."""
        chunks = svc.ingest_documents([Document(d.source, d.text) for d in body.documents])
        return {
            "mode": svc.evidence_label,
            "ingested": [d.source for d in body.documents],
            "chunks": chunks,
        }

    @app.post("/api/v1/ask")
    def ask(body: AskRequest) -> dict[str, Any]:
        """Grounded question answering with citations (C01)."""
        return asdict(svc.ask(body.question, body.top_k))

    @app.post("/api/v1/agent")
    def agent(body: QuestionRequest) -> dict[str, Any]:
        """Bounded tool-agent run (C02)."""
        return asdict(svc.run_agent(body.question))

    @app.post("/api/v1/orchestrate")
    def orchestrate(body: QuestionRequest) -> dict[str, Any]:
        """Retrieval and verification orchestration (C03)."""
        return asdict(svc.orchestrate(body.question))

    @app.get("/api/v1/evaluation")
    def evaluation() -> dict[str, Any]:
        """Deterministic evaluation report (C04; always OFFLINE evidence)."""
        return asdict(svc.evaluation())

    return app


app = create_app()
