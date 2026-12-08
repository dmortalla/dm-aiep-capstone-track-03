"""Recruiter-facing UI for the Agentic Knowledge Intelligence System (C06).

Every action calls the FastAPI backend through
:class:`knowledge_rag.api_client.ApiClient`. The UI contains no RAG, agent,
orchestration, or evaluation logic. Retrieved and generated text is
untrusted, so it is rendered as plain text or table cells, never as Markdown
or HTML. Branding and labels are fixed strings; styling comes only from the
theme in ``.streamlit/config.toml`` (no custom CSS, HTML or JavaScript). The
approved DM AI Engineering artwork (header, footer logo, favicon) is read from
local files in ``assets/`` beside this module and rendered with native elements.

In the public demo every action also passes per-caller budgets keyed by the address
that Azure Container Apps ingress appends to X-Forwarded-For (the rightmost entry
only), and each caller may have one LIVE call in flight. That address is a network,
not an authenticated visitor.

LIVE BYOK (LIVE-01) appears only when the backend reports ``byok_enabled``.
The user's Azure connection, keys included, lives only in this browser
session's ``st.session_state``. It is never cached, shown, logged or placed in
URLs, and it is sent only to the internal backend with each authorized LIVE
request. Clear Credentials, End LIVE Session, switching to the OFFLINE Demo
and expiry all revoke the server-side authorization and drop the local keys.
Python cannot guarantee that memory is erased, and Streamlit keeps a
disconnected session for a short time before discarding it.

Run: ``streamlit run streamlit_app.py``, with the backend at
``KNOWLEDGE_RAG_API_URL`` (default ``http://127.0.0.1:8000``).
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any

import streamlit as st

from knowledge_rag.api_client import ApiClient, BackendError
from knowledge_rag.byok import CallerBudget, CallerLimitError, CallerThrottle, caller_network

APP_TITLE = "Agentic Knowledge Intelligence System"
APP_SUBTITLE = "AI Search Using Retrieval Augmented Generation on Microsoft Azure"
ATTRIBUTION = (
    "Developed from Techademy AI Engineering program requirements.",
    "Independent implementation, engineering enhancements, and deployment.",
)
# Approved DM AI Engineering artwork (byte copies of the Module 7/10 assets), resolved
# beside this file so the app works from any working directory. Never loaded remotely.
ASSETS = Path(__file__).resolve().parent / "assets"
BRAND_HEADER_ALT = (
    "DM AI Engineering. Enterprise AI/ML and Agentic Systems. "
    "Reliability, Safety, Observability."
)
EYEBROW = ":gray[**MODULE 11 · CAPSTONE TRACK 3 · AI KNOWLEDGE INTELLIGENCE SYSTEM**]"
BYLINE = (
    ":gray[Ask questions over enterprise knowledge and get answers grounded in cited "
    "sources, through bounded retrieval, a tool-using agent, a verifying orchestration "
    "and a deterministic evaluation suite.]"
)
TECHNOLOGIES = (
    "Azure AI Search", "Azure OpenAI", "Azure Container Apps", "FastAPI", "Streamlit",
    "Docker", "Model Context Protocol",
)
# Fixed author identity and destinations (Module 10 footer; GitHub profile because the
# Track 3 repository is private). Markdown links only: no HTML, no inline SVG.
AUTHOR_NAME = "**Darrell Mortalla**"
AUTHOR_TAGLINE = "*Independent AI Engineering*"
FOOTER_LINKS = (
    ("GitHub", ":material/code:", "https://github.com/dmortalla"),
    ("LinkedIn", ":material/work:", "https://www.linkedin.com/in/darrell-mortalla-77857012a"),
    ("Portfolio", ":material/language:", "https://dmortalla.dev"),
)
SECTIONS = {
    "Knowledge": ":material/library_books: Knowledge",
    "Ask": ":material/question_answer: Ask",
    "Agent": ":material/smart_toy: Agent",
    "Orchestration": ":material/account_tree: Orchestration",
    "Evaluation": ":material/fact_check: Evaluation",
}
CITATION_COLUMNS = {
    "marker": st.column_config.TextColumn("Citation", width="small"),
    "source": st.column_config.TextColumn("Source document"),
    "chunk": st.column_config.NumberColumn("Chunk", width="small"),
}
OFFLINE_MODE = "Offline Demo"
LIVE_MODE = "LIVE Azure AI"
MODE_LABELS = {
    OFFLINE_MODE: f":material/science: {OFFLINE_MODE}",
    LIVE_MODE: ":material/cloud: LIVE Azure AI",
}
# (field, label, placeholder, secret). These are the only LIVE connection fields.
LIVE_FIELDS = (
    ("search_endpoint", "Azure AI Search endpoint", "https://<service>.search.windows.net", False),
    ("search_index", "Search index name", "existing-index-name", False),
    ("search_query_key", "Search query key (read-only)", "", True),
    ("openai_endpoint", "Azure OpenAI endpoint", "https://<resource>.openai.azure.com", False),
    ("openai_api_key", "Azure OpenAI key", "", True),
    ("embedding_deployment", "Embedding deployment", "text-embedding-3-small", False),
    ("chat_deployment", "Chat deployment", "gpt-4.1-nano", False),
    ("vector_field", "Vector field (optional)", "content_vector", False),
)
DEFAULT_VECTOR_FIELD = "content_vector"
LIVE_AUTH_CODES = {"authorization_invalid", "authorization_expired", "session_expired"}
LIVE_IDLE_SECONDS = 900
# Per-caller budgets for the public demo, keyed by the ingress-observed network address
# (see knowledge_rag.byok.caller_network). They sit under the per-session limit and the
# process-wide API and LIVE limits, which all stay in force.
CALLER_ACTION_BUDGETS = (CallerBudget(40, 60.0),)
CALLER_LIVE_BUDGETS = (CallerBudget(10, 60.0), CallerBudget(60, 3600.0))
CALLER_LIVE_IN_FLIGHT = 1
PUBLIC_STATUS_TTL = 10.0
LIVE_CONNECT_GUIDANCE = (
    "Complete all required configuration fields, enter your Azure credentials, and check "
    "both consent boxes before clicking Validate Connection."
)

st.set_page_config(
    page_title="Agentic Knowledge Intelligence System",
    page_icon=str(ASSETS / "favicon.png"),
    layout="wide",
)


def brand_footer() -> None:
    """Render the author signature, links and academic attribution from fixed values."""
    st.divider()
    with st.container(
        border=True, horizontal=True, horizontal_alignment="distribute",
        vertical_alignment="center", gap="medium", key="brand_footer",
    ):
        with st.container(horizontal=True, vertical_alignment="center", gap="medium",
                          width="content"):
            st.image(str(ASSETS / "ad-astra-logo.png"), width=103, alt="DM Ad Astra logo")
            st.markdown(f"{AUTHOR_NAME}  \n{AUTHOR_TAGLINE}", width="content")
        with st.container(horizontal=True, vertical_alignment="center", gap="large",
                          width="content"):
            for label, icon, url in FOOTER_LINKS:
                st.markdown(f"{icon} [{label}]({url})", width="content")
    st.caption("  \n".join(ATTRIBUTION))


@st.cache_resource
def get_client() -> ApiClient:
    """Return the shared backend client."""
    return ApiClient.from_env()


class PublicStatusCache:
    """Share one ready public status across sessions, with a serialized refresh."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._status: dict[str, Any] | None = None
        self._expires_at = 0.0

    def read(self, client: ApiClient) -> dict[str, Any]:
        """Read backend status. Cache only a ready public response."""
        with self._lock:
            if self._status is not None and time.monotonic() < self._expires_at:
                return self._status
            status = client.status()
            if status.get("public_demo") and status["ready"]:
                self._status = status
                self._expires_at = time.monotonic() + PUBLIC_STATUS_TTL
            return status


@st.cache_resource
def get_status_cache() -> PublicStatusCache:
    """Return the process-wide cache of credential-free backend status."""
    return PublicStatusCache()


@st.cache_resource
def get_caller_throttles() -> tuple[CallerThrottle, CallerThrottle]:
    """Return the process-wide per-caller throttles: all actions, and LIVE operations."""
    return (
        CallerThrottle(CALLER_ACTION_BUDGETS),
        CallerThrottle(CALLER_LIVE_BUDGETS, max_in_flight=CALLER_LIVE_IN_FLIGHT),
    )


def current_caller() -> str:
    """Return the caller's network from the ingress-appended X-Forwarded-For entry only."""
    return caller_network(st.context.headers.get_all("X-Forwarded-For"))


@contextmanager
def live_in_flight(public_demo: bool) -> Iterator[None]:
    """Hold the caller's single LIVE in-flight slot for one backend LIVE call."""
    if not public_demo:
        yield
        return
    with get_caller_throttles()[1].in_flight(current_caller()):
        yield


def show_backend_error(error: BackendError) -> None:
    """Render a sanitized backend error."""
    st.error("The backend could not complete the request.", title="Backend error")
    st.text(f"{error.code}: {error.message}")


def allow_action(public_demo: bool) -> bool:
    """Apply the public session limit and per-caller action budget."""
    if not public_demo:
        return True
    now = time.monotonic()
    actions = [when for when in st.session_state.get("public_actions", []) if now - when < 60]
    if len(actions) >= 12:
        st.warning("Too many requests in this session. Try again shortly.")
        return False
    try:
        action_throttle, _ = get_caller_throttles()
        action_throttle.admit(current_caller())
    except CallerLimitError as exc:
        st.warning(exc.public_message)
        return False
    st.session_state["public_actions"] = [*actions, now]
    return True


def mode_badge(label: str) -> None:
    """Render the evidence label so offline output is never mistaken for live."""
    if label == "LIVE":
        st.badge("LIVE Azure evidence", icon=":material/cloud_done:", color="green")
    elif label == "OFFLINE":
        st.badge("Offline deterministic evidence", icon=":material/science:", color="orange")


def answer_panel(text: str, grounded: bool | None = None) -> None:
    """Render an answer as plain text inside a bordered panel."""
    with st.container(border=True):
        st.markdown("**Answer**")
        st.text(text)
        if grounded is True:
            st.badge("Grounded in cited sources", icon=":material/verified:", color="green")
        elif grounded is False:
            st.badge("Not grounded (explicit non-answer)", icon=":material/block:", color="gray")


def live_clear_state(*, keep_endpoints: bool) -> None:
    """Drop local LIVE keys, authorization and connection (results are never stored).

    Widget values are overwritten rather than deleted. Assignment propagates to the
    mounted browser widget, but deletion leaves the old value in the browser form,
    where the next submission would send it again.
    """
    for name, _label, _placeholder, secret in LIVE_FIELDS:
        if secret or not keep_endpoints:
            st.session_state[f"live_{name}"] = ""
    st.session_state["live_consent"] = False
    st.session_state["live_cost_ack"] = False
    for key in ("live_connection", "live_auth"):
        st.session_state.pop(key, None)


def live_revoke() -> bool | None:
    """Revoke the server-side authorization. ``None`` when there is nothing to revoke."""
    handle = st.session_state.get("live_handle")
    if not handle or "live_auth" not in st.session_state:
        return None
    try:
        get_client().live_revoke(handle)
    except BackendError:
        return False
    return True


def live_end(reason: str, *, keep_endpoints: bool, to_offline: bool) -> None:
    """Revoke server-side, clear local credentials, and reset navigation when leaving LIVE."""
    confirmed = live_revoke()
    live_clear_state(keep_endpoints=keep_endpoints)
    if to_offline:
        st.session_state["execution_mode"] = OFFLINE_MODE
        st.session_state["section"] = "Knowledge"
    st.session_state["live_notice"] = (reason, confirmed)


def on_mode_change() -> None:
    """Leaving LIVE ends the LIVE context: no credential-bearing state stays active."""
    if st.session_state.get("execution_mode") != LIVE_MODE:
        live_end("LIVE session ended.", keep_endpoints=False, to_offline=True)


def live_expired() -> bool:
    """Apply the UI idle, authorization and absolute expiry before any LIVE action."""
    auth = st.session_state.get("live_auth")
    if not auth:
        return False
    now = time.monotonic()
    return (
        now - auth["last_activity"] >= LIVE_IDLE_SECONDS
        or now >= auth["auth_expires_at"]
        or now >= auth["session_expires_at"]
    )


def show_live_notice() -> None:
    """Report the outcome of the last LIVE clear, end or expiry."""
    notice = st.session_state.pop("live_notice", None)
    if not notice:
        return
    reason, confirmed = notice
    if confirmed is False:
        st.warning(
            f"{reason} Local credentials were cleared, but server-side revocation could "
            "not be confirmed. The server authorization expires automatically within "
            "30 minutes.",
            title="LIVE credentials cleared",
        )
    else:
        revoked = " The server-side authorization was revoked." if confirmed else ""
        st.info(f"{reason} Local credentials were cleared.{revoked}", title="LIVE")


def live_panel(public_demo: bool) -> object:
    """Render the LIVE connection panel and handle validation; return the status slot."""
    if st.session_state.pop("live_clear_pending", False):
        live_clear_state(keep_endpoints=True)
    if live_expired():
        live_end("LIVE authorization expired.", keep_endpoints=True, to_offline=False)
    show_live_notice()
    with st.container(border=True):
        st.subheader("LIVE Azure AI connection", anchor=False)
        st.caption(
            "Use your own Azure AI Search index (read-only, with a query key) and Azure "
            "OpenAI deployments. Your keys authorize calls to those resources, and the Azure "
            "account that owns them is charged. Keys are held temporarily in this session's "
            "server-side memory, masked in the form and sent to the approved Azure "
            "endpoints. Validating again revokes the previous authorization. Clear "
            "Credentials and End LIVE Session clear the keys from this session and request "
            "revocation of its app authorization. The app reports if revocation could not "
            "be confirmed. End LIVE Session returns you to OFFLINE. A request already "
            "running may still finish. Erasure of memory cannot be guaranteed."
        )
        st.info(LIVE_CONNECT_GUIDANCE, title="How to connect")
        # Submission happens only through Validate Connection (click, or Enter/Space on
        # the focused button); Enter in a field neither submits nor shows a hint.
        with st.form("live_connection_form", enter_to_submit=False):
            for name, label, placeholder, secret in LIVE_FIELDS:
                st.text_input(
                    label,
                    key=f"live_{name}",
                    type="password" if secret else "default",
                    autocomplete="new-password" if secret else "off",
                    placeholder=placeholder or None,
                    max_chars=256 if secret else 200,
                )
            st.checkbox(
                "I authorize this app to call my Azure resources with the keys above.",
                key="live_consent",
            )
            st.checkbox(
                "I understand the Azure account that owns these resources is charged for "
                "these calls, including validation.",
                key="live_cost_ack",
            )
            submitted = st.form_submit_button(
                "Validate Connection", icon=":material/verified_user:"
            )
        if submitted:
            live_validate(public_demo)
        # Filled by live_status() at the end of the run, so the counters include
        # any LIVE operation executed further down this page.
        slot = st.container()
        with st.container(horizontal=True, gap="small"):
            st.button(
                "Clear Credentials", key="live_clear", icon=":material/key_off:",
                on_click=live_end,
                kwargs={"reason": "Credentials cleared.", "keep_endpoints": True,
                        "to_offline": False},
            )
            st.button(
                "End LIVE Session", key="live_end", icon=":material/logout:",
                on_click=live_end,
                kwargs={"reason": "LIVE session ended.", "keep_endpoints": False,
                        "to_offline": True},
            )
    return slot


def live_status(slot: object) -> None:
    """Render the LIVE connection status cards into the panel's slot."""
    auth = st.session_state.get("live_auth")
    now = time.monotonic()
    with slot:  # type: ignore[attr-defined]
        with st.container(horizontal=True, gap="medium"):
            st.metric("LIVE connection", "Validated" if auth else "Not validated", border=True)
            st.metric(
                "Authorization expires",
                f"in {max(0, int((auth['auth_expires_at'] - now) // 60))} min" if auth else "-",
                border=True,
            )
            st.metric(
                "LIVE operations left", auth["operations_remaining"] if auth else "-", border=True
            )
        if auth:
            st.text(resources_line(auth["resources"]))


def resources_line(resources: dict[str, str]) -> str:
    """Describe the validated, non-secret Azure resources."""
    return (
        f"Azure resources: {resources['search_host']} / index {resources['search_index']}; "
        f"{resources['openai_host']} / {resources['embedding_deployment']}, "
        f"{resources['chat_deployment']}"
    )


def live_validate(public_demo: bool) -> None:
    """Validate the submitted connection (a paid probe) only with both consents."""
    fields = {name: st.session_state.get(f"live_{name}", "") for name, *_ in LIVE_FIELDS}
    fields["vector_field"] = fields["vector_field"] or DEFAULT_VECTOR_FIELD  # optional field
    if "live_auth" in st.session_state:
        confirmed = live_revoke()
        st.session_state.pop("live_auth", None)
        st.session_state.pop("live_connection", None)
        if confirmed is False:
            st.session_state["live_clear_pending"] = True
            st.session_state["live_notice"] = ("Connection changed.", False)
            st.rerun()
    if not (st.session_state.get("live_consent") and st.session_state.get("live_cost_ack")):
        st.warning(
            "Tick both consent boxes before validating. No Azure call was made.",
            title="Consent required",
        )
        return
    if not all(fields.values()):
        st.warning("Complete every connection field before validating.")
        return
    if not allow_action(public_demo):
        return
    try:
        with live_in_flight(public_demo):
            grant = get_client().live_validate(fields, st.session_state.get("live_handle"))
    except CallerLimitError as exc:
        st.warning(exc.public_message)
        return
    except BackendError as exc:
        if exc.code == "session_expired":
            st.session_state.pop("live_handle", None)
        show_backend_error(exc)
        return
    now = time.monotonic()
    session = grant["live_session"]
    st.session_state["live_handle"] = grant["session_handle"]
    st.session_state["live_connection"] = fields
    st.session_state["live_auth"] = {
        "token": grant["authorization"],
        "resources": grant["resources"],
        "auth_expires_at": now + session["authorization_expires_in"],
        "session_expires_at": now + session["session_expires_in"],
        "last_activity": now,
        "operations_remaining": session["operations_remaining"],
    }
    st.success("Connection validated. LIVE runs are enabled.", title="LIVE connection validated")


def live_call(operation: str, question: str, public_demo: bool) -> dict:
    """Run one authorized LIVE operation through the backend."""
    auth = st.session_state["live_auth"]
    method = {"ask": client.live_ask, "agent": client.live_agent,
              "orchestrate": client.live_orchestrate}[operation]
    try:
        with live_in_flight(public_demo):
            result = method(
                st.session_state["live_connection"], st.session_state["live_handle"],
                auth["token"], question,
            )
    except BackendError as exc:
        if exc.code in LIVE_AUTH_CODES:
            st.session_state.pop("live_auth", None)
            st.session_state.pop("live_connection", None)
            st.session_state["live_clear_pending"] = True
            st.session_state["live_notice"] = ("LIVE authorization is no longer active.", None)
            if exc.code == "session_expired":
                st.session_state.pop("live_handle", None)
            st.rerun()
        raise
    now = time.monotonic()
    session = result["live_session"]
    auth["last_activity"] = now
    auth["operations_remaining"] = session["operations_remaining"]
    auth["auth_expires_at"] = now + session["authorization_expires_in"]
    return result


def citations_table(citations: list[dict], key: str) -> None:
    """Render citations as a table."""
    st.markdown("**Citations**")
    if citations:
        st.dataframe(
            [
                {"marker": f"[{c['marker']}]", "source": c["source"], "chunk": c["chunk_index"]}
                for c in citations
            ],
            hide_index=True,
            key=key,
            column_config=CITATION_COLUMNS,
            alt="Citations supporting the answer",
        )
    else:
        st.caption("No citations.")


# -- header: branding, kept separate from execution evidence -------------------------

st.image(str(ASSETS / "brand-header.png"), width="stretch", output_format="PNG",
         alt=BRAND_HEADER_ALT)
st.markdown(EYEBROW)
st.title(APP_TITLE, anchor=False)
st.subheader(APP_SUBTITLE, anchor=False)
st.markdown(BYLINE)
with st.container(horizontal=True, gap="small", key="technologies"):
    for name in TECHNOLOGIES:
        st.badge(name, color="gray")
interface_caption = st.empty()
st.divider()

# -- execution status ----------------------------------------------------------------

try:
    client = get_client()
    status = get_status_cache().read(client)
except BackendError as exc:
    if "live_auth" in st.session_state or "live_connection" in st.session_state:
        live_clear_state(keep_endpoints=False)
        st.warning(
            "Local LIVE credentials were cleared. Server-side revocation could not be confirmed.",
            title="LIVE credentials cleared",
        )
    show_backend_error(exc)
    brand_footer()
    st.stop()

interface_caption.caption(
    f"FastAPI backend · Streamlit interface · API version {status['api_version']}"
)
with st.container(horizontal=True, gap="small", vertical_alignment="center"):
    st.markdown("**Execution evidence**")
    if status["ready"]:
        mode_badge(status["evidence_label"])
with st.container(horizontal=True, gap="medium"):
    mode = status["mode"]
    st.metric("Mode", "Offline" if mode == "offline" else mode.upper(), border=True)
    st.metric("Ready", "Yes" if status["ready"] else "No", border=True)
    if status["indexed_chunks"] is not None:
        st.metric("Indexed chunks", status["indexed_chunks"], border=True)
if not status["ready"]:
    st.warning("Domain operations are unavailable.", title="Backend not ready")
    st.text(status["detail"])
    if status["missing_settings"]:
        st.caption("Missing settings: " + ", ".join(status["missing_settings"]))
byok_enabled = bool(status.get("byok_enabled"))
if status.get("public_demo"):
    st.info(
        (
            "The Offline Demo uses approved sample knowledge, and its answers come from "
            "deterministic extractive code, not a live Azure AI model. LIVE Azure AI uses only "
            "the Azure resources and keys you provide."
        )
        if byok_enabled
        else (
            "Approved sample knowledge only. Answers come from deterministic extractive "
            "code, not a live Azure AI model. LIVE providers are disabled."
        ),
        title="Public demo",
        icon=":material/shield:",
    )
if not byok_enabled and (
    "live_auth" in st.session_state or "live_connection" in st.session_state
):
    live_clear_state(keep_endpoints=False)  # BYOK was switched off server-side
live_mode = False
live_slot = None
if byok_enabled:
    st.segmented_control(
        "Execution mode",
        list(MODE_LABELS),
        format_func=MODE_LABELS.get,
        default=OFFLINE_MODE,
        required=True,
        key="execution_mode",
        on_change=on_mode_change,
    )
    live_mode = st.session_state.get("execution_mode") == LIVE_MODE
    if live_mode:
        live_slot = live_panel(bool(status.get("public_demo")))
    else:
        show_live_notice()
live_ready = live_mode and "live_auth" in st.session_state

# -- navigation -----------------------------------------------------------------------

section = st.segmented_control(
    "Section",
    list(SECTIONS),
    format_func=SECTIONS.get,
    default="Knowledge",
    required=True,
    key="section",
    width="stretch",
)

if section == "Knowledge" and live_mode:
    st.header("Your Azure AI Search index", anchor=False)
    st.info(
        "LIVE Azure AI queries your existing Azure AI Search index read-only with a query "
        "key. It never writes, creates or deletes anything. Sample ingestion applies to the "
        "Offline Demo only.",
        title="Read-only knowledge",
        icon=":material/lock:",
    )

elif section == "Knowledge":
    st.header("Approved sample knowledge", anchor=False)
    if status.get("public_demo"):
        st.caption("The samples are preloaded. Ingesting them again is safe and idempotent.")
    else:
        st.caption("Index the approved sample documents used by every workflow.")
    with st.form("ingest_form"):
        names = st.pills(
            "Sample documents",
            status["samples"],
            selection_mode="multi",
            default=status["samples"],
            key="samples",
            format_func=lambda name: f":material/description: {name}",
        )
        submitted = st.form_submit_button("Ingest Selected Samples", icon=":material/upload:")
    if submitted:
        if not names:
            st.warning("Select at least one sample document.")
        elif allow_action(status.get("public_demo", False)):
            try:
                result = client.ingest_samples(list(names))
                st.success(
                    f"Indexed {result['chunks']} chunk(s) from {len(result['ingested'])} "
                    f"document(s) ({result['mode']}).",
                    title="Ingestion complete",
                )
            except BackendError as exc:
                show_backend_error(exc)

elif section in ("Ask", "Agent", "Orchestration"):
    headings = {
        "Ask": ("Grounded question answering", "Grounded answer with citations (C01)."),
        "Agent": (
            "Bounded tool agent",
            "Bounded tool agent with an allowlist and budgets (C02).",
        ),
        "Orchestration": (
            "Retrieval and verification orchestration",
            "Retrieval role, then a verification role (C03).",
        ),
    }
    heading, description = headings[section]
    st.header(heading, anchor=False)
    st.caption(description)
    if live_mode:
        st.caption(
            "LIVE Azure AI: real retrieval and generation on your Azure resources"
            + ("; deterministic planner." if section == "Agent" else ".")
        )
        if not live_ready:
            st.caption("Validate a LIVE connection above to enable LIVE runs.")
    with st.form(f"form_{section}", enter_to_submit=False):
        question = st.text_input(
            "Question",
            value="How many days do customers have to request a refund?",
            max_chars=2000,
            key=f"question_{section}",
        )
        run = st.form_submit_button(
            "Run", icon=":material/play_arrow:", disabled=live_mode and not live_ready
        )
    # live_panel() already applied expiry earlier in this same run, before any LIVE action.
    public_demo = bool(status.get("public_demo", False))
    if run and allow_action(public_demo):
        try:
            if live_mode:
                operation = {"Ask": "ask", "Agent": "agent", "Orchestration": "orchestrate"}
                result = live_call(operation[section], question, public_demo)
                st.text(resources_line(st.session_state["live_auth"]["resources"]))
            elif section == "Ask":
                result = client.ask(question)
            elif section == "Agent":
                result = client.agent(question)
            else:
                result = client.orchestrate(question)
            if section == "Ask":
                mode_badge(result["mode"])
                answer_panel(result["text"], result["grounded"])
                citations_table(result["citations"], key="citations_ask")
            elif section == "Agent":
                mode_badge(result["mode"])
                with st.container(horizontal=True, gap="medium"):
                    st.metric("Stop reason", result["stop_reason"], border=True)
                    st.metric("Tool calls", result["tool_calls"], border=True)
                    st.metric("Steps", len(result["steps"]), border=True)
                st.markdown("**Execution trace**")
                st.dataframe(
                    result["steps"], hide_index=True, key="agent_steps",
                    column_config={
                        "index": st.column_config.NumberColumn("Step", width="small"),
                        "kind": st.column_config.TextColumn("Action"),
                        "tool": st.column_config.TextColumn("Tool"),
                        "error": st.column_config.TextColumn("Error"),
                    },
                    alt="Agent steps: action kind, tool and error",
                )
                if result["answer"]:
                    answer_panel(result["answer"]["text"], result["answer"]["grounded"])
                    citations_table(result["answer"]["citations"], key="citations_agent")
                elif result["error"]:
                    st.warning(result["error"], title="Agent stopped")
            else:
                mode_badge(result["mode"])
                with st.container(horizontal=True, gap="medium"):
                    st.metric("Outcome", result["outcome"], border=True)
                    st.metric("Verification", result["verification_outcome"], border=True)
                    st.metric("Evidence sources", len(result["evidence_sources"]), border=True)
                st.markdown("**Roles**")
                st.dataframe(
                    [
                        {"role": r["role"], "status": r["status"], "detail": r["detail"],
                         "tools": ", ".join(r["tool_actions"])}
                        for r in result["roles"]
                    ],
                    hide_index=True, key="roles",
                    column_config={
                        "role": st.column_config.TextColumn("Role", width="small"),
                        "status": st.column_config.TextColumn("Status", width="small"),
                        "detail": st.column_config.TextColumn("Detail", width="large"),
                        "tools": st.column_config.TextColumn("Tool actions"),
                    },
                    alt="Role sequence and outcomes",
                )
                detail = result["verification_detail"]
                st.text(
                    f"Verification: {result['verification_outcome']}"
                    f"{f' ({detail})' if detail else ''}. "
                    f"Evidence sources: {', '.join(result['evidence_sources']) or 'none'}."
                )
                if result["answer"]:
                    answer_panel(result["answer"]["text"], result["answer"]["grounded"])
                    citations_table(result["answer"]["citations"], key="citations_orch")
                else:
                    withheld = result["error"] or "No answer was released."
                    st.warning(withheld, title="Answer withheld")
                    if result.get("retrieval_failure"):
                        st.text(f"Retrieval failure: {result['retrieval_failure']}")
        except CallerLimitError as exc:
            st.warning(exc.public_message)
        except BackendError as exc:
            show_backend_error(exc)

else:
    st.header("Deterministic evaluation", anchor=False)
    st.caption("Deterministic C04 suite. This is always Offline evidence, whatever the mode.")
    if live_mode:
        st.caption("LIVE Azure AI does not change Evaluation: no Azure call is made here.")
    try:
        public_demo = status.get("public_demo", False)
        report = st.session_state.get("public_evaluation") if public_demo else None
        if report is None:
            if not allow_action(public_demo):
                st.stop()
            report = client.evaluation()
            if public_demo:
                st.session_state["public_evaluation"] = report
        mode_badge(report["evidence_label"])
        with st.container(horizontal=True, gap="medium"):
            st.metric("Cases", report["total"], border=True)
            st.metric("Passed", report["passed"], border=True)
            st.metric("Failed", report["failed"], border=True)
            st.metric("Errors", report["errors"], border=True)
            st.metric("Known limitations", report["known_limitation_failures"], border=True)
        known_failures = [
            case for case in report["cases"]
            if case["verdict"] == "fail" and case["failure_kind"] == "known_limitation"
        ]
        if known_failures:
            st.subheader("Known evaluation failures", anchor=False)
            for case in known_failures:
                st.text(
                    f"{case['case_id']}\n"
                    f"Expected: {case['expected_outcome']}. Observed: {case['observed_outcome']}.\n"
                    f"{case['known_limitation']}"
                )
        st.markdown("**Metrics**")
        st.dataframe(
            [
                {"metric": r["name"], "passed": r["numerator"], "of": r["denominator"],
                 "rate": r["value"]}
                for r in report["rates"]
            ],
            hide_index=True, key="rates", height="content",
            column_config={
                "metric": st.column_config.TextColumn("Metric"),
                "passed": st.column_config.NumberColumn("Passed", width="small"),
                "of": st.column_config.NumberColumn("Of", width="small"),
                "rate": st.column_config.ProgressColumn(
                    "Rate", min_value=0.0, max_value=1.0, format="percent"
                ),
            },
            alt="Evaluation metrics with numerators and denominators",
        )
        st.markdown("**Per-case results**")
        st.dataframe(
            report["cases"], hide_index=True, key="cases", height="content",
            column_config={
                "case_id": st.column_config.TextColumn("Case"),
                "category": st.column_config.TextColumn("Category"),
                "expected_outcome": st.column_config.TextColumn("Expected"),
                "observed_outcome": st.column_config.TextColumn("Observed"),
                "verdict": st.column_config.TextColumn("Verdict"),
                "failure_kind": st.column_config.TextColumn("Failure kind"),
                "known_limitation": st.column_config.TextColumn("Known limitation"),
            },
            alt="Per-case expected and observed outcomes",
        )
    except BackendError as exc:
        show_backend_error(exc)

if live_slot is not None:
    live_status(live_slot)

# -- footer ---------------------------------------------------------------------------

brand_footer()
