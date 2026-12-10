# Agentic Knowledge Intelligence System

**AI Search Using Retrieval Augmented Generation on Microsoft Azure**

Developed from Techademy AI Engineering program requirements (Module 11, Track 3
capstone). Independent implementation, engineering enhancements, and deployment.

Darrell Mortalla · Independent AI Engineering ·
[GitHub](https://github.com/dmortalla) ·
[LinkedIn](https://www.linkedin.com/in/darrell-mortalla-77857012a) ·
[Portfolio](https://dmortalla.dev)

## Reviewer guide

**Public demo:** <https://ca-taie-m11-t3-demo.livelysmoke-66bd643b.centralus.azurecontainerapps.io>
(no sign-in, no credentials). If the app has scaled to zero, the first load takes about
a minute.

A five-minute review:

1. The app opens in the **Offline Demo**, the credential-free default. Look for the
   **Public demo** notice and the **Offline deterministic evidence** badge.
2. **Ask**: run the default refund question. Expect "Customers may request a full refund
   within 30 days of purchase. [1]", citing `refund_policy.md`.
3. **Agent**, then **Orchestration**: expect `final_answer` with 1 tool call, then
   `verified_answer` with the retrieval and verification roles.
4. **Evaluation**: expect 10 cases, 8 passed and 2 documented known limitations.
5. Optional: select **LIVE Azure AI** to see the bring-your-own-key form and its
   disclosure. LIVE runs only on your own Azure resources, at your cost. You can click
   **Validate Connection** without entering anything to see the consent gate.

The public deployment runs the branded C07 release: commit `672daed`, revision
`ca-taie-m11-t3-demo--0000006`, with the approved DM AI Engineering artwork and the
Module 10 theme. The release was independently reviewed (Step 62.1), visually accepted by
the human (Step 63) and deployed, verified and accepted in Step 64. Both operating modes
are available: the credential-free **OFFLINE Demo** and the opt-in, visitor-funded
**LIVE BYOK**. Anonymous visitors never trigger owner-funded AI calls.

**Repository access.** The GitHub repository and the container package are **private**.
They are not yet publicly released, and a visitor to the public demo cannot read the
source. Academic reviewers receive repository access at submission time, as arranged
with the author.

### Course deliverables

The Module 11 requirements come from an owner-supplied transcription of the course
page. That transcription has not been independently reconciled against the original
course image.

| Course deliverable | Where |
|---|---|
| End-to-end AI platform | This repository and the public demo above |
| Architecture diagrams | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Evaluation report | [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) |
| Deployment documentation | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), with the security model in [docs/PUBLIC_DEMO_SECURITY.md](docs/PUBLIC_DEMO_SECURITY.md) |
| Demo presentation | [docs/DEMO_PRESENTATION.pptx](docs/DEMO_PRESENTATION.pptx) (12 slides with speaker notes) and the live script [docs/DEMO_PRESENTATION.md](docs/DEMO_PRESENTATION.md) |
| GitHub repository | This private repository |
| Production readiness checklist | [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md) |

| Course topic | Implementation |
|---|---|
| Production-grade RAG system | C01: `pipeline.py`, `ingestion.py`, `azure.py` |
| Tool-using AI agents with harness controls | C02: `agent.py` (allowlisted tools, step budget; the app uses the deterministic planner) |
| Multi-agent orchestration | C03: `orchestration.py` (retrieval role, then a deterministic non-LLM verifier role) |
| Evaluation & observability pipelines | C04: `evaluation.py` (10 deterministic cases with sanitized traces; no runtime telemetry export) |
| MCP integrations | C05: `mcp.py` (read-only local stdio server, not hosted) |
| Deployment infrastructure | `Dockerfile`, private GHCR, Azure Container Apps, guarded runbook |
| Security & governance layer | `service.py`, `byok.py`, `api.py`, the activation acceptance contract, human authorization gates |

## The problem

Enterprise knowledge sits in policies, handbooks and guides. People need answers they
can trust, with a citation they can check. A language model alone can paraphrase,
invent or cite the wrong document. This system retrieves evidence from Azure AI Search and
uses Azure OpenAI to generate cited answers in LIVE mode. Ask and Agent resolve
citation markers to retrieved chunks. Orchestration also checks proposed sentences
and citation provenance against retrieved evidence and withholds answers that fail.

## What it does

| Capability | Summary |
|---|---|
| Cited RAG answers (C01) | Ingestion and chunking, vector retrieval with bounded `top_k` and a context budget, and numbered `[n]` citations resolved to source chunks. |
| Tool-using agent (C02) | A bounded agent harness with a tool allowlist, step limits, and sanitized results. |
| Orchestration (C03) | A retrieval role followed by a deterministic verification role. The verifier releases a substantive answer only if each sentence matches its cited evidence and all citation provenance checks pass. |
| Evaluation (C04) | A deterministic offline suite: 10 cases, 8 passing and 2 documented known limitations. |
| MCP server (C05) | A read-only stdio MCP server over the demo corpus. It is not started in the container. |
| Integrated application (C06) | FastAPI backend, a Streamlit reviewer UI, a hardened container, and an Azure Container Apps runbook. |
| LIVE BYOK (C06 LIVE-01) | Optional bring-your-own-key execution against the user's own Azure AI Search and Azure OpenAI resources. It is request-scoped and read-only, and it is off by default. |

Business logic is in the `knowledge_rag` package: the pipeline, agent, orchestration
and evaluation modules, under the service layer (`knowledge_rag.service`). The
Streamlit UI (`streamlit_app.py`) is a presentation layer. It reaches that logic only
through the FastAPI backend (`knowledge_rag.api`) over HTTP, and it makes no grounding,
citation or authorization decisions of its own.

## Evidence and release status

The results below come from different kinds of evidence. Keep them separate.

| Evidence class | What it shows | Status |
|---|---|---|
| A. Deterministic OFFLINE | The reproducible OFFLINE demo uses local deterministic providers and sample documents. | Verified |
| B. Controlled synthetic provider | A socket-level Azure simulator exercising the LIVE BYOK transport and controls. | Verified, but this is not real Azure evidence |
| C. Actual local Azure LIVE | Real Azure AI Search and Azure OpenAI calls through the local app, with credentials entered by the human only. | **4 of 4 accepted**: Validate, Ask, Agent, Orchestration |
| D. Hosted dual-mode release (previous release, now the rollback baseline) | The Azure Container Apps deployment of release `e46974d` (image `3b5c71e1...`, historical revision `0000004`), verified while owner-restricted. It covers hosted OFFLINE workflows, hosted LIVE with the human's own Azure resources, revocation, and human UI acceptance. | **Accepted** (Step 54; independently accepted in Step 55) |
| E. Hosted security and operations | Per-caller limits across sessions and separate budgets for two networks. Forwarding-header handling. Second-network denial, HTTPS-only routing and no public API route. Scale-to-zero and cold start. | **Accepted** (Steps 54, 56, 56.0.2, 56.1) |
| F. Public activation | Removing the owner-only ingress rule through the guarded runbook Step 6, after the human's O3, O4 and O5 decisions. | **Accepted** (Step 60, 2026-12-08; human acceptance from an independent cellular network). Reapplied for the branded release in Step 64. |
| G. C07 engineering acceptance | Approved artwork and the Module 10 theme. Step 62 Builder: 772 tests passed, 0 failed. Step 62.1 independent review: ACCEPT, no corrections (439 core tests and five deployment tests reproduced, one environmental failure; evaluation and OFFLINE workflows reproduced). Human visual acceptance in Step 63. | **Accepted** |
| H. Branded public release | Commit `672daed`, image `ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d...9368`, revision `0000006`. The 23 runtime files match the commit byte for byte, the container runs as non-root, the owner-restricted phase denied a second network, and public reactivation passed the guarded Step 6. OFFLINE cited answer and LIVE availability and gating were observed publicly, and the human accepted the demo from an independent network. | **Active and accepted** (Step 64, 2026-12-09). No paid provider calls. |

Class D and E hosted LIVE results are Step 54 evidence on the earlier revision. They were
**not** re-executed on the branded revision, because C07 changed only presentation,
packaging and documentation and left the runtime AI and security code unchanged.

Accepted actual LIVE Orchestration result (local run, refund-policy question):

> Customers may request a full refund within 30 days of purchase. [1]
>
> [1] `refund_policy.md`, chunk index 0. Outcome `verified_answer`, grounding
> `supported`, 1 verified citation, 100 percent lexical overlap.

The successful Validate and Orchestration sequence made 8 provider requests,
counted from the code paths that ran: 3 embedding, 3 search and 2 chat. The combined
chat output ceiling was 516 tokens. Estimated incremental cost was USD 0.00048 under
historical assumptions. Actual token usage and billed cost remain unverified. The
session ended in OFFLINE after credentials were cleared and server-side revocation
was explicitly acknowledged.

Hosted LIVE acceptance (Step 54, owner-restricted revision `0000004`): Validate, Ask,
Agent and Orchestration each passed once against the human's own Azure resources. Ask,
Agent and Orchestration returned the same cited refund answer. Clear Credentials revoked the authorization on the
server, and End LIVE Session returned the app to OFFLINE. Token usage and billed cost
were not measured.

What this does **not** claim:

- **Not an enterprise production service.** The public deployment is a cost-bounded
  demonstration with at most one replica and no runtime telemetry export. The USD 10
  monthly budget sends alerts and does not cap spending. Public access is an accepted
  operational risk (O3, O4). See
  [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md).
- Anonymous visitors never get owner-funded Azure AI. The Offline Demo needs no
  credentials. LIVE runs only on the visitor's own Azure resources, and the visitor
  pays for it.
- The model is untrusted, and its output is not guaranteed to meet the grounding
  contract. When it does not, the answer is withheld (fail closed).
- Production readiness is assessed item by item, with MET, PARTIAL and NOT MET
  dispositions, in [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md). The
  final documentation reconciliation (Step 65) awaits independent review.
- Evaluation does not show perfect answer accuracy. The recorded C04 totals are 10
  cases, 8 passed, 2 failed (documented known limitations) and 0 errors. For example,
  grounded-answer acceptance is 1 of 2 and unsupported-answer rejection is 2 of 3. The
  report defines each metric. See [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md).
- Observability is limited to evaluation traces and the agent step trace. There is no
  runtime telemetry export, and the app uses the deterministic agent planner.
- The repository and the container package are private. Public repository publication
  has not been authorized.

Milestone history and the remaining release steps are in
[docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## Architecture

The C01 core pipeline:

```
 .txt/.md files
      │ load_directory / load_document        (ingestion.py)
      ▼
  Document ──chunk_document──► Chunk[] (deterministic ids, word-aligned, overlapping)
      │
      │ RagPipeline.ingest                     (pipeline.py)
      ▼
 EmbeddingProvider.embed ──► SearchIndex.upsert         (providers.py: Protocols)
                                    ▲
 RagPipeline.answer(question)       │
   1. validate question / top_k     │
   2. embed query ──► SearchIndex.search(top_k ≤ 20)
   3. drop hits below min_score; select chunks within the source-text character budget
   4. no hits → "not found" answer (chat is NOT called)
   5. ChatProvider.complete(SYSTEM_PROMPT, numbered sources + question)
   6. resolve [n] markers → Citation[]; missing/unknown markers → CitationError
```

| Module | Responsibility |
|---|---|
| `models.py` | Frozen dataclasses: `Document`, `Chunk`, `SearchHit`, `Citation`, `Answer` |
| `errors.py` | `RagError` → `InvalidInputError`, `DocumentNotFoundError`, `IngestionError`, `ProviderError`, `CitationError` |
| `ingestion.py` | UTF-8 `.txt`/`.md` loading (≤5 MB), chunking, stable chunk ids |
| `providers.py` | `EmbeddingProvider`, `SearchIndex`, `ChatProvider` protocols |
| `pipeline.py` | `PipelineConfig` limits, `RagPipeline` ingest/retrieve/answer, citation resolution |
| `local.py` | Offline doubles: hashing embedder, in-memory cosine index, extractive chat |
| `azure.py` | REST adapters for Azure OpenAI (embeddings, chat) and Azure AI Search, via stdlib `urllib` |
| `config.py` | `AzureSettings.from_env()`; keys hidden from `repr` |

The pipeline wraps unexpected provider exceptions as `ProviderError` with the original
exception chained. The Azure HTTP transport reports a sanitized error and omits raw
transport errors from displayed tracebacks.

## Local setup

Requires Python 3.12. The core package has no third-party runtime dependencies. The
integrated app uses the pinned dependencies listed below.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Local usage with a `docs` directory containing your own UTF-8 text or Markdown files:

```python
from pathlib import Path
from knowledge_rag import NO_ANSWER_TEXT, RagPipeline, load_directory
from knowledge_rag.local import ExtractiveChatProvider, HashingEmbeddingProvider, InMemorySearchIndex

rag = RagPipeline(HashingEmbeddingProvider(), InMemorySearchIndex(), ExtractiveChatProvider(NO_ANSWER_TEXT))
rag.ingest(load_directory(Path("docs")))
print(rag.answer("How many days do customers have to request a refund?"))
```

## Running tests and quality gates

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m compileall -q src tests
```

The tests need no network access or credentials. The Azure adapters are tested against a
recording fake transport.

## Integrated application (C06)

The FastAPI backend (`knowledge_rag.api`) runs over the service layer
(`knowledge_rag.service`). The Streamlit reviewer UI (`streamlit_app.py`) calls that
backend over HTTP. The execution mode is explicit: `KNOWLEDGE_RAG_MODE=offline` (the
default; no credentials) or `live` (validated `AZURE_*` settings). The mode never falls
back. Install the app dependencies with
`.\.venv\Scripts\python.exe -m pip install -r requirements-app.txt`.

```powershell
.\.venv\Scripts\python.exe -m uvicorn knowledge_rag.api:app --host 127.0.0.1 --port 8000
```

```powershell
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

Run both commands from the repository root after the editable install above. For Docker and Azure Container Apps, see
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). The dual-mode application has been publicly
active since Step 60, and the branded release (commit `672daed`, revision `0000006`) has
been public since Step 64. The previous image `3b5c71e1...` is the rollback baseline.
When building the publication image on Windows, use the command-specific override
`git -c core.autocrlf=false archive`, so that the image holds LF bytes identical to the
commit (see "Release lessons from Step 64" in the deployment guide). For the verified
state of each milestone, see [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

### Streamlit reviewer UI (UI-01)

The UI has five sections: Knowledge, Ask, Agent, Orchestration and Evaluation. It
shows the project title, subtitle and attribution. In the C07 release it also carries
the approved DM AI Engineering identity, matching Modules 7 and 10: the header artwork,
the favicon, and a footer with the logo and the author's GitHub, LinkedIn and Portfolio
links. These are rendered from local copies in `assets/` with native Streamlit
elements, under the Module 10 dark theme in `.streamlit/config.toml`. No custom HTML,
CSS or JavaScript is used. Every result carries an evidence
badge (OFFLINE or LIVE) and renders model and source text as plain text, never as
Markdown or HTML. The citation table lists the marker, source and chunk index for each
verified citation. In the LIVE panel, a "How to connect" note comes before the first
field. Pressing Enter in a connection field leaves the form unsubmitted. Activate
**Validate Connection** by clicking it or pressing Enter or Space when it has focus.

### Reproducing the OFFLINE results

Before starting the API process, set `$env:KNOWLEDGE_RAG_MODE = 'offline'` and
`$env:KNOWLEDGE_RAG_PUBLIC_DEMO = 'true'` in that PowerShell terminal. Leave
`KNOWLEDGE_RAG_BYOK_ENABLED` unset. Start the UI in a separate terminal and open
<http://127.0.0.1:8501>. A reviewer should see:

- 3 preloaded sample chunks;
- **Ask**: the 30-day refund answer citing `refund_policy.md`;
- **Agent**: `final_answer` with 1 tool call;
- **Orchestration**: `verified_answer`;
- **Evaluation**: 10 cases, 8 passed and 2 known limitations, labelled OFFLINE.

These workflow results use deterministic local providers. The cited refund answer is
extractive.

### Public recruiter demo (D1)

`KNOWLEDGE_RAG_PUBLIC_DEMO=true` (the container image default) enables the sample-only
application policy. The server enforces OFFLINE mode for the demo, refuses
caller-supplied documents, preloads the approved samples, and applies request-rate and
per-caller budgets. The UI says that Offline Demo answers are deterministic, not live
Azure AI output. The hosted release also sets `KNOWLEDGE_RAG_BYOK_ENABLED=true`, so
visitors can choose LIVE with their own keys (below). Anonymous access was
enabled by a separately authorized ingress change through the guarded runbook Step 6
(Step 60). Step 6 requires that flag together with every other condition of the public
activation acceptance contract. The image is published only to
a **private** GHCR package and deployed by digest to Azure Container Apps. See
[docs/PUBLIC_DEMO_SECURITY.md](docs/PUBLIC_DEMO_SECURITY.md) for the security and cost
model and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the D2 procedure.

### Dual-mode operation: OFFLINE Demo and LIVE Azure AI (LIVE-01)

The UI offers two execution modes. **Offline Demo** is the default: credential-free,
deterministic, approved samples only, and no paid calls. **LIVE Azure AI** (bring your own
keys) appears only when the backend runs with `KNOWLEDGE_RAG_BYOK_ENABLED=true`. That flag
defaults to `false`, and any malformed value leaves it off. It is a deployment switch, not
user authentication. The public release keeps it enabled (Step 6 requires the flag), so
visitor-funded LIVE is available, and the Offline Demo remains the default.

In the public demo, each caller is limited by the address the Azure ingress observes:
40 actions per minute in either mode, and for LIVE, 10 operations per minute, 60 per
hour and one in flight.
These limits fail closed. Clear Credentials and End LIVE Session stay available after a
limit is reached.

In LIVE mode you supply your own connection. Every LIVE request builds a fresh read-only
pipeline from it, and the app never uses its owner's `AZURE_*` settings.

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

Evaluation always runs the OFFLINE suite. The Orchestration verifier can withhold
paraphrased LIVE answers. Orchestration gives the model stricter answer
rules that match the verifier: verbatim source sentences, one marker each, and no extra
text. Ask and Agent keep the shared prompt. The parser and verifier do not relax for
LIVE. There is no fallback between modes. Authorization, revocation, limits and residual
risks are described in [docs/PUBLIC_DEMO_SECURITY.md](docs/PUBLIC_DEMO_SECURITY.md).

**Verification status:** LIVE-01 has deterministic tests against a socket-level Azure
simulator and controlled browser runs (evidence class B). Actual local Azure LIVE
acceptance is **4 of 4** (class C). Validate, Ask and Agent passed first. Orchestration
passed after two earlier withheld results and the generation-contract correction.
The exact citation-parser rejection in Step 45A remains undetermined. Hosted LIVE BYOK
then passed 4 of 4 on the owner-restricted deployment (Step 54).

## Azure configuration requirements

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

## Live integration smoke test (manual, billable)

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

## Verified limitations

What has been verified: the offline test suite, Ruff, and compilation (recorded in the
project's acceptance evidence; summary in [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)).
Everything below is either untested or known to be missing.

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
- **No logging, tracing, or metrics yet.** LIVE failures report only fixed, sanitized
  categories.
- **The local doubles are for testing only.** They say nothing about model quality.
