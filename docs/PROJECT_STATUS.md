# Project status: Module 11, Track 3 (Knowledge Intelligence System)

Each state is recorded only once it has been verified. The status columns are
independent of each other.

| Chunk | Technical acceptance | Git commit | Git push | Deployment | Human UI validation | Final milestone acceptance |
|---|---|---|---|---|---|---|
| C01: Azure RAG | Accepted (Steps 4B to 15.3; live smoke PASS) | `91fd264` | `origin/main` (in sync at C06 preflight) | n/a | n/a | n/a |
| C02: Tool-using agent | Accepted (Step 16.2) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C03: Orchestration | Accepted (Step 17.4) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C04: Evaluation | Accepted (Step 18.2) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C05: MCP | Accepted (Step 19.2) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C06: Integrated app (local) | Accepted (Step 21.2) | Not committed | Not pushed | n/a | n/a | n/a |
| C06 D1: Public-demo security and deployment readiness | **Reviewer corrections (Step 26.1); ACCEPTED - Step 26.2 reciprocal verification complete; D2 deployment pending** | Not committed | Not pushed | n/a (D2) | n/a (D2) | Not accepted |
| C06 D2: Azure deployment and human demo | Not started | n/a | n/a | **Pending authorization** | **Pending** | Not accepted |
| C07: Security, governance, deliverables | Not started | n/a | n/a | n/a | n/a | n/a |

## C06 D1 detail (Step 26, Builder)

- Target: an anonymous public Streamlit demo (OFFLINE, approved samples) on Azure
  Container Apps, pulled by digest from a private GHCR package, with an internal FastAPI.
- Implemented:
  - server-side public-demo enforcement (`KNOWLEDGE_RAG_PUBLIC_DEMO`: OFFLINE only, no
    caller documents, preloaded samples);
  - a global API rate budget (429) and a public UI per-session action budget;
  - hardened Streamlit configuration;
  - a digest-pinned base image;
  - the GHCR and D2 runbook, with fail-closed preflight and validation in a restricted
    phase;
  - the security and cost model.
- Verification results are recorded in the Step 26 Builder and Step 26.1 Reviewer evidence.
- Not done (D2, separately authorized):
  - image publication;
  - pull-token creation;
  - any Azure resource;
  - deployed verification;
  - the human browser demonstration.

## C06 detail (Step 21, Builder)

- Implemented locally: the service layer, FastAPI backend, Streamlit UI, OFFLINE and
  LIVE modes with no fallback, the Dockerfile, and the deployment and rollback guide.
- Verified locally on 2026-11-21 (details and hashes in the Step 21 Builder evidence):
  - Ruff: clean. pytest: 479 passed (414 accepted C01-C05 tests and 65 new C06 tests).
    All 29 source and test files compile.
  - Integrated demo: uvicorn and Streamlit, with the UI driven through the Streamlit agent
    API against the live local backend. Ingest, cited ask, agent, orchestration and
    evaluation all ran, labelled OFFLINE.
  - Local Docker smoke test: the image builds, runs as uid 10001, passes its HEALTHCHECK,
    and the API and UI containers interoperate. Built locally only; nothing pushed.
- Not yet done:
  - Azure deployment, which needs authorization;
  - live-mode execution of the integrated application;
  - human validation of the deployed UI.
- C06 is **not complete** until it is deployed, verified, and personally accepted by the
  human in the deployed Streamlit UI.
