# Knowledge RAG — Track 3 Capstone (Chunk C01)

## Purpose

This is the foundation of the Track 3 "AI Knowledge Intelligence System" capstone: a small,
testable retrieval-augmented generation (RAG) pipeline. It is designed to run on
Azure AI Search and Azure OpenAI, and it ships with deterministic local doubles so it can
be tested without cloud credentials.

C01 covers ingestion, chunking, provider interfaces, bounded retrieval, and cited answers.
Agents, multi-agent orchestration, evaluation, observability, MCP, deployment, and
governance come in later chunks.

## Architecture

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

Requires Python 3.12. There are no runtime dependencies; dev tools are pinned.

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
back. Install the app dependencies with `pip install -r requirements-app.txt`.

```powershell
.\.venv\Scripts\python.exe -m uvicorn knowledge_rag.api:app --host 127.0.0.1 --port 8000
```

```powershell
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

Both commands need `src` on `PYTHONPATH`. For Docker and Azure Container Apps (not yet
deployed), see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). For the verified state of each
milestone, see [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

### Public recruiter demo (D1)

`KNOWLEDGE_RAG_PUBLIC_DEMO=true` (the container image default) turns the app into an
anonymous public demonstration. The server enforces OFFLINE mode, refuses caller-supplied
documents, preloads the approved samples, and applies a request-rate budget. The UI says
that answers are deterministic, not live Azure AI output. The image is published only to
a **private** GHCR package and deployed by digest to Azure Container Apps. See
[docs/PUBLIC_DEMO_SECURITY.md](docs/PUBLIC_DEMO_SECURITY.md) for the security and cost
model and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the D2 procedure.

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

What has been verified: the offline test suite, Ruff, and compileall (see
`EVIDENCE/m11-t3-c01-step4B-builder.txt`). Everything below is either untested or known to
be missing.

- **Azure has not been tested live.** The request and response shapes follow the
  documented REST APIs and are checked against fakes only. Nothing was called or provisioned
  on Azure.
- **`min_score` is backend-specific.** The default of `0.1` is tuned for the local cosine
  double. Azure AI Search scores use a different scale and need calibrating.
- **Authentication uses API keys only.** There is no Microsoft Entra ID / managed identity,
  no key rotation, and no secret store integration yet.
- **Prompt-injection defense is limited to instructions.** The system prompt tells the model
  to treat sources as data. Nothing filters content or detects injection.
- **Citations are structural only.** `[n]` markers are checked against the retrieved
  sources. Whether the cited text actually supports the claim is not checked; that belongs
  to the evaluation chunk.
- **Retrieval is vector-only.** There is no hybrid (BM25) search, semantic ranker,
  reranking, or metadata filtering.
- **No retries, backoff, rate-limit handling, or async I/O.** Transport errors fail fast as
  `ProviderError`.
- **Only `.txt` and `.md` files are ingested**, up to 5 MB each. Directory scans skip
  symbolic links and junctions. The context budget counts chunk text in characters.
- **Upsert is idempotent for unchanged chunks.** Source identifiers must be unique within
  an index. Ingesting edited or removed files can leave old chunks in the index.
- **No logging, tracing, or metrics yet.**
- **The local doubles are for testing only.** They say nothing about model quality.
