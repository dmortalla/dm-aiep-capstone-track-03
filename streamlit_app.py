"""Reviewer UI for the Knowledge Intelligence System (C06).

Every action calls the FastAPI backend through
:class:`knowledge_rag.api_client.ApiClient`. The UI contains no RAG, agent,
orchestration, or evaluation logic. Retrieved and generated text is
untrusted, so it is rendered as plain text, never as Markdown or HTML.

Run: ``streamlit run streamlit_app.py``, with the backend at
``KNOWLEDGE_RAG_API_URL`` (default ``http://127.0.0.1:8000``).
"""

import time

import streamlit as st

from knowledge_rag.api_client import ApiClient, BackendError

st.set_page_config(page_title="Knowledge Intelligence System", layout="wide")


@st.cache_resource
def get_client() -> ApiClient:
    """Return the shared backend client."""
    return ApiClient.from_env()


def show_backend_error(error: BackendError) -> None:
    """Render a sanitized backend error."""
    st.error("The backend could not complete the request.", title="Backend error")
    st.text(f"{error.code}: {error.message}")


def allow_action(public_demo: bool) -> bool:
    """Share a 12-action, 60-second limit across the public session's controls."""
    if not public_demo:
        return True
    now = time.monotonic()
    actions = [when for when in st.session_state.get("public_actions", []) if now - when < 60]
    if len(actions) >= 12:
        st.warning("Too many requests in this session. Try again shortly.")
        return False
    st.session_state["public_actions"] = [*actions, now]
    return True


def mode_badge(label: str) -> None:
    """Render the evidence label so offline output is never mistaken for live."""
    if label == "LIVE":
        st.badge("LIVE Azure evidence", icon=":material/cloud_done:", color="green")
    elif label == "OFFLINE":
        st.badge("OFFLINE deterministic evidence", icon=":material/science:", color="orange")


def citations_table(citations: list[dict], key: str) -> None:
    """Render citations as a table."""
    if citations:
        st.dataframe(
            [
                {"marker": f"[{c['marker']}]", "source": c["source"], "chunk": c["chunk_index"]}
                for c in citations
            ],
            hide_index=True,
            key=key,
            alt="Citations supporting the answer",
        )
    else:
        st.caption("No citations.")


st.title("Knowledge intelligence system")

try:
    client = get_client()
    cached_status = st.session_state.get("public_status")
    if cached_status is not None and time.monotonic() - cached_status[0] < 10:
        status = cached_status[1]
    else:
        status = client.status()
        if status.get("public_demo") and status["ready"]:
            st.session_state["public_status"] = (time.monotonic(), status)
except BackendError as exc:
    show_backend_error(exc)
    st.stop()

with st.sidebar:
    st.header("Execution mode")
    if status["ready"]:
        mode_badge(status["evidence_label"])
    st.metric("Mode", status["mode"].upper())
    st.metric("Ready", "yes" if status["ready"] else "no")
    if status["indexed_chunks"] is not None:
        st.metric("Indexed chunks", status["indexed_chunks"])
    if not status["ready"]:
        st.warning("Domain operations are unavailable.", title="Backend not ready")
        st.text(status["detail"])
        if status["missing_settings"]:
            st.caption("Missing settings: " + ", ".join(status["missing_settings"]))
    if status.get("public_demo"):
        st.info(
            "Approved sample knowledge only. Answers come from deterministic extractive "
            "code, not a live Azure AI model. LIVE providers are disabled.",
            title="Public demo",
        )
    st.caption(f"API version {status['api_version']}")

section = st.segmented_control(
    "Section",
    ["Knowledge", "Ask", "Agent", "Orchestration", "Evaluation"],
    default="Knowledge",
    required=True,
    key="section",
)

if section == "Knowledge":
    st.subheader("Approved sample knowledge")
    if status.get("public_demo"):
        st.caption("The samples are preloaded. Ingesting them again is safe and idempotent.")
    with st.form("ingest_form"):
        names = st.pills(
            "Sample documents",
            status["samples"],
            selection_mode="multi",
            default=status["samples"],
            key="samples",
        )
        submitted = st.form_submit_button("Ingest selected samples", icon=":material/upload:")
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
    descriptions = {
        "Ask": "Grounded answer with citations (C01).",
        "Agent": "Bounded tool agent with an allowlist and budgets (C02).",
        "Orchestration": "Retrieval role, then a verification role (C03).",
    }
    st.subheader(section)
    st.caption(descriptions[section])
    with st.form(f"form_{section}"):
        question = st.text_input(
            "Question",
            value="How many days do customers have to request a refund?",
            max_chars=2000,
            key=f"question_{section}",
        )
        run = st.form_submit_button("Run", icon=":material/play_arrow:")
    if run and allow_action(status.get("public_demo", False)):
        try:
            if section == "Ask":
                result = client.ask(question)
                mode_badge(result["mode"])
                st.text(result["text"])
                grounded = result["grounded"]
                st.caption("Grounded" if grounded else "Not grounded (explicit non-answer)")
                citations_table(result["citations"], key="citations_ask")
            elif section == "Agent":
                result = client.agent(question)
                mode_badge(result["mode"])
                st.metric("Stop reason", result["stop_reason"])
                st.metric("Tool calls", result["tool_calls"])
                st.dataframe(
                    result["steps"], hide_index=True, key="agent_steps",
                    alt="Agent steps: action kind, tool and error",
                )
                if result["answer"]:
                    st.text(result["answer"]["text"])
                    citations_table(result["answer"]["citations"], key="citations_agent")
                elif result["error"]:
                    st.warning(result["error"], title="Agent stopped")
            else:
                result = client.orchestrate(question)
                mode_badge(result["mode"])
                st.metric("Outcome", result["outcome"])
                st.dataframe(
                    [
                        {"role": r["role"], "status": r["status"], "detail": r["detail"],
                         "tools": ", ".join(r["tool_actions"])}
                        for r in result["roles"]
                    ],
                    hide_index=True, key="roles", alt="Role sequence and outcomes",
                )
                st.text(
                    f"Verification: {result['verification_outcome']}. "
                    f"Evidence sources: {', '.join(result['evidence_sources']) or 'none'}."
                )
                if result["answer"]:
                    st.text(result["answer"]["text"])
                    citations_table(result["answer"]["citations"], key="citations_orch")
                else:
                    withheld = result["error"] or "No answer was released."
                    st.warning(withheld, title="Answer withheld")
        except BackendError as exc:
            show_backend_error(exc)

else:
    st.subheader("Evaluation")
    st.caption("Deterministic C04 suite. This is always OFFLINE evidence, whatever the mode.")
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
        with st.container(horizontal=True):
            st.metric("Cases", report["total"], border=True)
            st.metric("Passed", report["passed"], border=True)
            st.metric("Failed", report["failed"], border=True)
            st.metric("Errors", report["errors"], border=True)
            st.metric("Known limitations", report["known_limitation_failures"], border=True)
        st.dataframe(
            [
                {"metric": r["name"], "passed": r["numerator"], "of": r["denominator"],
                 "rate": "n/a" if r["value"] is None else f"{r['value']:.2%}"}
                for r in report["rates"]
            ],
            hide_index=True, key="rates", alt="Evaluation metrics with numerators and denominators",
        )
        st.dataframe(
            report["cases"], hide_index=True, key="cases",
            alt="Per-case expected and observed outcomes",
        )
    except BackendError as exc:
        show_backend_error(exc)
