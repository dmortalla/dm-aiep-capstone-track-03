"""Authoritative application service integrating the accepted C01-C05 components.

The HTTP layer (:mod:`knowledge_rag.api`) and the Streamlit UI only translate
requests and render results. All behaviour lives here and in the accepted
modules it reuses:

- C01 :class:`~knowledge_rag.pipeline.RagPipeline` for ingestion and cited
  answers;
- C02 :func:`~knowledge_rag.agent.build_rag_agent` for the bounded tool agent;
- C03 :class:`~knowledge_rag.orchestration.Orchestrator` for retrieval and
  verification;
- C04 :class:`~knowledge_rag.evaluation.EvaluationRunner` for the
  deterministic evaluation suite.

Execution mode is explicit and never changes silently:

- ``offline``: deterministic local providers, no credentials, no network.
- ``live``: the accepted Azure adapters, built only from validated
  ``AZURE_*`` settings. If the settings are invalid, the service is
  *not ready* and every domain operation raises
  :class:`ServiceUnavailableError`. It never falls back to offline.

The C04 evaluation always runs the offline suite and is labelled as such,
so simulated results are never presented as live evidence.

Public demonstration (D1): ``KNOWLEDGE_RAG_PUBLIC_DEMO=true`` marks an
anonymous, internet-facing deployment. It is enforced here, server side, not
by hiding UI controls:

- the mode must be ``offline``; any other mode gives a not-ready ``invalid``
  service, and no Azure pipeline or credential is ever constructed;
- caller-supplied documents are refused with
  :class:`OperationNotPermittedError`, so the shared index holds only the
  approved samples, which are preloaded at start-up.

The flag must be exactly ``true`` or ``false`` (default ``false``). Any other
value is treated as a misconfigured public deployment: not ready, with the
public restrictions applied.

LIVE BYOK (LIVE-01): ``KNOWLEDGE_RAG_BYOK_ENABLED=true`` enables request-scoped
LIVE execution with the user's own Azure connection (see
:mod:`knowledge_rag.byok`). It defaults to ``false``, and any other value
leaves it disabled. BYOK is independent of the environment-configured LIVE
mode above. It never reads ``AZURE_*`` settings, never takes the OFFLINE
service lock, and never falls back to OFFLINE results or owner credentials.
The flag is a deployment switch, not user authentication.
"""

import os
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from knowledge_rag.agent import AgentRun, build_rag_agent
from knowledge_rag.azure import build_azure_pipeline
from knowledge_rag.byok import (
    _PROVIDER_MESSAGES,
    LiveConnection,
    LiveConsentError,
    LiveGateway,
    LiveGrant,
    LiveProviderError,
    LiveSessionInfo,
)
from knowledge_rag.config import REQUIRED_ENV_VARS, AzureSettings
from knowledge_rag.errors import InvalidInputError, RagError
from knowledge_rag.evaluation import EvaluationRunner, default_suite, format_report
from knowledge_rag.local import (
    ExtractiveChatProvider,
    HashingEmbeddingProvider,
    InMemorySearchIndex,
)
from knowledge_rag.models import Answer, Document
from knowledge_rag.orchestration import OrchestrationRun, Orchestrator, classify_tool_failure
from knowledge_rag.pipeline import NO_ANSWER_TEXT, SYSTEM_PROMPT, PipelineConfig, RagPipeline

MODE_ENV_VAR = "KNOWLEDGE_RAG_MODE"
PUBLIC_DEMO_ENV_VAR = "KNOWLEDGE_RAG_PUBLIC_DEMO"
BYOK_ENV_VAR = "KNOWLEDGE_RAG_BYOK_ENABLED"
LIVE_LABEL = "LIVE"
LIVE_CITED_SYSTEM_PROMPT = (
    f"{SYSTEM_PROMPT}\n"
    "When asked to quote, copy the relevant source sentence verbatim and put its citation "
    "after the sentence, outside any quotation marks. Include the citation even if the "
    "question asks for only the quotation. Use a literal [n] marker with the number printed "
    "for the supporting source in this prompt. A filename, URL, or footnote reference "
    "does not satisfy the citation format. Use the exact no-answer reply above if the "
    "sources do not support an answer with a valid citation."
)
MAX_DOCUMENTS_PER_INGEST = 10
MAX_DOCUMENT_CHARS = 20_000
MAX_SOURCE_CHARS = 100

SAMPLE_DOCUMENTS: Mapping[str, str] = {
    "refund_policy.md": (
        "Customers may request a full refund within 30 days of purchase. "
        "Exchanges are allowed within 90 days. "
        "Digital gift cards are not eligible for refunds."
    ),
    "security_handbook.md": (
        "Passwords must be at least 14 characters long. "
        "Lost laptops must be reported to the security team within 24 hours. "
        "Multi-factor authentication is required for all company accounts."
    ),
    "onboarding_guide.md": (
        "New hires receive their equipment on the first day. "
        "The onboarding buddy program pairs each new hire with a senior colleague for 90 days."
    ),
}


class ExecutionMode(StrEnum):
    """How the service reaches its providers."""

    OFFLINE = "offline"
    LIVE = "live"
    INVALID = "invalid"


class ServiceUnavailableError(RagError):
    """Raised when the service is not ready, for example invalid live configuration."""


class OperationNotPermittedError(RagError):
    """Raised when an operation is disabled by the deployment, such as the public demo."""


def _classify_live_tool_failure(error: RagError) -> str:
    if isinstance(error, LiveProviderError):
        category = error.category
        if type(category) is str and category in _PROVIDER_MESSAGES:
            return category
    return classify_tool_failure(error)


@dataclass(frozen=True, slots=True)
class ServiceStatus:
    """Readiness and mode information.

    Attributes:
        mode: The configured execution mode.
        ready: Whether domain operations can run.
        evidence_label: ``OFFLINE`` or ``LIVE``, the label every result carries.
        detail: Why the service is not ready, as a fixed message naming only
            configuration keys, never values.
        indexed_chunks: Chunks in the local index, or ``None`` in live mode,
            where the Azure index size is not queried.
        samples: Names of the approved sample documents.
        missing_settings: Names of absent live settings (never their values).
        public_demo: Whether the public-demonstration restrictions apply.
        byok_enabled: Whether LIVE BYOK execution is available.
    """

    mode: ExecutionMode
    ready: bool
    evidence_label: str
    detail: str
    indexed_chunks: int | None
    samples: tuple[str, ...]
    missing_settings: tuple[str, ...] = ()
    public_demo: bool = False
    byok_enabled: bool = False


@dataclass(frozen=True, slots=True)
class CitationView:
    """A citation rendered for clients."""

    marker: int
    source: str
    chunk_id: str
    chunk_index: int


@dataclass(frozen=True, slots=True)
class AnswerView:
    """A grounded answer rendered for clients."""

    mode: str
    question: str
    text: str
    grounded: bool
    citations: tuple[CitationView, ...]


@dataclass(frozen=True, slots=True)
class AgentStepView:
    """One sanitized C02 step: no observations or tool payloads."""

    index: int
    kind: str
    tool: str
    error: str


@dataclass(frozen=True, slots=True)
class AgentView:
    """A C02 agent run rendered for clients."""

    mode: str
    completed: bool
    stop_reason: str
    tool_calls: int
    steps: tuple[AgentStepView, ...]
    answer: AnswerView | None
    error: str


@dataclass(frozen=True, slots=True)
class RoleView:
    """One C03 role record."""

    role: str
    status: str
    detail: str
    tool_actions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OrchestrationView:
    """A C03 orchestration run rendered for clients."""

    mode: str
    outcome: str
    retrieval_stop_reason: str
    roles: tuple[RoleView, ...]
    verification_outcome: str
    verification_detail: str
    evidence_sources: tuple[str, ...]
    answer: AnswerView | None
    error: str
    retrieval_failure: str = ""


@dataclass(frozen=True, slots=True)
class RateView:
    """One C04 metric."""

    name: str
    numerator: int
    denominator: int
    value: float | None
    definition: str


@dataclass(frozen=True, slots=True)
class CaseView:
    """One C04 case result."""

    case_id: str
    category: str
    expected_outcome: str
    observed_outcome: str | None
    verdict: str
    failure_kind: str
    known_limitation: str


@dataclass(frozen=True, slots=True)
class EvaluationView:
    """The C04 evaluation report rendered for clients."""

    evidence_label: str
    total: int
    passed: int
    failed: int
    errors: int
    known_limitation_failures: int
    unexpected_failures: int
    rates: tuple[RateView, ...]
    cases: tuple[CaseView, ...]
    report_text: str


@dataclass
class KnowledgeService:
    """Thread-safe facade over the accepted components.

    Build instances with :func:`build_service`. ``pipeline`` is ``None`` only
    when the service is not ready.
    """

    mode: ExecutionMode
    pipeline: RagPipeline | None
    not_ready_detail: str = ""
    missing_settings: tuple[str, ...] = ()
    public_demo: bool = False
    live: LiveGateway | None = field(default=None, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _evaluation: EvaluationView | None = field(default=None, repr=False)

    # -- status ---------------------------------------------------------------

    @property
    def evidence_label(self) -> str:
        """``OFFLINE`` or ``LIVE``: the label attached to every result."""
        return self.mode.value.upper()

    def status(self) -> ServiceStatus:
        """Return readiness and mode information.

        Returns:
            The current status. It never contains secret values.
        """
        indexed: int | None = None
        if self.pipeline is not None and isinstance(self.pipeline.index, InMemorySearchIndex):
            with self._lock:
                indexed = len(self.pipeline.index)
        return ServiceStatus(
            mode=self.mode,
            ready=self.pipeline is not None,
            evidence_label=self.evidence_label,
            detail=self.not_ready_detail or "ready",
            indexed_chunks=indexed,
            samples=tuple(SAMPLE_DOCUMENTS),
            missing_settings=self.missing_settings,
            public_demo=self.public_demo,
            byok_enabled=self.live is not None,
        )

    def _require_pipeline(self) -> RagPipeline:
        if self.pipeline is None:
            raise ServiceUnavailableError(self.not_ready_detail or "service is not ready")
        return self.pipeline

    # -- ingestion ------------------------------------------------------------

    def ingest_samples(self, names: Sequence[str]) -> int:
        """Ingest approved sample documents by name.

        Args:
            names: Sample names from :data:`SAMPLE_DOCUMENTS`.

        Returns:
            The number of chunks indexed.

        Raises:
            InvalidInputError: If a name is unknown, or none or duplicates are given.
            ServiceUnavailableError: If the service is not ready.
        """
        if (
            not isinstance(names, Sequence)
            or isinstance(names, str)
            or not names
            or len(names) > MAX_DOCUMENTS_PER_INGEST
            or not all(isinstance(name, str) for name in names)
            or len(set(names)) != len(names)
        ):
            raise InvalidInputError("names must be a non-empty list of distinct sample names")
        if any(name not in SAMPLE_DOCUMENTS for name in names):
            raise InvalidInputError("unknown sample documents")
        return self._ingest([Document(n, SAMPLE_DOCUMENTS[n]) for n in names])

    def ingest_documents(self, documents: Sequence[Document]) -> int:
        """Ingest caller-supplied text documents through the accepted C01 contract.

        Args:
            documents: Up to :data:`MAX_DOCUMENTS_PER_INGEST` documents with
                unique sources of at most :data:`MAX_SOURCE_CHARS` characters
                and text of at most :data:`MAX_DOCUMENT_CHARS` characters.

        Returns:
            The number of chunks indexed.

        Raises:
            OperationNotPermittedError: In the public demo, where only the
                approved samples may be indexed.
            InvalidInputError: If the batch violates these bounds.
            ServiceUnavailableError: If the service is not ready.
            ProviderError: If an embedding or index provider fails.
        """
        if self.public_demo:
            raise OperationNotPermittedError("caller-supplied documents are disabled")
        return self._ingest(documents)

    def _ingest(self, documents: Sequence[Document]) -> int:
        pipeline = self._require_pipeline()
        if (
            not isinstance(documents, Sequence)
            or not 1 <= len(documents) <= MAX_DOCUMENTS_PER_INGEST
        ):
            raise InvalidInputError(
                f"provide between 1 and {MAX_DOCUMENTS_PER_INGEST} documents per request"
            )
        for doc in documents:
            if (
                not isinstance(doc, Document)
                or not isinstance(doc.source, str)
                or not doc.source.strip()
                or len(doc.source) > MAX_SOURCE_CHARS
                or not isinstance(doc.text, str)
                or not doc.text.strip()
                or len(doc.text) > MAX_DOCUMENT_CHARS
            ):
                raise InvalidInputError(
                    f"each document needs a source of 1-{MAX_SOURCE_CHARS} characters "
                    f"and text of 1-{MAX_DOCUMENT_CHARS} characters"
                )
        sources = [d.source for d in documents]
        if len(set(sources)) != len(sources):
            raise InvalidInputError("document sources must be unique within a request")
        with self._lock:
            return pipeline.ingest(list(documents))

    # -- question answering, agent, orchestration --------------------------------

    def _answer_view(self, answer: Answer, label: str | None = None) -> AnswerView:
        return AnswerView(
            mode=label or self.evidence_label,
            question=answer.question,
            text=answer.text,
            grounded=answer.grounded,
            citations=tuple(
                CitationView(c.marker, c.source, c.chunk_id, c.chunk_index)
                for c in answer.citations
            ),
        )

    def ask(self, question: str, top_k: int | None = None) -> AnswerView:
        """Answer a question with C01 grounded retrieval and citations.

        Args:
            question: The question.
            top_k: Optional retrieval depth (1-20, validated by C01).

        Returns:
            The cited answer, or the explicit non-answer.

        Raises:
            InvalidInputError: If the question or ``top_k`` is invalid.
            ServiceUnavailableError: If the service is not ready.
            ProviderError: If a provider fails.
            CitationError: If the generated answer's citations are invalid.
        """
        pipeline = self._require_pipeline()
        with self._lock:
            return self._answer_view(pipeline.answer(question, top_k))

    def run_agent(self, question: str) -> AgentView:
        """Run the bounded C02 tool agent with its deterministic planner.

        Args:
            question: The question.

        Returns:
            The sanitized run summary.

        Raises:
            InvalidInputError: If the question is invalid.
            ServiceUnavailableError: If the service is not ready.
        """
        pipeline = self._require_pipeline()
        with self._lock:
            run: AgentRun = build_rag_agent(pipeline).run(question)
        return self._agent_view(run, self.evidence_label)

    def _agent_view(self, run: AgentRun, label: str) -> AgentView:
        return AgentView(
            mode=label,
            completed=run.completed,
            stop_reason=run.stop_reason.value,
            tool_calls=run.tool_calls,
            steps=tuple(
                AgentStepView(
                    index=s.index,
                    kind=s.action.kind if s.action is not None else "none",
                    tool=s.action.tool if s.action is not None else "",
                    error="Agent step failed." if s.error else "",
                )
                for s in run.steps
            ),
            answer=self._answer_view(run.answer, label) if run.answer is not None else None,
            error="The agent stopped before producing an answer." if run.error else "",
        )

    def orchestrate(self, question: str) -> OrchestrationView:
        """Run the C03 retrieval and verification orchestration.

        Args:
            question: The question.

        Returns:
            The orchestration summary. Rejected answers are withheld.

        Raises:
            InvalidInputError: If the question is invalid.
            ServiceUnavailableError: If the service is not ready.
        """
        pipeline = self._require_pipeline()
        with self._lock:
            run: OrchestrationRun = Orchestrator(pipeline).run(question)
        return self._orchestration_view(run, self.evidence_label)

    def _orchestration_view(self, run: OrchestrationRun, label: str) -> OrchestrationView:
        report = run.verification
        return OrchestrationView(
            mode=label,
            outcome=run.outcome.value,
            retrieval_stop_reason=run.retrieval_stop_reason.value,
            roles=tuple(
                RoleView(r.role, r.status, r.detail, tuple(r.tool_actions)) for r in run.roles
            ),
            verification_outcome=report.outcome.value if report is not None else "skipped",
            verification_detail=report.detail if report is not None else "",
            evidence_sources=tuple(sorted({e.source for e in run.evidence})),
            answer=self._answer_view(run.answer, label) if run.answer is not None else None,
            error=run.error,
            retrieval_failure=run.retrieval_failure,
        )

    # -- LIVE BYOK (request-scoped; never takes the OFFLINE service lock) ---------------

    def _live(self, consent: bool, cost_acknowledged: bool) -> LiveGateway:
        if self.live is None:
            raise OperationNotPermittedError("LIVE BYOK is disabled")
        if consent is not True or cost_acknowledged is not True:
            raise LiveConsentError()
        return self.live

    def live_validate(
        self,
        fields: Mapping[str, str],
        session_handle: str | None,
        *,
        consent: bool,
        cost_acknowledged: bool,
    ) -> LiveGrant:
        """Validate a BYOK connection with a minimal paid probe, then authorize it.

        Consent is checked before any connection parsing or provider call.

        Raises:
            OperationNotPermittedError: If BYOK is disabled.
            LiveError: For consent, endpoint, authorization or capacity failures.
            LiveProviderError: If a provider call fails.
        """
        gateway = self._live(consent, cost_acknowledged)
        return gateway.validate(LiveConnection.from_fields(**fields), session_handle)

    def live_ask(
        self,
        fields: Mapping[str, str],
        session_handle: str,
        authorization: str,
        question: str,
        *,
        consent: bool,
        cost_acknowledged: bool,
    ) -> tuple[AnswerView, LiveSessionInfo]:
        """LIVE grounded answer: 1 embedding, 1 search, at most 1 chat completion."""
        gateway = self._live(consent, cost_acknowledged)
        connection = LiveConnection.from_fields(**fields)
        answer, info = gateway.run(
            session_handle,
            authorization,
            connection,
            lambda pipeline: pipeline.answer(question, system_prompt=LIVE_CITED_SYSTEM_PROMPT),
        )
        return self._answer_view(answer, LIVE_LABEL), info

    def live_agent(
        self,
        fields: Mapping[str, str],
        session_handle: str,
        authorization: str,
        question: str,
        *,
        consent: bool,
        cost_acknowledged: bool,
    ) -> tuple[AgentView, LiveSessionInfo]:
        """LIVE agent with the deterministic planner (one answer tool call)."""
        gateway = self._live(consent, cost_acknowledged)
        connection = LiveConnection.from_fields(**fields)
        run, info = gateway.run(
            session_handle,
            authorization,
            connection,
            lambda pipeline: build_rag_agent(
                pipeline, answer_system_prompt=LIVE_CITED_SYSTEM_PROMPT
            ).run(question),
        )
        return self._agent_view(run, LIVE_LABEL), info

    def live_orchestrate(
        self,
        fields: Mapping[str, str],
        session_handle: str,
        authorization: str,
        question: str,
        *,
        consent: bool,
        cost_acknowledged: bool,
    ) -> tuple[OrchestrationView, LiveSessionInfo]:
        """LIVE retrieval then deterministic verification (at most 2 tool calls)."""
        gateway = self._live(consent, cost_acknowledged)
        connection = LiveConnection.from_fields(**fields)
        run, info = gateway.run(
            session_handle,
            authorization,
            connection,
            lambda pipeline: Orchestrator(
                pipeline, failure_classifier=_classify_live_tool_failure,
            ).run(question),
        )
        return self._orchestration_view(run, LIVE_LABEL), info

    def live_revoke(self, session_handle: str) -> None:
        """Revoke the session's LIVE authorization. No keys and no provider calls.

        Raises:
            OperationNotPermittedError: If BYOK is disabled.
            AuthorizationError: If the handle is not genuine.
        """
        if self.live is None:
            raise OperationNotPermittedError("LIVE BYOK is disabled")
        self.live.revoke(session_handle)

    # -- evaluation --------------------------------------------------------------

    def evaluation(self) -> EvaluationView:
        """Return the C04 deterministic evaluation report (always OFFLINE evidence).

        The suite uses its own fixtures and local providers, independent of the
        service mode. The result is computed once and cached.

        Returns:
            The evaluation report.
        """
        with self._lock:
            if self._evaluation is None:
                report = EvaluationRunner().run(default_suite())
                self._evaluation = EvaluationView(
                    evidence_label="OFFLINE",
                    total=report.total,
                    passed=report.passed,
                    failed=report.failed,
                    errors=report.errors,
                    known_limitation_failures=report.known_limitation_failures,
                    unexpected_failures=report.unexpected_failures,
                    rates=tuple(
                        RateView(r.name, r.numerator, r.denominator, r.value, r.definition)
                        for r in report.rates
                    ),
                    cases=tuple(
                        CaseView(
                            c.case_id,
                            c.category.value,
                            c.expected_outcome.value,
                            c.observed_outcome.value if c.observed_outcome is not None else None,
                            c.verdict.value,
                            c.failure_kind.value,
                            c.known_limitation,
                        )
                        for c in report.results
                    ),
                    report_text=format_report(report),
                )
            return self._evaluation


def build_offline_pipeline() -> RagPipeline:
    """Build the deterministic local pipeline (no credentials, no network).

    Returns:
        An empty pipeline backed by local providers.
    """
    return RagPipeline(
        HashingEmbeddingProvider(),
        InMemorySearchIndex(),
        ExtractiveChatProvider(NO_ANSWER_TEXT),
        PipelineConfig(chunk_size=400, chunk_overlap=40, top_k=3, max_context_chars=2000),
    )


def build_service(environ: Mapping[str, str] | None = None) -> KnowledgeService:
    """Build the service for the explicitly configured execution mode.

    ``KNOWLEDGE_RAG_MODE`` must be ``offline`` (the default when unset) or
    ``live``. Any other value, or ``live`` with invalid Azure settings, gives a
    not-ready service. It never falls back to a different mode.

    With ``KNOWLEDGE_RAG_PUBLIC_DEMO=true`` only ``offline`` is accepted, and
    the approved samples are preloaded. See the module docstring.

    ``KNOWLEDGE_RAG_BYOK_ENABLED`` must be exactly ``true`` to attach the LIVE
    BYOK gateway. Unset, ``false`` or any malformed value leaves it disabled.

    Args:
        environ: Environment mapping; defaults to ``os.environ``.

    Returns:
        The service. Constructing it makes no network calls.
    """
    env: Mapping[str, Any] = os.environ if environ is None else environ
    service = _build_mode_service(env)
    if str(env.get(BYOK_ENV_VAR, "false")).strip().lower() == "true":
        service.live = LiveGateway()
    return service


def _build_mode_service(env: Mapping[str, Any]) -> KnowledgeService:
    raw = str(env.get(MODE_ENV_VAR, ExecutionMode.OFFLINE.value)).strip().lower()
    public_raw = str(env.get(PUBLIC_DEMO_ENV_VAR, "false")).strip().lower()
    if public_raw not in ("true", "false"):
        return KnowledgeService(
            ExecutionMode.INVALID,
            None,
            not_ready_detail=f"{PUBLIC_DEMO_ENV_VAR} must be 'true' or 'false'",
            public_demo=True,
        )
    if public_raw == "true":
        if raw != ExecutionMode.OFFLINE.value:
            return KnowledgeService(
                ExecutionMode.INVALID,
                None,
                not_ready_detail=f"the public demo requires {MODE_ENV_VAR}=offline",
                public_demo=True,
            )
        public = KnowledgeService(ExecutionMode.OFFLINE, build_offline_pipeline(), public_demo=True)
        public.ingest_samples(list(SAMPLE_DOCUMENTS))
        return public
    if raw == ExecutionMode.OFFLINE.value:
        return KnowledgeService(ExecutionMode.OFFLINE, build_offline_pipeline())
    if raw != ExecutionMode.LIVE.value:
        return KnowledgeService(
            ExecutionMode.INVALID,
            None,
            not_ready_detail=f"{MODE_ENV_VAR} must be 'offline' or 'live'",
        )
    missing = tuple(name for name in REQUIRED_ENV_VARS if not str(env.get(name, "")).strip())
    if missing:
        return KnowledgeService(
            ExecutionMode.LIVE,
            None,
            not_ready_detail="live configuration incomplete; set the missing AZURE_* settings",
            missing_settings=missing,
        )
    try:
        settings = AzureSettings.from_env(env)
    except InvalidInputError:
        return KnowledgeService(
            ExecutionMode.LIVE,
            None,
            not_ready_detail="live configuration invalid; endpoints must be https:// origins",
        )
    return KnowledgeService(
        ExecutionMode.LIVE,
        build_azure_pipeline(
            settings,
            PipelineConfig(chunk_size=800, chunk_overlap=100, top_k=3, min_score=0.0),
        ),
    )
