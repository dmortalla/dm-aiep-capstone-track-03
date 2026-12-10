# Architecture: Agentic Knowledge Intelligence System

**AI Search Using Retrieval Augmented Generation on Microsoft Azure**

Module 11 capstone, Track 3: "AI Knowledge Intelligence System (Azure AI Search RAG)".
This document is the course deliverable **Architecture diagrams**. Every diagram shows
what is implemented in this repository. Nothing here is a proposal, and limitations are
stated next to the component they affect.

Diagrams are Mermaid source in this file, so they are version-controlled with the code
and render on GitHub. Module and environment-variable names match the source in
`src/knowledge_rag/` and `docs/DEPLOYMENT.md`.

| Diagram | Question it answers |
|---|---|
| 1. System context | Who uses the system, and which external services does it reach? |
| 2. Layered components | Which module does what, and which way do calls flow? |
| 3. Dual-mode execution and trust boundaries | Where do OFFLINE and LIVE differ, and whose credentials are used? |
| 4. Orchestration request sequence | How does a verified, cited answer get released or withheld? |
| 5. Azure deployment topology | What runs where in Azure, and what is publicly reachable? |
| 6. Security and governance controls | Which control is enforced where? |

## 1. System context

```mermaid
flowchart LR
    visitor(["Visitor or reviewer<br/>(anonymous, browser)"])
    owner(["Owner / operator<br/>(PowerShell runbook)"])
    subgraph app["Agentic Knowledge Intelligence System<br/>(Azure Container Apps)"]
        ui["Streamlit UI"]
        api["FastAPI backend"]
    end
    subgraph visitorAzure["Visitor's own Azure subscription (LIVE only, optional)"]
        search[("Azure AI Search<br/>existing index, query key")]
        aoai["Azure OpenAI<br/>embedding + chat deployments"]
    end
    ghcr[("Private GHCR<br/>image by digest")]
    visitor -- "HTTPS" --> ui
    ui -- "HTTP 127.0.0.1:8000" --> api
    api -. "LIVE BYOK only:<br/>visitor keys, read-only search" .-> search
    api -. "LIVE BYOK only" .-> aoai
    owner -- "guarded runbook<br/>(Steps 0-8)" --> app
    ghcr -- "image pull" --> app
```

- The **OFFLINE Demo** (the default) needs no credentials and makes no external calls. It
  answers from approved sample documents with deterministic local providers.
- **LIVE Azure AI** is optional and visitor-funded (BYOK). It calls only the visitor's
  own Azure resources. The deployment holds no owner AI credentials.
- The read-only **MCP server** (`knowledge_rag.mcp`) is a local stdio process for MCP
  clients. It is not started in the container, so it is not part of the hosted context.

## 2. Layered components

```mermaid
flowchart TB
    subgraph presentation["Presentation (streamlit_app.py)"]
        ui["Streamlit reviewer UI<br/>plain-text rendering, native theme,<br/>branding from local assets"]
        client["ApiClient<br/>(api_client.py, httpx)"]
    end
    subgraph backend["Backend (api.py)"]
        api["FastAPI routes /api/v1/*<br/>body limits, rate limit, sanitized errors"]
    end
    subgraph service["Service layer (service.py)"]
        svc["KnowledgeService<br/>mode lock, public-demo policy, samples"]
        byok["LIVE BYOK gateway (byok.py)<br/>consent, authorization, limits, pinned transport"]
    end
    subgraph core["Domain core"]
        pipe["C01 RagPipeline (pipeline.py)<br/>ingest, retrieve, cite"]
        agent["C02 Agent harness (agent.py)<br/>tool allowlist, step budget"]
        orch["C03 Orchestrator (orchestration.py)<br/>retrieval role + verifier role"]
        evalr["C04 EvaluationRunner (evaluation.py)<br/>10 deterministic cases, traces"]
        mcp["C05 MCP server (mcp.py)<br/>stdio, 1 read-only tool"]
    end
    subgraph providers["Providers (providers.py protocols)"]
        local["Local doubles (local.py)<br/>hashing embedder, in-memory index,<br/>extractive chat"]
        azure["Azure REST adapters (azure.py)<br/>Azure OpenAI + Azure AI Search"]
    end
    ingest["Ingestion (ingestion.py)<br/>.txt/.md, chunking, stable ids"]

    ui --> client --> api --> svc
    svc --> pipe & agent & orch & evalr
    svc --> byok --> azure
    orch --> agent --> pipe
    evalr --> orch
    mcp --> pipe
    pipe --> ingest
    pipe --> local
    pipe --> azure
```

Rules the code enforces:

- The UI is presentation only. It reaches domain logic only through the FastAPI backend
  over HTTP and makes no grounding, citation or authorization decision.
- Model and source text are rendered as plain text, never as Markdown or HTML. A test
  forbids `st.html`, `unsafe_allow_html`, components and `<style>` in the UI source.
- The core package has no third-party runtime dependencies. The Azure adapters use the
  standard library's `urllib`.

What each agentic component actually does:

| Component | Implemented behavior | Not claimed |
|---|---|---|
| C02 agent harness | Runs a planner against an allowlist of two tools, `search_knowledge_base` and `answer_with_citations`. Enforces a step budget (at most 10) and output limits, sanitizes tool results and records a full step trace. | The app's Agent workflow uses the **deterministic planner** in both modes. The harness also has a model-backed `ChatPlanner`, which is tested with fakes but not wired into the application. |
| C03 orchestration | A **retrieval role** (deterministic plan: search, answer, finalize) followed by a **verification role**: deterministic structural and extractive checks of every cited sentence and of citation provenance. | Not autonomous multi-LLM collaboration, and not semantic entailment. In LIVE mode the model only generates the cited answer text. |
| C04 evaluation | Ten declarative cases run through the real orchestrator with local providers. Each case gets a bounded, sanitized trace summary. | No runtime telemetry, tracing backend or metrics export. Evaluation always runs OFFLINE. |
| C05 MCP | Read-only stdio server, protocol revision `2025-06-18` subset, one tool over `RagPipeline.retrieve`, with frame and session limits. | No network transport, and not hosted in Azure. |

## 3. Dual-mode execution and trust boundaries

```mermaid
flowchart LR
    subgraph browser["Visitor browser (untrusted)"]
        mode{"Execution mode<br/>(default: Offline Demo)"}
        form["LIVE connection form<br/>masked keys + 2 consents"]
    end
    subgraph container["Container App (owner-operated, no owner AI credentials)"]
        subgraph uiTier["ui container :8501 (public via ingress)"]
            session["Session state<br/>visitor keys held temporarily"]
        end
        subgraph apiTier["api container :8000 (no ingress)"]
            offline["OFFLINE path<br/>local doubles + approved samples"]
            live["LIVE path<br/>fresh read-only pipeline per request"]
            authz["Session-bound authorization<br/>revocation, expiry, limits"]
        end
    end
    subgraph vaz["Visitor's Azure (visitor pays)"]
        vs[("AI Search: docs/search only")]
        vo["Azure OpenAI: embeddings + chat"]
    end
    mode -- "Offline Demo" --> offline
    mode -- "LIVE Azure AI" --> form --> session --> authz --> live
    live -- "HTTPS 443, pinned transport,<br/>allowlisted Azure host families" --> vs & vo
```

| Boundary | Control (where enforced) |
|---|---|
| Internet to UI | Azure ingress: HTTPS only (`allowInsecure: false`), target port 8501 only, per-caller limits keyed by the ingress-observed address (UI). |
| UI to API | Loopback `127.0.0.1:8000` inside the app. Port 8000 has no ingress. The API applies body limits, a process-wide rate limit and sanitized errors. |
| OFFLINE path | `KNOWLEDGE_RAG_MODE=offline` with `KNOWLEDGE_RAG_PUBLIC_DEMO=true`. The server refuses any other mode and any caller-supplied document, and there is no fallback between modes. |
| LIVE path (opt-in) | Requires `KNOWLEDGE_RAG_BYOK_ENABLED=true`, both consents, and a validated connection. Keys stay in the visitor's session. Each LIVE request builds a read-only pipeline and never reads the owner's environment. |
| API to visitor Azure | Only `*.search.windows.net`, `*.openai.azure.com` and `*.cognitiveservices.azure.com` on port 443, with public-address DNS checks. Server-fixed API versions, `top_k=3`, `max_tokens=500`, temperature 0. |
| Model output | Untrusted. Citations must resolve to retrieved chunks. Orchestration withholds answers that fail verification (fail closed). |

## 4. Orchestration request sequence

```mermaid
sequenceDiagram
    autonumber
    actor V as Visitor
    participant UI as Streamlit UI
    participant API as FastAPI
    participant O as Orchestrator (C03)
    participant R as Retrieval role (C02 harness)
    participant P as RagPipeline (C01)
    participant Ver as Verification role
    V->>UI: Question (Orchestration, Run)
    UI->>UI: Session and per-caller budgets
    UI->>API: POST /api/v1/orchestrate (or /live/orchestrate + authorization)
    API->>O: run(question)
    O->>R: deterministic plan
    R->>P: search_knowledge_base (bounded top_k)
    P-->>R: evidence chunks (untrusted data)
    R->>P: answer_with_citations
    P-->>R: answer with [n] markers resolved to chunks
    R-->>O: final_answer + step trace
    O->>Ver: verify sentences and provenance against first-search evidence
    alt every check passes
        Ver-->>O: supported
        O-->>API: verified_answer + citations
    else any check fails
        Ver-->>O: rejected (reason)
        O-->>API: answer withheld (fail closed)
    end
    API-->>UI: JSON result, evidence label OFFLINE or LIVE
    UI-->>V: plain-text answer, citations table, role table
```

## 5. Azure deployment topology

```mermaid
flowchart TB
    internet(["Internet"])
    subgraph rg["Resource group (Central US)"]
        subgraph env["Container Apps environment cae-taie-m11-t3-demo (Consumption)"]
            subgraph appbox["Container App ca-taie-m11-t3-demo (0 to 1 replicas, Single revision mode)"]
                uic["ui: streamlit_app.py :8501<br/>0.5 vCPU / 1 GiB"]
                apic["api: uvicorn knowledge_rag.api :8000<br/>0.25 vCPU / 0.5 GiB"]
            end
        end
        budget["Budget USD 10/month<br/>alerts 50% / 100% / forecast 100%<br/>(alert, not a cap)"]
    end
    ghcr[("ghcr.io/dmortalla/knowledge-rag<br/>private, pulled by digest")]
    internet -- "HTTPS 443 to ingress, target 8501" --> uic
    uic -- "127.0.0.1:8000" --> apic
    ghcr -- "pull secret ghcr-pull-token" --> appbox
```

- One immutable image, two containers. The API container's default command runs
  uvicorn, and the UI container overrides it with Streamlit.
- Environment: `KNOWLEDGE_RAG_MODE=offline`, `KNOWLEDGE_RAG_PUBLIC_DEMO=true`,
  `KNOWLEDGE_RAG_BYOK_ENABLED=true`. There is no `AZURE_*` variable, no managed identity,
  and the only secret is the registry pull token.
- The publicly active release is the branded C07 release: commit `672daed`, image
  `ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d...9368`, revision
  `ca-taie-m11-t3-demo--0000006` (established in Step 64; see
  [DEPLOYMENT.md](DEPLOYMENT.md)). The previous release (commit `e46974d`, image
  `3b5c71e1...`, historical revision `0000004`) is the immediate rollback baseline. The
  C07 release changed presentation, packaging and documentation only. The component
  relationships in this document are unchanged.
- The standalone MCP server (`mcp.py`) is not part of this topology. No application
  service starts it or calls it.
- There is no infrastructure-as-code and no CI/CD pipeline. Resources were created
  through the guarded PowerShell runbook.

## 6. Security and governance controls

```mermaid
flowchart LR
    subgraph gov["Governance (human)"]
        h1["Separate explicit authorization<br/>per release, deploy, activation"]
        h2["Independent technical acceptance<br/>of exact commit and image digest"]
        h3["Evidence records with SHA-256<br/>(outside the repository)"]
    end
    subgraph deploy["Deployment controls (runbook)"]
        d1["Step 0 preflight<br/>subscription, digest, identity"]
        d2["Step 5 restricted validation"]
        d3["Step 6 activation guard<br/>12-condition acceptance contract"]
        d4["Step 8 kill switch, rollback, teardown"]
    end
    subgraph runtime["Runtime controls (code)"]
        r1["Mode lock + sample-only public demo"]
        r2["Session, per-caller, API and LIVE limits"]
        r3["BYOK consent, masking, revocation"]
        r4["Endpoint allowlist + pinned transport"]
        r5["Citation resolution + verifier (fail closed)"]
        r6["Hardened Streamlit config<br/>no static serving, viewer toolbar"]
    end
    h1 --> d1 --> d2 --> d3
    h2 --> d3
    d3 --> runtime
    d4 -.-> runtime
    h3 -.-> h2
```

Not implemented, and recorded in [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md):
Microsoft Entra ID or managed identity, a secret store, key rotation automation,
content-level prompt-injection filtering, runtime telemetry export (logs, traces,
metrics), infrastructure-as-code, CI/CD and multi-replica high availability.

## Seven-topic map

The course topics come from the owner-supplied transcription of the Module 11 course
page. That transcription has not been reconciled against the original course image.

| Course topic | Where it is implemented | Diagram |
|---|---|---|
| Production-grade RAG system | `pipeline.py`, `ingestion.py`, `azure.py`, `local.py` | 2, 3, 4 |
| Tool-using AI agents with harness controls | `agent.py` | 2, 4 |
| Multi-agent orchestration | `orchestration.py` (retrieval role and deterministic verifier role) | 2, 4 |
| Evaluation & observability pipelines | `evaluation.py` (observability limited to evaluation and step traces) | 2 |
| MCP integrations | `mcp.py` (local stdio server) | 1, 2 |
| Deployment infrastructure | `Dockerfile`, `docs/DEPLOYMENT.md` | 5 |
| Security & governance layer | `service.py`, `byok.py`, `api.py`, `docs/PUBLIC_DEMO_SECURITY.md` | 3, 6 |
