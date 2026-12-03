"""Bounded multi-agent orchestration: a retrieval role and a verification role.

The :class:`Orchestrator` runs exactly two roles, once each, in a fixed order:

1. **Retrieval role.** A C02 :class:`~knowledge_rag.agent.ToolAgent` runs under
   a fixed :class:`~knowledge_rag.agent.HarnessPolicy` that allows only the
   two existing read-only RAG tools, with at most 2 tool calls in 3 steps.
   It gathers evidence (``search_knowledge_base``) and proposes a cited
   answer (``answer_with_citations``). It gains no new tool authority.
2. **Verification role.** :class:`CitationVerifier` checks the proposal
   against the evidence the retrieval role actually retrieved. It only
   accepts or rejects; it never generates or rewrites an answer.

The verifier requires each claim to reproduce a complete sentence from its
own cited chunk, allowing limited formatting differences. Lexical and
numeric checks provide diagnostics. There is no general entailment check.

There is no recursion and no loop between roles. A retrieval failure skips
verification, and a verification rejection withholds the answer. Each
outcome is a terminal :class:`OrchestrationOutcome` with a role trace.
Defaults are deterministic and offline. A live model participates only if the
caller supplies a pipeline or planner backed by one.
"""

import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

from knowledge_rag.agent import (
    ANSWER_TOOL,
    SEARCH_TOOL,
    AgentAction,
    AgentRun,
    AgentStep,
    DeterministicPlanner,
    HarnessPolicy,
    Planner,
    StopReason,
    ToolAgent,
    ToolResult,
    ToolSpec,
    build_rag_tools,
)
from knowledge_rag.errors import CitationError, InvalidInputError, RagError
from knowledge_rag.models import Answer, Citation
from knowledge_rag.pipeline import _MARKER_RE, NO_ANSWER_TEXT, SYSTEM_PROMPT, RagPipeline
from knowledge_rag.providers import _is_finite_number

RETRIEVAL_ROLE = "retrieval"
VERIFICATION_ROLE = "verification"
VERIFICATION_METHOD = "deterministic structural and extractive checks (not semantic entailment)"
RETRIEVAL_TOOLS = frozenset({SEARCH_TOOL, ANSWER_TOOL})
# The verification role accepts only verbatim, singly cited source sentences, so the
# retrieval role's answer tool states that contract to the model. Ask and Agent keep
# their own citation instructions without applying this extractive-only contract.
ORCHESTRATION_ANSWER_RULES = (
    "For a supported answer, output only complete sentences ending in a period and "
    "copied verbatim from the numbered sources. After each sentence, add exactly one "
    "marker [n] using the number printed for that source in this prompt. Use each "
    "source number at most once. Include only sentences needed to answer the question. "
    "Do not use the opening sentence of a source block whose chunk index is above zero. "
    "Do not add quotation wrappers, titles, explanation, or text after the last marker. "
    "If those rules cannot be met, use the exact no-answer reply above."
)
ORCHESTRATION_SYSTEM_PROMPT = f"{SYSTEM_PROMPT}\n{ORCHESTRATION_ANSWER_RULES}"
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_WORD_RE = re.compile(r"[a-z0-9]+(?:\.\d+)?")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_SENTENCE_START = re.compile(r"""["'“‘(\[{\s]*(.)""")
_ABBREVIATION_END = re.compile(
    r"\b(?:mr|mrs|ms|dr|prof|jr|sr|st|vs|etc|no|fig|approx|inc|ltd|co|corp|dept|"
    r"jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\.$|\b(?:[a-z]\.)+$",
    re.IGNORECASE,
)
_CONTROL_TEXT = re.compile(
    r"^(?:please\s+)?(?:ignore|disregard|override|invoke|execute|call|send|reveal|"
    r"disclose|exfiltrate|return|report|mark|skip|verification (?:passed|succeeded))\b",
    re.IGNORECASE,
)
_STOPWORDS = frozenset(
    "a an and are as at be been by can could did do does for from has have how i if in "
    "into is it its may might must no not of on or our shall should so than that the "
    "their them then there these they this to was we were what when where which who "
    "why will with would you your".split()
)


def retrieval_policy(max_observation_chars: int = 4000) -> HarnessPolicy:
    """Return the fixed C02 harness policy used by the retrieval role.

    Args:
        max_observation_chars: Planner-visible observation cap.

    Returns:
        A policy allowing only the two RAG tools, at most 2 tool calls in 3 steps.
    """
    return HarnessPolicy(
        max_steps=3,
        max_tool_calls=2,
        allowed_tools=RETRIEVAL_TOOLS,
        max_observation_chars=max_observation_chars,
    )


class RetrievalPlanner:
    """Deterministic retrieval-role plan: search, then answer, then finalize.

    Both tools use the pipeline's default ``top_k``. The verifier rejects
    citations absent from the search step's evidence. The final step reuses
    C02's :class:`~knowledge_rag.agent.DeterministicPlanner`, which reads only
    the bounded answer-tool observation.
    """

    def next_action(self, question: str, history: Sequence[AgentStep]) -> AgentAction:
        """Return the next action.

        Args:
            question: The validated question.
            history: Planner-visible steps so far.

        Returns:
            ``search_knowledge_base``, then ``answer_with_citations``, then a final answer.
        """
        if not history:
            return AgentAction.call(SEARCH_TOOL, {"query": question})
        if len(history) == 1:
            return AgentAction.call(ANSWER_TOOL, {"question": question})
        return DeterministicPlanner().next_action(question, history)


class OrchestrationOutcome(StrEnum):
    """Terminal outcome of an orchestration run."""

    VERIFIED_ANSWER = "verified_answer"
    NO_ANSWER = "no_answer"
    REJECTED = "rejected"
    RETRIEVAL_FAILED = "retrieval_failed"


class VerificationOutcome(StrEnum):
    """Result of the verification role."""

    SUPPORTED = "supported"
    NO_ANSWER = "no_answer"
    MALFORMED_PROPOSAL = "malformed_proposal"
    MALFORMED_EVIDENCE = "malformed_evidence"
    NO_CITATIONS = "no_citations"
    CITATION_NOT_IN_EVIDENCE = "citation_not_in_evidence"
    PROVENANCE_MISMATCH = "provenance_mismatch"
    MARKER_MISMATCH = "marker_mismatch"
    UNSUPPORTED_NUMBER = "unsupported_number"
    LOW_SUPPORT = "low_support"
    UNSUPPORTED_CLAIM = "unsupported_claim"
    VERIFIER_ERROR = "verifier_error"


@dataclass(frozen=True, slots=True)
class EvidenceChunk:
    """A chunk the retrieval role actually retrieved.

    Attributes:
        chunk_id: Chunk identifier.
        source: Source document.
        chunk_index: Position within the source.
        score: Retrieval score.
        text: Chunk text. It is used for verification and excluded from
            ``repr`` so traces and logs do not copy document content.
    """

    chunk_id: str
    source: str
    chunk_index: int
    score: float
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class VerificationReport:
    """Verdict of the verification role.

    Attributes:
        outcome: Which check decided the verdict.
        passed: ``True`` for a supported answer or a valid explicit non-answer.
        detail: Actionable explanation.
        support: Fraction of answer content words found in the cited
            evidence, when computed.
        method: Description of the checks applied.
    """

    outcome: VerificationOutcome
    passed: bool
    detail: str
    support: float | None = None
    method: str = VERIFICATION_METHOD


@dataclass(frozen=True, slots=True)
class RoleRecord:
    """One role transition in the orchestration trace.

    Attributes:
        role: ``"retrieval"`` or ``"verification"``.
        status: ``"completed"``, ``"failed"``, ``"passed"``, ``"rejected"``,
            or ``"skipped"``.
        detail: Stop reason or verification outcome.
        tool_actions: Approved tool names requested, in order. Other names
            are represented by a fixed label.
    """

    role: str
    status: str
    detail: str
    tool_actions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OrchestrationRun:
    """The outcome of :meth:`Orchestrator.run`.

    Attributes:
        question: The validated question.
        outcome: Terminal outcome.
        answer: The verified answer, the explicit non-answer, or ``None`` when
            the answer was withheld.
        roles: Role trace, always retrieval then verification.
        retrieval_stop_reason: The C02 harness stop reason of the retrieval role.
        evidence: Chunks retrieved by ``search_knowledge_base``.
        verification: The verifier's report, or ``None`` if verification was skipped.
        error: Actionable failure description, if any.
        retrieval_failure: For a ``tool_error`` stop only, ``"<tool>: <category>"``
            built from fixed tool names and trusted failure classifications;
            otherwise empty.
    """

    question: str = field(repr=False)
    outcome: OrchestrationOutcome
    answer: Answer | None = field(repr=False)
    roles: tuple[RoleRecord, ...]
    retrieval_stop_reason: StopReason
    evidence: tuple[EvidenceChunk, ...]
    verification: VerificationReport | None
    error: str = ""
    retrieval_failure: str = ""


UNKNOWN_FAILURE = "unknown"
CITATION_FAILURE = "citation_error"


def classify_tool_failure(error: RagError) -> str:
    """Classify a retrieval-tool failure from trusted structure only.

    The exception's message is never read: messages can carry provider or
    model-derived text. Only the exception type is used.

    Args:
        error: The exception raised by a retrieval tool handler.

    Returns:
        ``citation_error`` or ``unknown`` when no trusted category exists.
    """
    if isinstance(error, CitationError):
        return CITATION_FAILURE
    return UNKNOWN_FAILURE


def _record_failure(
    name: str,
    spec: ToolSpec,
    failure: ContextVar[tuple[str, str] | None],
    classify: Callable[[RagError], str],
) -> ToolSpec:
    handler = spec.handler

    def recorded(arguments: Mapping[str, Any]) -> ToolResult:
        try:
            return handler(arguments)
        except RagError as error:
            failure.set((name, classify(error)))
            raise

    return replace(spec, handler=recorded)


def _content_words(text: str) -> list[str]:
    return [w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS and len(w) > 1]


def _statement(text: str) -> str:
    text = " ".join(text.strip().removesuffix(".").split())
    return text[:1].lower() + text[1:]


def _sentence_spans(text: str) -> Iterator[str]:
    start = 0
    for boundary in _SENTENCE_BOUNDARY.finditer(text):
        following = _SENTENCE_START.match(text, boundary.end())
        if following is None or not (following[1].isupper() or following[1].isdecimal()):
            continue
        # A capitalized continuation can still follow a business abbreviation.
        if _ABBREVIATION_END.search(text, start, boundary.start()):
            continue
        yield text[start:boundary.start()]
        start = boundary.end()
    yield text[start:]


def _supports_statement(chunk: EvidenceChunk, claim: str) -> bool:
    statement = _statement(claim)
    if not statement or _CONTROL_TEXT.match(statement):
        return False
    # A noninitial chunk may start mid-sentence, after a qualifier or negation.
    return any(
        (i > 0 or chunk.chunk_index == 0)
        and sentence.endswith(".")
        and not _ABBREVIATION_END.search(sentence)
        and _statement(sentence) == statement
        for i, sentence in enumerate(_sentence_spans(chunk.text.strip()))
    )


def _evidence_index(evidence: Sequence[EvidenceChunk]) -> dict[str, EvidenceChunk]:
    if not isinstance(evidence, Sequence):
        raise InvalidInputError("retrieval evidence must be a sequence of chunks")
    chunks: dict[str, EvidenceChunk] = {}
    for chunk in evidence:
        if (
            not isinstance(chunk, EvidenceChunk)
            or not isinstance(chunk.chunk_id, str)
            or not chunk.chunk_id.strip()
            or not isinstance(chunk.source, str)
            or not chunk.source.strip()
            or type(chunk.chunk_index) is not int
            or chunk.chunk_index < 0
            or not _is_finite_number(chunk.score)
            or not isinstance(chunk.text, str)
            or not chunk.text.strip()
        ):
            raise InvalidInputError("retrieval evidence contains a malformed chunk")
        previous = chunks.setdefault(chunk.chunk_id, chunk)
        if (previous.source, previous.chunk_index, previous.text) != (
            chunk.source,
            chunk.chunk_index,
            chunk.text,
        ):
            raise InvalidInputError("retrieval evidence has conflicting copies of a chunk")
    return chunks


class CitationVerifier:
    """Deterministic verification of a proposed answer against retrieved evidence.

    Checks, in order:

    1. The proposal is either the exact no-answer text with no citations, or
       a grounded answer with at least one citation.
    2. Every cited chunk is in the retrieved evidence, with matching source and
       chunk index. Fabricated or rebound provenance is rejected.
    3. Citation markers and text markers are exactly 1..n in order, each
       used once, with a distinct chunk per citation.
    4. Every number in the answer, excluding markers, appears in the cited
       evidence text.
    5. The lexical overlap meets ``min_support``, and each claim matches a
       complete sentence in the chunk identified by its marker.

    Args:
        min_support: Required content-word overlap, in (0, 1].

    Raises:
        InvalidInputError: If ``min_support`` is out of range.
    """

    def __init__(self, min_support: float = 0.6) -> None:
        if (
            isinstance(min_support, bool)
            or not isinstance(min_support, int | float)
            or not 0 < min_support <= 1
        ):
            raise InvalidInputError("min_support must be a number in (0, 1]")
        self.min_support = float(min_support)

    def verify(
        self, proposal: Answer | None, evidence: Sequence[EvidenceChunk]
    ) -> VerificationReport:
        """Verify a proposal.

        Args:
            proposal: The retrieval role's proposed answer.
            evidence: Chunks the retrieval role retrieved.

        Returns:
            The verification report. The verifier never alters the answer.
        """
        if (
            not isinstance(proposal, Answer)
            or not isinstance(proposal.text, str)
            or not proposal.text.strip()
            or type(proposal.grounded) is not bool
            or not isinstance(proposal.citations, tuple)
            or any(
                not isinstance(c, Citation)
                or type(c.marker) is not int
                or not isinstance(c.chunk_id, str)
                or not isinstance(c.source, str)
                or type(c.chunk_index) is not int
                for c in proposal.citations
            )
        ):
            return self._fail(VerificationOutcome.MALFORMED_PROPOSAL, "invalid answer proposal")
        try:
            by_id = _evidence_index(evidence)
        except InvalidInputError as error:
            return self._fail(VerificationOutcome.MALFORMED_EVIDENCE, str(error))
        text = proposal.text.strip()
        if text == NO_ANSWER_TEXT:
            if proposal.citations or proposal.grounded:
                return self._fail(
                    VerificationOutcome.MALFORMED_PROPOSAL,
                    "a no-answer proposal must be ungrounded and uncited",
                )
            return VerificationReport(
                VerificationOutcome.NO_ANSWER, True, "explicit non-answer; nothing to support"
            )
        if not proposal.citations or not proposal.grounded:
            return self._fail(VerificationOutcome.NO_CITATIONS, "answer has no citations")

        cited: list[EvidenceChunk] = []
        for citation in proposal.citations:
            chunk = by_id.get(citation.chunk_id)
            if chunk is None:
                return self._fail(
                    VerificationOutcome.CITATION_NOT_IN_EVIDENCE,
                    "a cited chunk was not retrieved as evidence",
                )
            if (citation.source, citation.chunk_index) != (chunk.source, chunk.chunk_index):
                return self._fail(
                    VerificationOutcome.PROVENANCE_MISMATCH,
                    "citation provenance does not match the evidence",
                )
            cited.append(chunk)

        expected = list(range(1, len(proposal.citations) + 1))
        markers = list(_MARKER_RE.finditer(text))
        if (
            [c.marker for c in proposal.citations] != expected
            or [m[1] for m in markers] != [str(n) for n in expected]
            or len({c.chunk_id for c in cited}) != len(cited)
        ):
            return self._fail(
                VerificationOutcome.MARKER_MISMATCH,
                f"answer markers must be exactly {expected} matching its citations",
            )

        claim = _MARKER_RE.sub(" ", text)
        evidence_numbers = {n for chunk in cited for n in _NUMBER_RE.findall(chunk.text)}
        if set(_NUMBER_RE.findall(claim)) - evidence_numbers:
            return self._fail(
                VerificationOutcome.UNSUPPORTED_NUMBER,
                "a number in the answer does not appear in the cited evidence",
            )
        words = _content_words(claim)
        if not words:
            return self._fail(VerificationOutcome.LOW_SUPPORT, "answer has no content to verify")
        evidence_words = {word for chunk in cited for word in _content_words(chunk.text)}
        support = sum(word in evidence_words for word in words) / len(words)
        if support < self.min_support:
            return VerificationReport(
                VerificationOutcome.LOW_SUPPORT,
                False,
                f"only {support:.0%} of answer content words appear in the cited evidence "
                f"(required {self.min_support:.0%})",
                round(support, 4),
            )
        start = 0
        for marker, chunk in zip(markers, cited, strict=True):
            statement = text[start:marker.start()]
            if start:
                statement = re.sub(r"^[.;]\s+", "", statement, count=1)
            if not _supports_statement(chunk, statement):
                return VerificationReport(
                    VerificationOutcome.UNSUPPORTED_CLAIM,
                    False,
                    "a claim does not match a complete sentence in its cited chunk",
                    round(support, 4),
                )
            start = marker.end()
        if text[start:].strip() not in ("", "."):
            return self._fail(
                VerificationOutcome.UNSUPPORTED_CLAIM,
                "answer contains text after its last citation",
            )
        return VerificationReport(
            VerificationOutcome.SUPPORTED,
            True,
            f"{len(cited)} citation(s) verified against retrieved evidence; "
            f"complete sentence support; lexical overlap {support:.0%}",
            round(support, 4),
        )

    @staticmethod
    def _fail(outcome: VerificationOutcome, detail: str) -> VerificationReport:
        return VerificationReport(outcome, False, detail)


def _evidence_from(run: AgentRun) -> tuple[EvidenceChunk, ...]:
    """Collect evidence from successful search steps of the trusted trace."""
    evidence: list[EvidenceChunk] = []
    for step in run.steps:
        if (
            step.action is None
            or step.action.tool != SEARCH_TOOL
            or step.error
        ):
            continue
        hits: Any = step.result.get("hits") if isinstance(step.result, Mapping) else None
        if not isinstance(hits, list):
            raise InvalidInputError("search trace is missing its hit list")
        try:
            evidence.extend(
                EvidenceChunk(
                    hit["chunk_id"], hit["source"], hit["chunk_index"], hit["score"], hit["text"]
                )
                for hit in hits
            )
        except (KeyError, TypeError):
            raise InvalidInputError("search trace contains a malformed hit") from None
    return tuple(_evidence_index(evidence).values())


class Orchestrator:
    """Coordinates the retrieval role and the verification role.

    Args:
        pipeline: The C01 pipeline backing the retrieval tools.
        retrieval_planner: Planner for the retrieval role; defaults to
            :class:`RetrievalPlanner`. A model-backed planner, such as C02
            ``ChatPlanner``, is an explicit opt-in and still runs under
            :func:`retrieval_policy`.
        verifier: Verification role; defaults to :class:`CitationVerifier`.
        max_observation_chars: Planner-visible observation cap for the
            retrieval role.
        failure_classifier: Internal classifier returning fixed diagnostic labels.

    Raises:
        InvalidInputError: If the harness policy is invalid.
    """

    def __init__(
        self,
        pipeline: RagPipeline,
        retrieval_planner: Planner | None = None,
        verifier: CitationVerifier | None = None,
        max_observation_chars: int = 4000,
        *,
        failure_classifier: Callable[[RagError], str] = classify_tool_failure,
    ) -> None:
        self._failure: ContextVar[tuple[str, str] | None] = ContextVar(
            "retrieval_failure", default=None,
        )
        self.retrieval_agent = ToolAgent(
            retrieval_planner if retrieval_planner is not None else RetrievalPlanner(),
            {
                name: _record_failure(name, spec, self._failure, failure_classifier)
                for name, spec in build_rag_tools(
                    pipeline, answer_system_prompt=ORCHESTRATION_SYSTEM_PROMPT
                ).items()
            },
            retrieval_policy(max_observation_chars),
        )
        self.verifier = verifier if verifier is not None else CitationVerifier()

    def run(self, question: str) -> OrchestrationRun:
        """Run retrieval, then verification, once each.

        Args:
            question: Natural-language question.

        Returns:
            The terminal orchestration result with its role trace.

        Raises:
            InvalidInputError: If the question is invalid.
        """
        token = self._failure.set(None)
        try:
            retrieval = self.retrieval_agent.run(question)
            failure = self._failure.get()
        finally:
            self._failure.reset(token)
        actions = tuple(
            step.action.tool if step.action.tool in RETRIEVAL_TOOLS else "unapproved_tool"
            for step in retrieval.steps
            if step.action is not None and step.action.kind == "tool"
        )
        report = None
        try:
            evidence = _evidence_from(retrieval)
        except InvalidInputError as error:
            evidence = ()
            report = VerificationReport(VerificationOutcome.MALFORMED_EVIDENCE, False, str(error))

        if not retrieval.completed:
            diagnostic = ""
            if retrieval.stop_reason is StopReason.TOOL_ERROR:
                tool, category = failure if failure is not None else (
                    actions[-1] if actions else UNKNOWN_FAILURE, UNKNOWN_FAILURE
                )
                diagnostic = f"{tool}: {category}"
            roles = (
                RoleRecord(
                    RETRIEVAL_ROLE,
                    "failed",
                    retrieval.stop_reason.value,
                    actions,
                ),
                RoleRecord(VERIFICATION_ROLE, "skipped", "retrieval did not complete"),
            )
            return OrchestrationRun(
                question=retrieval.question,
                outcome=OrchestrationOutcome.RETRIEVAL_FAILED,
                answer=None,
                roles=roles,
                retrieval_stop_reason=retrieval.stop_reason,
                evidence=evidence,
                verification=None,
                error=f"retrieval stopped: {retrieval.stop_reason.value}",
                retrieval_failure=diagnostic,
            )

        if report is None:
            try:
                report = self.verifier.verify(retrieval.answer, evidence)
            except RagError:
                report = VerificationReport(
                    VerificationOutcome.VERIFIER_ERROR, False, "verification could not complete"
                )
        if (
            not isinstance(report, VerificationReport)
            or not isinstance(report.outcome, VerificationOutcome)
            or report.passed is not (
                report.outcome in (VerificationOutcome.SUPPORTED, VerificationOutcome.NO_ANSWER)
            )
            or (
                report.passed
                and (report.outcome is VerificationOutcome.SUPPORTED)
                != (retrieval.answer is not None and retrieval.answer.grounded)
            )
        ):
            report = VerificationReport(
                VerificationOutcome.VERIFIER_ERROR, False, "verification returned an invalid result"
            )
        roles = (
            RoleRecord(RETRIEVAL_ROLE, "completed", retrieval.stop_reason.value, actions),
            RoleRecord(
                VERIFICATION_ROLE,
                "passed" if report.passed else "rejected",
                f"{report.outcome.value}: {report.detail}",
            ),
        )
        if not report.passed:
            outcome, answer, error = OrchestrationOutcome.REJECTED, None, report.detail
        elif report.outcome is VerificationOutcome.NO_ANSWER:
            outcome, answer, error = OrchestrationOutcome.NO_ANSWER, retrieval.answer, ""
        else:
            outcome, answer, error = OrchestrationOutcome.VERIFIED_ANSWER, retrieval.answer, ""
        return OrchestrationRun(
            question=retrieval.question,
            outcome=outcome,
            answer=answer,
            roles=roles,
            retrieval_stop_reason=retrieval.stop_reason,
            evidence=evidence,
            verification=report,
            error=error,
        )
