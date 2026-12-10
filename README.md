# Agentic Knowledge Intelligence System

![Python 3.12](https://img.shields.io/badge/Python-3.12-blue)
![pytest](https://img.shields.io/badge/tests-pytest-brightgreen)
![772 regression tests passed](https://img.shields.io/badge/regression%20tests-772%20passed-brightgreen)
![Ruff](https://img.shields.io/badge/code%20quality-Ruff-brightgreen)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![Azure AI Search](https://img.shields.io/badge/retrieval-Azure%20AI%20Search-0078D4)
![Azure OpenAI](https://img.shields.io/badge/model-Azure%20OpenAI%20(BYOK)-0078D4)
![Azure Container Apps](https://img.shields.io/badge/hosting-Azure%20Container%20Apps-0078D4)
![Docker](https://img.shields.io/badge/container-Docker-2496ED)
![MCP, standalone server](https://img.shields.io/badge/MCP-standalone%20server-6E56CF)
![Techademy capstone](https://img.shields.io/badge/Techademy-Module%2011%20Track%203-informational)

**AI Search Using Retrieval Augmented Generation on Microsoft Azure.** A knowledge assistant that answers from enterprise documents with citations you can check, through a bounded tool agent, a verifying orchestration and a deterministic evaluation suite, with security and cost controls kept under application-owned code.

**[Open the live application](https://ca-taie-m11-t3-demo.livelysmoke-66bd643b.centralus.azurecontainerapps.io)** · [Reviewer path](#start-here--reviewer-path) · [Architecture](#architecture) · [Evidence and limitations](#evidence-and-limitations)

Developed from Techademy AI Engineering program requirements (Module 11, Track 3 capstone). Independent implementation, engineering enhancements, and deployment.

**Darrell Mortalla** · Independent AI Engineering · [GitHub](https://github.com/dmortalla) · [LinkedIn](https://www.linkedin.com/in/darrell-mortalla-77857012a) · [Portfolio](https://dmortalla.dev)

## Executive Summary

**What.** An end-to-end retrieval augmented generation platform on Azure: cited answers, a tool-using agent, retrieval-plus-verification orchestration, evaluation, a standalone MCP server, and a public reviewer application with a FastAPI backend.

**How.** A Streamlit interface calls a FastAPI boundary over HTTP. Application code owns mode selection, authorization, limits and citation checks. The default OFFLINE mode runs on deterministic local providers. The opt-in LIVE mode uses the visitor's own Azure AI Search and Azure OpenAI resources.

**Why.** Enterprise knowledge sits in policies, handbooks and guides. People need answers they can trust and check, and a language model alone can paraphrase, invent or cite the wrong document.

**Proof.** The branded release passed **772 regression tests** with 0 failures (C07 Step 62, 2026-12-08). The final documentation reconciliation passed 45 focused checks. The deterministic evaluation records 10 cases: 8 passed, 2 failed (documented limitations), 0 errors. Real Azure LIVE execution was accepted 4 of 4 locally and 4 of 4 on an earlier hosted revision.

**Status.** ✅ Deployed and accepted, and this repository is public. The container package stays private. Academic submission and the training provider's assessment are separate and are not claimed here. Two topics carry [documented qualifications](#evidence-and-limitations): runtime observability (T4) and end-to-end MCP integration (T5).

---

## Start Here / Reviewer Path

### Public reviewer path

Open the deployed application. No sign-in and no credentials. If it has scaled to zero, the first load takes about a minute.

**https://ca-taie-m11-t3-demo.livelysmoke-66bd643b.centralus.azurecontainerapps.io**

A five-minute review:

1. **Knowledge**: the app opens in the **Offline Demo**. Look for the **Public demo** notice, the **Offline deterministic evidence** badge and the preloaded sample documents.
2. **Ask**: run the default refund question. Expect "Customers may request a full refund within 30 days of purchase. [1]", citing `refund_policy.md`.
3. **Agent**: expect `final_answer` with 1 tool call.
4. **Orchestration**: expect `verified_answer` with the retrieval and verification roles.
5. **Evaluation**: expect 10 cases, 8 passed and 2 documented known limitations.
6. **LIVE Azure AI**, optional: select it to see the bring-your-own-key form and its disclosure. You can click **Validate Connection** with nothing entered to see the consent gate.

### Reviewer posture

OFFLINE is the default. It needs no credentials and calls no external service. LIVE runs only with keys the visitor supplies, after two explicit consents, and the visitor's Azure account pays. Anonymous visitors never trigger owner-funded AI calls. **Do not enter keys you are not prepared to use and be charged for.**

---

## Key Capabilities

| Capability | Evidence / reviewer surface |
| --- | --- |
| Cited RAG answers (C01) | Ingestion and chunking, bounded vector retrieval and context budget, `[n]` citations resolved to source chunks. **Ask** |
| Tool-using agent (C02) | Two-tool allowlist, step budget, sanitized results, full step trace. The app uses the deterministic planner. **Agent** |
| Verifying orchestration (C03) | Retrieval role, then a deterministic non-LLM verifier that releases an answer only if each sentence matches its cited evidence. **Orchestration** |
| Evaluation (C04) | Ten deterministic cases with sanitized traces. **Evaluation** |
| MCP server (C05) | Standalone, local, read-only stdio server. Not hosted and not called by the application |
| Integrated application (C06) | FastAPI backend, Streamlit UI, hardened non-root container, guarded Azure Container Apps runbook |
| LIVE BYOK | Optional, request-scoped, read-only execution on the visitor's own Azure resources |

### Evidence classes

| Class | What it shows | Status |
| --- | --- | --- |
| A. Deterministic OFFLINE | Reproducible application behavior with local providers and sample documents | Verified |
| B. Controlled synthetic provider | Socket-level Azure simulator exercising the LIVE transport and controls. **Not real Azure evidence** | Verified |
| C. Actual local Azure LIVE | Real Azure AI Search and Azure OpenAI through the local app, human-entered credentials | 4 of 4 accepted: Validate, Ask, Agent, Orchestration |
| D. Hosted LIVE (historical) | Owner-restricted deployment of release `e46974d`, revision `0000004` (Step 54) | 4 of 4 accepted |
| E. Hosted security and operations | Per-caller limits, second-network denial, HTTPS only, no public API route, scale-to-zero and cold start | Accepted (Steps 54 to 56.1) |
| F. Public activation | Guarded removal of the owner-only ingress rule | Accepted (Step 60, reapplied in Step 64) |
| G. C07 engineering acceptance | 772 tests passed; independent review with no corrections; human visual acceptance | Accepted (Steps 62 to 63) |
| H. Branded public release | Commit `672daed`, revision `0000006`; public OFFLINE answer and LIVE gating observed; accepted from an independent network | Active and accepted (Step 64) |

Lower evidence classes are never promoted to live evidence. D and E were **not** re-executed on the branded revision: C07 changed presentation, packaging and documentation, not the runtime AI or security code.

### Course coverage

Seven deliverables are present and seven topics are covered. The requirements come from an owner-supplied transcription of the course page, which has not been independently reconciled against the original course image.

| Course deliverable | Where |
| --- | --- |
| End-to-end AI platform | This repository and the live application |
| Architecture diagrams | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Evaluation report | [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) |
| Deployment documentation | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/PUBLIC_DEMO_SECURITY.md](docs/PUBLIC_DEMO_SECURITY.md) |
| Demo presentation | [docs/DEMO_PRESENTATION.pptx](docs/DEMO_PRESENTATION.pptx) (12 slides with speaker notes) and [live script](docs/DEMO_PRESENTATION.md) |
| GitHub repository | [This public repository](https://github.com/dmortalla/dm-aiep-capstone-track-03) |
| Production readiness checklist | [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md) |

| Course topic | Implementation |
| --- | --- |
| Production-grade RAG system | `pipeline.py`, `ingestion.py`, `azure.py` |
| Tool-using AI agents with harness controls | `agent.py` |
| Multi-agent orchestration | `orchestration.py` (retrieval role and deterministic verifier role) |
| Evaluation and observability pipelines | `evaluation.py`. **Qualified (T4):** no runtime telemetry |
| MCP integrations | `mcp.py`. **Qualified (T5):** standalone, no end-to-end agent integration |
| Deployment infrastructure | `Dockerfile`, private GHCR, Azure Container Apps, guarded runbook |
| Security and governance layer | `service.py`, `byok.py`, `api.py`, activation acceptance contract, human authorization gates |

---

## Architecture

![Track 3 architecture: inside the Azure Container Apps boundary, a Streamlit reviewer UI calls a FastAPI boundary with application-owned controls, which drives the orchestrator, agent harness, RAG pipeline and verification role over local OFFLINE doubles or LIVE Azure adapters, with the evaluation framework alongside. The visitor's own Azure AI Search and Azure OpenAI sit outside, as do the private image registry and the standalone MCP server, which has no runtime connection. T4 and T5 qualifications are listed.](assets/architecture.png)

A request goes from the Streamlit UI to FastAPI over loopback, through the knowledge service, into the agent and RAG core. OFFLINE uses local doubles. LIVE builds a fresh read-only pipeline per request against the visitor's Azure resources. Verification applies to the Orchestration workflow; Ask and Agent check citation markers structurally only.

This is a portfolio overview. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) is the technical source, with context, component, trust-boundary, sequence and deployment diagrams.

### What each reviewer path proves

![Five reviewer sections. Knowledge, Ask, Agent and Orchestration each run OFFLINE by default or, with the visitor's own keys, LIVE. Knowledge ingests approved samples or reads an existing index. Ask returns cited answers whose markers resolve to chunks. Agent shows a step trace. Orchestration releases a verified answer or withholds it. Evaluation always runs OFFLINE: 10 cases, 8 passed, 2 failed, 0 errors.](assets/console-paths.png)

An OFFLINE result shows application logic and controls, not model quality. A LIVE result is real only for the run that produced it.

---

## Technology Stack

| Area | Technology |
| --- | --- |
| Language | Python 3.12; the core package has no third-party runtime dependencies |
| Reviewer UI | Streamlit 1.67.0, native theme, no custom HTML, CSS or JavaScript |
| API | FastAPI 0.165.0, Uvicorn, HTTPX |
| Retrieval and generation | Azure AI Search and Azure OpenAI REST adapters (LIVE); local doubles (OFFLINE) |
| Protocol | Model Context Protocol, local stdio server |
| Packaging and hosting | Docker, private GHCR, Azure Container Apps |
| Quality | pytest, Ruff, compileall |

---

## Production-Grade Engineering

"Production-grade" here means a hardened, cost-bounded **public demonstration**, not an enterprise production service. [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md) rates each item MET, PARTIAL or NOT MET.

### Application-owned authority

Mode, authorization, limits, tool permissions and citation checks are decided by application code. Model and source text are untrusted, rendered as plain text and never executed. The UI makes no grounding or authorization decision.

### Bounded execution

Retrieval depth, context size, agent steps, tool output, request rates and LIVE operations are all capped. Transport errors fail fast as typed errors; there are no automatic retries and no fallback between modes. The deployment runs 0 to 1 replicas.

### Evidence integrity

Each release is tied to an exact commit and image digest, independently reviewed and human-authorized. Acceptance records with SHA-256 hashes are kept outside this repository and summarized in [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

---

## Security and Trust Boundaries

| Property | How it is enforced | Verified by |
| --- | --- | --- |
| No owner-funded anonymous AI | The deployment holds no owner AI credentials; LIVE never reads the owner's `AZURE_*` settings | `tests/test_byok.py`, activation guard in [DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Public demo is sample-only | Server-enforced OFFLINE mode lock; caller documents refused | `tests/test_public_demo_security.py` |
| Credential lifecycle | Masked input, two consents, session-bound authorization, expiry, revocation | `tests/test_byok.py`, `tests/test_streamlit_app.py` |
| LIVE egress | Allowlisted Azure host families on port 443, public-address DNS checks, pinned transport, read-only search | `tests/test_byok.py` |
| Bounded use | Session, per-caller, API and LIVE limits, failing closed | `tests/test_public_demo_security.py`, `tests/test_streamlit_app.py` |
| Tool authorization | Two-tool allowlist and step budget | `tests/test_agent.py` |
| Grounding | Citations resolve to retrieved chunks; Orchestration withholds unverified answers | `tests/test_orchestration.py` |
| Network exposure | HTTPS only; only the UI port has ingress; the API has no public route | `tests/test_deployment.py`, hosted checks (Steps 60 and 64) |

**Known gaps.** API keys only (no Entra ID or managed identity), no secret store or automated rotation, no content-level prompt-injection detection, no guaranteed memory erasure of visitor keys, and a per-caller limit that identifies a network, not an authenticated user. Details: [docs/PUBLIC_DEMO_SECURITY.md](docs/PUBLIC_DEMO_SECURITY.md).

---

## Testing and Verification

| Evidence | Result |
| --- | --- |
| Implementation regression suite (Step 62, 2026-12-08) | 772 passed, 0 failed. The independent review reproduced a subset: 439 core tests and 5 of 6 deployment tests, with one environmental failure |
| Final documentation checks (Step 65.2) | 45 focused tests passed. The full suite was not repeated for documentation changes |
| Deterministic evaluation | 10 cases: 8 passed, 2 failed, 0 errors. Not a measure of general answer accuracy |

These are dated results from manual runs. There is no CI workflow, so no badge here reports live status.

The two evaluation failures are verifier limitations: an abbreviation split releases a fragment that should be rejected (c04-09), and a correct paraphrase is withheld (c04-10). See [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md).

### Accepted historical LIVE evidence

Accepted local LIVE Orchestration result for the refund question:

> Customers may request a full refund within 30 days of purchase. [1]
>
> [1] `refund_policy.md`, chunk index 0. Outcome `verified_answer`, grounding `supported`, 1 verified citation, 100 percent lexical overlap.

The successful Validate and Orchestration sequence made 8 provider requests, counted from the code paths that ran (3 embedding, 3 search, 2 chat), with a combined chat output ceiling of 516 tokens. The estimated incremental cost was USD 0.00048 under historical assumptions. Actual token usage and billed cost remain unverified. Hosted LIVE (Step 54) passed Validate, Ask, Agent and Orchestration once each on the owner-restricted revision `0000004`.

### Verified deployment

| Item | Value |
| --- | --- |
| Academic release commit | `51fa2630c31be9d1fe4c9498df1771b5bc98318d` |
| Deployed application commit | `672daed27c4b0ef09b3cf8e0c098a4d4d5822699` |
| Azure Container Apps revision | `ca-taie-m11-t3-demo--0000006` |
| Image | `ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d...9368` (private) |
| Rollback baseline | Release `e46974d`, revision `0000004`, image `3b5c71e1...` |

The 23 runtime files in the image match the deployed commit byte for byte and the container runs as non-root. No paid provider calls were made for this release, so it adds no new LIVE verification.

---

## Run Locally

Requires Python 3.12. Run from the repository root in PowerShell.

```powershell
py -3.12 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-app.txt
```

The execution mode is explicit: `KNOWLEDGE_RAG_MODE=offline` (the default, no credentials) or `live` (validated `AZURE_*` settings). It never falls back.

### Reproducing the OFFLINE results

In the API terminal, leave `KNOWLEDGE_RAG_BYOK_ENABLED` unset and run:

```powershell
$env:KNOWLEDGE_RAG_MODE = 'offline'
$env:KNOWLEDGE_RAG_PUBLIC_DEMO = 'true'
.\.venv\Scripts\python.exe -m uvicorn knowledge_rag.api:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

Open <http://127.0.0.1:8501>. You should see 3 preloaded sample chunks and the results listed in the [reviewer path](#start-here--reviewer-path).

### Quality gates

The tests need no network access or credentials.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
```

```powershell
.\.venv\Scripts\python.exe -m pytest
```

```powershell
.\.venv\Scripts\python.exe -m compileall -q src tests
```

For Docker and Azure Container Apps, follow [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). When building a publication image on Windows, use `git -c core.autocrlf=false archive` so the image holds the same LF bytes as the commit.

> **Billing and secrets.** Everything below that touches Azure is billable to your subscription. Never commit keys; `.env` is git-ignored.

<details>
<summary><b>Use the core pipeline as a library</b></summary>

Local usage with a `docs` directory containing your own UTF-8 `.txt` or `.md` files:

```python
from pathlib import Path
from knowledge_rag import NO_ANSWER_TEXT, RagPipeline, load_directory
from knowledge_rag.local import ExtractiveChatProvider, HashingEmbeddingProvider, InMemorySearchIndex

rag = RagPipeline(HashingEmbeddingProvider(), InMemorySearchIndex(), ExtractiveChatProvider(NO_ANSWER_TEXT))
rag.ingest(load_directory(Path("docs")))
print(rag.answer("How many days do customers have to request a refund?"))
```

</details>

<details>
<summary><b>LIVE Azure AI (bring your own keys): connection fields, limits and charges</b></summary>

LIVE appears only when the backend runs with `KNOWLEDGE_RAG_BYOK_ENABLED=true`. It defaults to `false`, any malformed value leaves it off, and it is a deployment switch, not user authentication.

In the public demo each caller is limited by the address the Azure ingress observes: 40 actions per minute in either mode, and for LIVE, 10 operations per minute, 60 per hour and one in flight. These limits fail closed. Clear Credentials and End LIVE Session stay available after a limit is reached. Every LIVE request builds a fresh read-only pipeline, and the app never uses its owner's `AZURE_*` settings.

| Field | Notes |
|---|---|
| Azure AI Search endpoint | `https://<service>.search.windows.net` |
| Search index name | An **existing** index in the C01 schema: `id`, `content`, `source`, `chunk_index` and a vector field |
| Search query key | A **query key** is enough and recommended. The app only runs `docs/search` and never writes, creates or deletes. If you supply an admin key, the app cannot detect it, but it stays read-only regardless. |
| Azure OpenAI endpoint | `https://<resource>.openai.azure.com` or `https://<resource>.cognitiveservices.azure.com` |
| Azure OpenAI key | Sent only to the OpenAI host |
| Embedding and chat deployments | The embedding dimensions must match the index's vector field |
| Vector field (optional) | Default `content_vector` |

Supported endpoint families are Azure commercial only: `*.search.windows.net`,
`*.openai.azure.com` and `*.cognitiveservices.azure.com`, on port 443. Your resources must
allow public network access. API versions, `top_k=3`, chat `max_tokens=500` and
temperature 0 are fixed by the server.

**Provider charges are billed to your Azure subscription**, including the validation
probe (1 embedding, 1 search, 1 chat completion). Actual cost depends on your resources'
pricing and configuration; Azure AI Search is usually billed by service tier rather than
per query. Per LIVE operation the app makes at most:

| Operation | Embeddings | Searches | Chat completions |
|---|---|---|---|
| Validate | 1 | 1 | 1 |
| Ask | 1 | 1 | at most 1 |
| Agent (deterministic planner) | 1 | 1 | at most 1 |
| Orchestration | at most 2 | at most 2 | at most 1 |

The validation probe's chat completion is capped at 16 tokens. Every other chat call
is capped at 500.

A "How to connect" note comes before the first field. Pressing Enter in a connection field leaves the form unsubmitted; activate **Validate Connection** by clicking it, or by pressing Enter or Space when it has focus.

Evaluation always runs the OFFLINE suite. The Orchestration verifier can withhold paraphrased LIVE answers, so Orchestration instructs the model to quote source sentences verbatim, one marker each. Ask and Agent keep the shared prompt, and the parser and verifier do not relax for LIVE. Authorization, revocation, limits and residual risks are described in [docs/PUBLIC_DEMO_SECURITY.md](docs/PUBLIC_DEMO_SECURITY.md).

</details>

<details>
<summary><b>Azure configuration for the core pipeline</b></summary>

Environment variables (never commit them; `.env` is git-ignored):

| Variable | Required | Notes |
|---|---|---|
| `AZURE_SEARCH_ENDPOINT` | yes | `https://<service>.search.windows.net` (HTTPS enforced) |
| `AZURE_SEARCH_API_KEY` | yes | Admin key for ingestion; a query key is enough for query-only use |
| `AZURE_SEARCH_INDEX` | yes | The index must already exist (see schema below) |
| `AZURE_OPENAI_ENDPOINT` | yes | HTTPS origin that serves the dated Azure OpenAI deployment routes, typically `https://<resource>.openai.azure.com` |
| `AZURE_OPENAI_API_KEY` | yes | Key of the resource that hosts the deployments (resource "Keys and Endpoint") |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | yes | e.g. a `text-embedding-3-small` deployment |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | yes | Chat deployment supporting `temperature` and `max_tokens`, such as GPT-4o mini |
| `AZURE_SEARCH_API_VERSION` | no | Default `2024-07-01` |
| `AZURE_OPENAI_API_VERSION` | no | Default `2024-10-21` |

Configure each endpoint as an HTTPS service origin. The transport rejects redirects.
Create the Azure AI Search index with retrievable fields `id` (Edm.String, key),
`content` (Edm.String, searchable), `source` (Edm.String, filterable), and
`chunk_index` (Edm.Int32). Add a searchable `content_vector` field
(Collection(Edm.Single)) with dimensions matching the embedding deployment and a vector
search profile.

```python
from knowledge_rag.azure import build_azure_pipeline
from knowledge_rag.config import AzureSettings
from knowledge_rag.pipeline import PipelineConfig

rag = build_azure_pipeline(AzureSettings.from_env(), PipelineConfig(min_score=0.0))  # calibrate min_score
```

For an HNSW cosine profile, Azure AI Search reports `@search.score = 1 / (2 - cosine)`.
That puts every score in [1/3, 1], with zero cosine similarity mapping to 0.5, so the local
default `min_score=0.1` never filters anything on Azure. Calibrate it from live scores
before relying on the no-context path.

</details>

<details>
<summary><b>Live integration smoke test (manual, billable)</b></summary>

Run this from the repository root in Windows PowerShell at the authorized live-test
checkpoint. Use an existing, dedicated smoke-test Search index with the schema above,
1,536 vector dimensions for the default output of text-embedding-3-small, and no other
documents. Confirm the exact Search service, index name, and model deployment names in
Azure before running. The OpenAI endpoint must be the resource origin for both deployments.
Use the resource's Azure OpenAI endpoint from the portal. If you use a Cognitive Services
origin, confirm that it serves the same dated Azure OpenAI deployment routes.

The script makes at most five requests: two embeddings, one merge-or-upload, one vector
query, and one chat completion capped at 500 tokens. It adds or replaces one synthetic
chunk in the selected index. An unchanged rerun uses the same chunk ID. The chunk remains
in Search even if a later step fails.

Set the non-secret values below. Use distinct Credential Manager generic targets in the
current Windows user's vault. The OpenAI target must store the key for the resource
hosting both deployments, and the Search target must store the Search service's admin key.
Each target must contain the raw key as text. Set its encoding to match the tool that
stored the credential. Use UTF-16LE for an entry entered in the Windows Credential
Manager UI, or UTF-8 if the creating tool stored UTF-8 bytes.

The example API versions are the C01 defaults. Confirm a dated OpenAI API version that
your resource serves for both deployments with the current chat parameters. Offline tests
exercise the GPT-4.1 Nano request shape. Live acceptance of the model, API version, and
parameters remains unverified. The OpenAI v1 API uses a different route and would require
an adapter change.

```powershell
$env:PYTHONPATH = "src"
$env:AZURE_OPENAI_ENDPOINT = "https://<resource>.openai.azure.com"
$env:AZURE_OPENAI_EMBEDDING_DEPLOYMENT = "<text-embedding-3-small deployment name>"
$env:AZURE_OPENAI_CHAT_DEPLOYMENT = "<gpt-4.1-nano deployment name>"
$env:AZURE_OPENAI_API_VERSION = "2024-10-21"
$env:AZURE_SEARCH_ENDPOINT = "https://<service>.search.windows.net"
$env:AZURE_SEARCH_INDEX = "<approved smoke-test index name>"
$env:AZURE_SEARCH_API_VERSION = "2024-07-01"
$env:RAG_OPENAI_CRED_TARGET = "<generic target for the Azure OpenAI resource key>"
$env:RAG_SEARCH_CRED_TARGET = "<generic target for the Search admin key>"
$env:RAG_OPENAI_CRED_ENCODING = "utf-16-le"
$env:RAG_SEARCH_CRED_ENCODING = "utf-16-le"
```

Run the script. Keys are read into the Python process and kept out of shell variables,
files, and script output. The script prints a pass only after verifying the expected
answer and citation. It accepts a short answer such as `21 days [1]` or a single
sentence stating the same library loan period, such as
`Library books may be borrowed for 21 days [1].`

```powershell
@'
import ctypes
import os
import re
import time
from ctypes import wintypes

from knowledge_rag import Document, RagError, chunk_document
from knowledge_rag.azure import build_azure_pipeline
from knowledge_rag.config import REQUIRED_ENV_VARS, AzureSettings


class CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
    ]


advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
advapi32.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
advapi32.CredReadW.restype = wintypes.BOOL
advapi32.CredFree.argtypes = [ctypes.c_void_p]
advapi32.CredFree.restype = None


def setting(name):
    value = os.environ.get(name, "").strip()
    if not value or "<" in value or ">" in value:
        raise SystemExit(f"FAIL configuration: set {name} before running.")
    return value


def read_secret(target, encoding, service):
    if encoding not in ("utf-16-le", "utf-8"):
        raise SystemExit(f"FAIL {service} credential: choose utf-16-le or utf-8.")
    pcred = ctypes.POINTER(CREDENTIAL)()
    if not advapi32.CredReadW(target, 1, 0, ctypes.byref(pcred)):  # CRED_TYPE_GENERIC
        raise SystemExit(f"FAIL {service} credential: CredReadW error {ctypes.get_last_error()}.")
    try:
        blob = ctypes.string_at(pcred.contents.CredentialBlob, pcred.contents.CredentialBlobSize)
    finally:
        advapi32.CredFree(pcred)
    try:
        key = blob.decode(encoding).rstrip("\x00")
    except UnicodeError:
        raise SystemExit(f"FAIL {service} credential: check the stored key encoding.") from None
    if not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        raise SystemExit(f"FAIL {service} credential: expected a nonempty API key.")
    return key


key_names = ("AZURE_OPENAI_API_KEY", "AZURE_SEARCH_API_KEY")
env = {name: setting(name) for name in REQUIRED_ENV_VARS if name not in key_names}
for name in ("AZURE_OPENAI_API_VERSION", "AZURE_SEARCH_API_VERSION"):
    env[name] = setting(name)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:-preview)?", env[name]):
        raise SystemExit(f"FAIL configuration: {name} requires a dated API version.")

openai_target = setting("RAG_OPENAI_CRED_TARGET")
search_target = setting("RAG_SEARCH_CRED_TARGET")
if openai_target.casefold() == search_target.casefold():
    raise SystemExit("FAIL configuration: use distinct OpenAI and Search credential targets.")
env["AZURE_OPENAI_API_KEY"] = read_secret(
    openai_target, setting("RAG_OPENAI_CRED_ENCODING"), "OpenAI"
)
env["AZURE_SEARCH_API_KEY"] = read_secret(
    search_target, setting("RAG_SEARCH_CRED_ENCODING"), "Search"
)

stage = "configuration"
try:
    rag = build_azure_pipeline(AzureSettings.from_env(env))
    del env
    doc = Document(
        source="live-smoke/library-policy.md",
        text="Sample library policy. Library books may be borrowed for 21 days. "
        "Each member may renew a book twice.",
    )
    [expected_chunk] = chunk_document(doc)
    stage = "ingest (embedding or Search upload)"
    if rag.ingest([doc]) != 1:
        raise SystemExit("FAIL ingest: expected one indexed chunk.")
    time.sleep(5)  # Search visibility can take longer than this delay.
    stage = "answer (embedding, Search query, or chat)"
    answer = rag.answer(
        "How many days may library books be borrowed? Reply with the number of days "
        "in digits, the word days, and a citation.",
        top_k=1,
    )
except RagError as error:
    raise SystemExit(f"FAIL {stage}: {error}") from None

if not answer.grounded:
    raise SystemExit("FAIL answer: no grounded response. Check smoke-chunk visibility in Search.")
citations = [(c.marker, c.source, c.chunk_id) for c in answer.citations]
if citations != [(1, doc.source, expected_chunk.chunk_id)]:
    raise SystemExit("FAIL answer: expected citation [1] to the smoke chunk.")
loan_period_answer = (
    r"(?:(?:"
    r"(?:library )?books (?:may|can) be borrowed for"
    r"|(?:you|members) (?:may|can) borrow (?:library )?books for"
    r"|(?:the )?(?:library book )?loan period(?: for (?:library )?books)? is"
    r") )?(?:up to )?21 days(?:\. *\[1\]| *\[1\]\.?)"
)
if not re.fullmatch(loan_period_answer, " ".join(answer.text.split()), re.IGNORECASE):
    raise SystemExit("FAIL answer: expected a 21-day loan-period answer with one citation [1].")
print("PASS: indexed one smoke chunk and verified the cited 21-day answer.")
'@ | .\.venv\Scripts\python.exe -B -
if ($LASTEXITCODE -ne 0) {
    throw "Live smoke test failed (Python exit $LASTEXITCODE)."
}
```

| Failure | What to check |
|---|---|
| Credential error | Verify the current Windows user, exact generic target, and blob encoding. |
| HTTP 401 or 403 | Verify that each key belongs to its service and key authentication is enabled. Ingestion requires the Search admin key. |
| HTTP 404 | Verify the resource origin, exact deployment or index name, and supported dated API version. |
| HTTP 400 | Verify the request contract. On OpenAI, check the dated API version and chat parameters. On Search, check the index schema and vector dimensions. |
| Documents failed to index | Verify the Search schema, retrievable fields, and matching vector dimensions. |
| No grounded response | Check whether the uploaded chunk is queryable before rerunning. The five-second delay is approximate. |
| Chat truncated or content filtered | The provider rejected the completion. |
| HTTP 429 | Check quota or throttling before rerunning. |

</details>

### Layout

```text
.
├── streamlit_app.py          # reviewer UI (presentation only)
├── .streamlit/config.toml    # approved dark theme, hardened settings
├── Dockerfile                # one image, two processes
├── pyproject.toml, requirements-app.txt
├── src/knowledge_rag/
│   ├── api.py, service.py    # FastAPI boundary and service layer
│   ├── byok.py               # LIVE BYOK controls
│   ├── pipeline.py, ingestion.py, providers.py, local.py, azure.py
│   ├── agent.py, orchestration.py, evaluation.py
│   └── mcp.py                # standalone MCP server
├── assets/                   # branding and README graphics
├── tests/                    # offline suite
└── docs/                     # architecture, evaluation, deployment, readiness, status
```

---

## Documentation / Deep Dives

| Document | Purpose |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Diagrams, component rules and trust boundaries |
| [Evaluation Report](docs/EVALUATION_REPORT.md) | Every case, metric and failure, by evidence class |
| [Deployment](docs/DEPLOYMENT.md) | Guarded runbook, activation, rollback and kill switch |
| [Public Demo Security](docs/PUBLIC_DEMO_SECURITY.md) | Threats, controls, cost model and residual risks |
| [Production Readiness](docs/PRODUCTION_READINESS.md) | MET, PARTIAL and NOT MET checklist |
| [Project Status](docs/PROJECT_STATUS.md) | Milestone and release history |
| [Demo Presentation](docs/DEMO_PRESENTATION.pptx) and [script](docs/DEMO_PRESENTATION.md) | Capstone walkthrough |

These documents record status as of their own dates. Several were finalized before publication and still describe the repository as private or publication as pending; for current visibility and release status, this README is the record.

---

## Evidence and Limitations

| Area | Established | Not established |
| --- | --- | --- |
| OFFLINE workflows | Deterministic behavior, locally and on the public deployment | Model quality or general answer accuracy |
| Synthetic provider | LIVE transport and controls against a simulator | Anything about real Azure behavior |
| Azure LIVE | Historical acceptance, local and hosted, on one index and one pair of deployments | A new LIVE run on revision `0000006`; other resources or models |
| Deployment | Public deployment accepted, including from an independent network | SLA, load, availability or cost certification |
| Security | Tested boundaries and independent review | Exhaustive security testing or guaranteed security |
| Cost | A USD 10 monthly budget with alerts | A spending cap |
| **T4** observability | Evaluation traces and the agent step trace | Runtime logs, metrics or telemetry export |
| **T5** MCP | A tested standalone MCP server | An MCP client or end-to-end agent integration |

The owner has deferred the T4 and T5 enhancements until academic acceptance. The accepted academic release is preserved as it is.

<details>
<summary><b>Full verified limitations</b></summary>

- **Live Azure coverage is bounded.** The C01 adapters passed one authorized live smoke
  test (C01 Steps 15 to 15.3). The LIVE-01 BYOK path passed actual local Azure
  Validate, Ask, Agent and Orchestration on one index and one pair of deployments
  (`text-embedding-3-small`, `gpt-4.1-nano`). Other provider scenarios are
  checked against fakes or the socket-level simulator. Hosted LIVE passed once per
  operation on the owner-restricted deployment (Step 54). Token usage and billed cost
  were not measured.
- **Hosting cost can exceed the budget.** The USD 10 monthly Azure budget sends alerts
  without stopping spending. The 0-to-1 replica range and per-container CPU and memory
  limits bound compute capacity. Total Azure charges can still vary. Scale-to-zero was
  demonstrated about 5.5 minutes after activity, and the measured cold start took about
  57 seconds to a usable UI. A later check found one replica running about 11 minutes
  after the last known activity. The cause was unconfirmed. An open browser tab can
  keep a replica running. The historical estimate for a continuously running replica is about
  USD 0.081 per active hour, or about USD 58.32 per 30-day month before applicable
  grants. This is an estimate, not a billed amount or an upper bound.
- **`min_score` is backend-specific.** The default of `0.1` is tuned for the local cosine
  double. Azure AI Search scores use a different scale and need calibrating.
- **Authentication uses API keys only.** There is no Microsoft Entra ID / managed identity,
  no key rotation, and no secret store integration yet.
- **Prompt-injection defense is limited to instructions.** The system prompt tells the model
  to treat sources as data. Nothing filters content or detects injection.
- **Citation checks differ by workflow.** In Ask and Agent, `[n]` markers are checked
  structurally against the retrieved sources; whether the cited text supports the claim
  is not checked. Orchestration adds a deterministic extractive check: verbatim cited
  sentences, chunk identity and provenance. This is not semantic entailment, and it can
  withhold correct paraphrases.
- **Retrieval is vector-only.** There is no hybrid (BM25) search, semantic ranker,
  reranking, or metadata filtering.
- **No retries, backoff, or async I/O.** Transport errors fail fast as `ProviderError`. The
  API and LIVE BYOK paths add request and operation limits (429), not retries.
- **Only `.txt` and `.md` files are ingested**, up to 5 MB each. Directory scans skip
  symbolic links and junctions. The context budget counts chunk text in characters.
- **Upsert is idempotent for unchanged chunks.** Source identifiers must be unique within
  an index. Ingesting edited or removed files can leave old chunks in the index.
- **No runtime logging, tracing export or metrics.** Only evaluation traces and the agent step trace
  exist. LIVE failures report only fixed, sanitized categories.
- **The local doubles are for testing only.** They say nothing about model quality.

</details>

---

No open-source license is granted for this repository.

Developed from Techademy AI Engineering Program requirements with independent architecture, application-owned security controls, explicit evidence classification and a verified reviewer-facing deployment.

<p align="center">
  <img src="assets/ad-astra-logo.png" width="103" alt="DM Ad Astra logo">
</p>
