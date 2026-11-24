# Public demo: security and cost model (D1)

The public demonstration lets anyone on the internet use the Knowledge Intelligence
System without signing in. This document states what an anonymous visitor can and cannot
do, where each boundary is enforced, and the risk that remains. The deployment procedure
is in [DEPLOYMENT.md](DEPLOYMENT.md).

## Assumptions

- The attacker is anonymous and can script against anything public: the Streamlit page,
  its WebSocket protocol, and any URL on the app's host name. **Hidden UI controls are
  not a security boundary.**
- Only port 8501 (Streamlit) is reachable through ingress. Port 8000 (FastAPI) has no
  ingress route. The API is still hardened as though it were reachable, because the UI
  forwards visitor input to it.
- The demo holds no confidential data. The knowledge base is three approved,
  synthetic sample documents.

## What a visitor can do

| Capability | Available | Enforcement |
|---|---|---|
| Open the UI without an account | Yes | External HTTPS ingress, no authentication (by design). |
| Browse samples; ingest them again | Yes (idempotent) | Samples are preloaded. Chunk IDs are content hashes, so re-ingesting changes nothing. |
| Ask questions with cited answers (C01) | Yes | Questions are 1 to 2,000 characters, `top_k` is 1 to 5, and the answer is extractive from the 3 sample chunks. |
| Run the bounded agent (C02) and orchestration (C03) | Yes | Accepted C02 and C03 budgets and allowlists. Outputs are sanitized views. |
| View the evaluation (C04) | Yes | Computed once per process and cached. Always labelled OFFLINE. |

## What a visitor cannot do, and where it is enforced

| Threat | Control | Layer |
|---|---|---|
| Switch to LIVE mode or reach paid providers | The mode comes only from the server environment. With `KNOWLEDGE_RAG_PUBLIC_DEMO=true`, any mode other than `offline` makes the service not ready, and no Azure pipeline is built. No `AZURE_*` setting or secret exists in the deployment. No request field selects a mode: schemas are strict and extra fields are rejected with 422. | `service.build_service`, API schemas, deployment spec |
| Supply credentials | No route accepts credentials. Unknown fields are rejected. | API schemas |
| Upload documents or grow the shared index | `ingest/documents` returns **403** `not_permitted` in the public demo. Sample ingestion accepts only approved names. The UI has no upload control, and Streamlit `maxUploadSize` is 1 MB. | `KnowledgeService.ingest_documents`, Streamlit config |
| Oversized or malformed requests | POST bodies over 2.5 MB get 413 before parsing, including streamed bodies with no length. Strict pydantic models return 422 with field paths only. Streamlit WebSocket messages are capped at 5 MB. | `_HttpBoundary`, API schemas, Streamlit config |
| Request floods (CPU and queueing) | The API allows 120 requests per process per 60 seconds and returns **429** with `Retry-After`. Only GET health and readiness probes are exempt. The public UI permits 12 actions per session per 60 seconds, reuses ready status for 10 seconds and caches evaluation results for that session. Domain calls are serialized. There is at most 1 replica. | `RateLimiter`, Streamlit session state, service lock, scale rule |
| Privileged tools or MCP expansion | The C02 agent's tool allowlist is unchanged. The C05 MCP server is a separate stdio process that the container never starts, with no HTTP surface. | Accepted C02/C05 code, Dockerfile `CMD` |
| Cloud resource changes | The app has no Azure credentials or managed identity. Azure's registry configuration references the app-level GHCR secret for private image pulls. | Deployment spec |
| Secret disclosure | The image contains no secrets. The pull token is used only by the platform's image pull and never reaches the app's environment. Errors are fixed strings, with no input echo or upstream detail. `/ready` reports setting names only. Streamlit shows no error details. | Dockerfile, API error handlers, Streamlit config |
| Arbitrary file access | No route reads files. Streamlit static serving is off, file watching is off, and the agent API is off. | Streamlit config |
| Markup or script injection in rendered output | Answers, source names and errors render with `st.text` or in data tables, never as Markdown or HTML. | `streamlit_app.py` |
| Developer controls | `toolbarMode = "viewer"` hides the Deploy button and the developer menu. | Streamlit config |
| Misleading evidence | Every result carries the OFFLINE badge. A **Public demo** notice says the answers are deterministic extractive output, not a live Azure AI model. | `streamlit_app.py` |
| Misconfiguration | After trimming whitespace and normalizing case, `KNOWLEDGE_RAG_PUBLIC_DEMO` accepts only `true` or `false`. A malformed value leaves the service unready with the public restrictions applied. The image default is `true`. The API readiness probe (`/ready`) keeps a misconfigured revision out of service. The D2 preflight refuses tags, the wrong subscription, tenant or region, and existing resources. | `service.build_service`, Dockerfile, deployment spec |

## Residual risks (accepted for a recruiter demo)

1. **Availability.** Every anonymous session shares the API budget. Reconnecting with
   multiple sessions can still exhaust it, and enough sessions can exhaust UI memory.
   The per-session limit is a guard against repeated work inside one session. The API
   sees Streamlit's connection and has no trustworthy visitor identity. Azure ingress
   IP rules are used to restrict preflight access.
2. **Shared state.** All visitors share one in-memory index. In the public demo it holds
   only the samples and cannot be changed, so a visitor cannot affect another visitor's
   results. The index resets on every restart and is rebuilt from the samples.
3. **Pull-credential dependency.** Every cold start pulls the private image. An expired
   or revoked token, or a GHCR outage, makes the demo unavailable until it is rotated or
   restored. Rotation is described in DEPLOYMENT.md.
4. **GitHub Packages transfer.** The image is about 710 MB uncompressed. Record current
   GHCR transfer and billing terms at D2 and measure the private-image cold start.
5. **No authentication** on the public surface, by design. Privileged capabilities (LIVE
   mode, caller documents) are not exposed there. Their separate deployment requires
   Entra ID or private ingress (DEPLOYMENT.md, "Private LIVE deployment").
6. **Supply chain.** Dependencies are pinned exactly, and the base image is pinned by
   digest. Security updates need a deliberate rebuild and re-verification.

## Cost exposure

Scale-to-zero, one replica and the budget alert **reduce** cost. **None of them is a
hard cap.** Any public traffic, including bots, wakes the replica, and an open Streamlit
tab keeps it awake through its WebSocket.

The example assumes one continuously active replica for a full month. Requests and
outbound bytes depend on traffic. **Verify rates with the Azure pricing calculator
for `centralus` before D2.**

| Meter | Monthly quantity (0.75 vCPU, 1.5 GiB, 30.4 days) | Free grant | Approximate charge |
|---|---|---|---|
| vCPU-seconds (active) | 1,971,000 | 180,000 | about USD 43 |
| GiB-seconds (active) | 3,942,000 | 360,000 | about USD 11 |
| Requests | depends on traffic | 2 million | USD 0.40 per extra million |
| Outbound data transfer | depends on traffic | first 100 GB | per GB beyond that |
| Log Analytics | none (`--logs-destination none`) | n/a | USD 0 |

The free grants are per subscription and are shared with any other Container Apps usage
in it. Realistic recruiter use costs a small fraction of the worst case. The USD 10
budget alert (50% and 100% of actual spend, 100% of forecast) is how unusual traffic is
noticed. Billing data lags by hours, so the alert can arrive after the money is spent.

## Safe shutdown

When a budget alert arrives, or anything looks wrong:

1. `az containerapp ingress disable --name ca-taie-m11-t3-demo --resource-group rg-darrellmortalla-4021`
   stops all public access at once. With no traffic, the replica scales to zero.
2. Verify that the replica scales down. Delete the app if usage must stop
   immediately or the replica persists (DEPLOYMENT.md, Step 8).
3. Check the cost the next day and again three days later. Tear down if the demo is no
   longer needed.

## Verification

Automated: `tests/test_public_demo_security.py` covers the mode lock, the
misconfiguration paths, the document refusal, no network access, the rate limit, no
secret disclosure, the route inventory, UI labelling, the hardened Streamlit and
Dockerfile settings, and the deployment spec's shape. The accepted C06 tests
(`tests/test_api.py`, `tests/test_service.py`, `tests/test_streamlit_app.py`,
`tests/test_deployment.py`) continue to cover body limits, error sanitization and plain
text rendering.

Deployed: DEPLOYMENT.md, Step 5 (restricted) and Step 6 (public).
