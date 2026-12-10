# Production readiness checklist

This is the course deliverable **Production readiness checklist** for the Module 11
Track 3 capstone. Each item is one of:

- **MET**: implemented and verified, with the evidence named;
- **PARTIAL**: implemented with a stated gap;
- **NOT MET**: absent, with the reason.

The system is a production-grade **public demonstration**: a hardened, cost-bounded,
single-replica deployment with a credential-free OFFLINE mode and opt-in,
visitor-funded LIVE BYOK. It is **not** a production enterprise service. The NOT MET
items below would need to be closed first.

Evidence references: repository files, tests, and acceptance steps (Step N), which are
kept as hashed evidence records outside this repository and summarized in
[PROJECT_STATUS.md](PROJECT_STATUS.md).

Status date: 2026-12-09 (C07 Step 65 documentation reconciliation). Public release as
established by Step 64: commit `672daed`, image
`ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d...9368`, revision
`ca-taie-m11-t3-demo--0000006`, with the integrated branding. The previous unbranded
release (commit `e46974d`, image `3b5c71e1...`, historical revision `0000004`) is the
immediate rollback baseline. Step 65 made no new cloud observation. The repository and
the registry package are private.

## 1. Functionality (CR-D1 end-to-end AI platform)

| # | Item | Status | Evidence |
|---|---|---|---|
| F1 | Ingestion, retrieval and cited answers (C01) | MET | `pipeline.py`; `tests/test_pipeline.py`; live smoke (Steps 15 to 15.3) |
| F2 | Bounded tool-using agent with allowlist and step budget (C02) | MET | `agent.py`; `tests/test_agent.py`; hosted Agent (Step 54) |
| F3 | Retrieval and deterministic verification orchestration (C03) | MET | `orchestration.py`; `tests/test_orchestration.py`; LIVE `verified_answer` (Steps 47, 54) |
| F4 | Deterministic evaluation suite (C04) | MET | [EVALUATION_REPORT.md](EVALUATION_REPORT.md): 10 cases, 8 pass, 2 documented limitations |
| F5 | MCP server (C05) | PARTIAL | `mcp.py`, `tests/test_mcp.py`: a local stdio server with one read-only tool. It is not hosted and has no network transport. |
| F6 | Integrated UI and API with OFFLINE and LIVE modes | MET | `streamlit_app.py`, `api.py`, `tests/test_streamlit_app.py`, `tests/test_api.py`; hosted acceptance (Step 54) |
| F7 | Real Azure AI Search and Azure OpenAI execution | PARTIAL | Local and hosted LIVE 4 of 4 (Steps 41, 47, 54) on one index and one pair of deployments only |
| F8 | Model output quality | PARTIAL | The verifier fails closed. The model is untrusted, compliance is not guaranteed, and paraphrases are withheld (c04-10). |

## 2. Security

| # | Item | Status | Evidence |
|---|---|---|---|
| S1 | No owner AI credentials in the deployment; no owner-funded anonymous AI | MET | Step 6 guard; Step 60 configuration (no `AZURE_*`, no secretRef) |
| S2 | Public demo mode lock and sample-only corpus; caller documents refused | MET | `service.py`; `tests/test_public_demo_security.py` |
| S3 | Session, per-caller, process-wide API and LIVE limits (fail closed) | MET | `byok.py`, `api.py`, `streamlit_app.py`; hosted per-caller checks (Steps 54, 56, 56.0.2) |
| S4 | BYOK consent, masked keys, session-bound authorization, revocation | MET | `tests/test_byok.py`, `tests/test_streamlit_app.py`; hosted revocation (Step 54) |
| S5 | LIVE endpoint allowlist, public-address DNS checks, pinned transport, read-only search | MET | `byok.py`; simulator tests (Step 46.2) |
| S6 | HTTPS only; the API has no public route | MET | Step 60: HTTP 301 to HTTPS, port 8000 unreachable, no FastAPI response, LIVE POST 405 |
| S7 | Hardened Streamlit (no static serving, viewer toolbar, no error details, XSRF) | MET | `.streamlit/config.toml`; `tests/test_public_demo_security.py` |
| S8 | Untrusted text rendered as plain text; no custom HTML, CSS or JavaScript | MET | `tests/test_streamlit_app.py::test_app_uses_no_custom_html_scripts_or_credential_inputs` |
| S9 | Non-root container, digest-pinned base, no secrets in the image | MET | `Dockerfile`; `tests/test_deployment.py` |
| S10 | Private source and registry | MET | Private GitHub repository; private GHCR, anonymous pull returns 401 (Step 60) |
| S11 | Microsoft Entra ID or managed identity | NOT MET | API keys only (LIVE uses visitor keys). Out of scope for the demonstration. |
| S12 | Secret store and automated key rotation | NOT MET | Only one registry pull secret, rotated manually ([DEPLOYMENT.md](DEPLOYMENT.md), "Rotation, expiry and pull failure") |
| S13 | Content-level prompt-injection detection | NOT MET | The system prompt treats sources as data, and the tool allowlist blocks injected tool calls (c04-07). Nothing filters content. |
| S14 | Guaranteed memory erasure of visitor keys | NOT MET | A documented residual risk ([PUBLIC_DEMO_SECURITY.md](PUBLIC_DEMO_SECURITY.md)), disclosed to visitors in the LIVE panel |

## 3. Governance

| # | Item | Status | Evidence |
|---|---|---|---|
| G1 | Public activation acceptance contract (12 conditions), enforced by a guarded runbook step | MET | [PUBLIC_DEMO_SECURITY.md](PUBLIC_DEMO_SECURITY.md); DEPLOYMENT.md Step 6; guard fixtures (Steps 56, 56.1, 57) |
| G2 | Separate human authorization for publication, deployment and activation | MET | O3, O4 and O5 decisions recorded (Step 60) |
| G3 | Independent technical acceptance of each release | MET | Steps 55, 56.1 and 58.2 for the earlier release. The C07 candidate: Step 62.1 ACCEPT (no corrections), human visual acceptance (Step 63) and human digest acceptance (Step 64). |
| G4 | Residual risks documented and accepted | MET | PUBLIC_DEMO_SECURITY.md "Residual risks"; O4 (Step 60) |
| G5 | Evidence records with hashes for every accepted step | MET | Project evidence records (outside the repository) |
| G6 | Automated policy enforcement in CI | NOT MET | There is no CI pipeline. Quality gates are run manually and recorded. |

## 4. Reliability and operations

| # | Item | Status | Evidence |
|---|---|---|---|
| R1 | Health and readiness probes | MET | `/health`, `/ready`, `/_stcore/health`; Step 5 probe checks |
| R2 | Rollback and kill switch documented and kept ready | MET | DEPLOYMENT.md Step 8 (kill switch, image restore, teardown) |
| R3 | Scale to zero and cold start measured | PARTIAL | Scale-to-zero about 5.5 minutes after activity, cold start about 57 s to a usable UI (Step 54). Scale-down is not guaranteed: a replica was seen about 11 minutes after activity (Step 56.1). |
| R4 | High availability (more than one replica, multiple zones) | NOT MET | At most 1 replica, by design, to bound cost |
| R5 | Retries and backoff for provider calls | NOT MET | Transport errors fail fast as typed errors. LIVE calls are limited, not retried. |
| R6 | Runtime observability (structured logs, traces, metrics, alerts on errors) | NOT MET | No telemetry export. API access logs are off. LIVE failures report fixed sanitized categories. Evaluation-time traces only (C04). |
| R7 | Cost monitoring | PARTIAL | USD 10 monthly budget with 3 alerts. It alerts and does not cap spending. Monitoring procedure in Step 60. LIVE token usage and billed cost were not measured. |
| R8 | Infrastructure-as-code | NOT MET | Resources created and changed through the guarded PowerShell runbook |

## 5. Quality

| # | Item | Status | Evidence |
|---|---|---|---|
| Q1 | Lint, compile and automated tests with no network or credentials | MET | Ruff, `compileall`, pytest: 766 passed on the earlier release (Step 54). C07 candidate: 772 passed, 0 failed (Step 62 Builder); the Step 62.1 independent run reproduced 439 core tests and 5 of 6 deployment tests, the sixth failing for an environmental reason. Not repeated for the documentation-only Step 65 changes. |
| Q2 | UI tests through the real API contract | MET | `tests/test_streamlit_app.py` (Streamlit AppTest over the FastAPI TestClient) |
| Q3 | Responsive and accessible UI | PARTIAL | Measured browser checks at 375 to 3440 px, keyboard-reachable links, measured contrast of at least 5.2:1 (Step 62). Viewport emulation only, not physical devices. |
| Q4 | Retrieval and answer-quality benchmark | NOT MET | No labelled dataset, retrieval metrics or answer scoring (EVALUATION_REPORT.md section 7) |

## 6. Documentation (course deliverables)

| # | Deliverable | Status | Location |
|---|---|---|---|
| D1 | End-to-end AI platform | MET | Public deployment (Step 60) and this repository |
| D2 | Architecture diagrams | MET | [ARCHITECTURE.md](ARCHITECTURE.md) |
| D3 | Evaluation report | MET | [EVALUATION_REPORT.md](EVALUATION_REPORT.md) |
| D4 | Deployment documentation | MET | [DEPLOYMENT.md](DEPLOYMENT.md) |
| D5 | Demo presentation | MET | [DEMO_PRESENTATION.pptx](DEMO_PRESENTATION.pptx) and the live script [DEMO_PRESENTATION.md](DEMO_PRESENTATION.md) |
| D6 | GitHub repository | PARTIAL | Private repository. How academic reviewers get access is a submission-time decision. |
| D7 | Production readiness checklist | MET | This document |

## Release evidence of the C07 branded release (Step 64)

Verified properties (established by Step 64, not new Step 65 observations):

| Property | Result |
|---|---|
| Exact image contents | 23 runtime files, each byte-equal to the commit `672daed` blobs; no `.git`, `.env`, `docs/`, `tests/`, presentation or evidence files |
| Non-root runtime | uid `10001` (`appuser`) |
| Secure public accessibility | HTTPS only, HTTP 301 to HTTPS, no FastAPI route, port 8000 unreachable |
| Independent-network verification | Human cellular check: denied (HTTP 403) while owner-restricted; branded app and credential-free OFFLINE cited answer after guarded activation |
| Branded presentation | Header, logo, favicon, footer and Module 10 theme observed on the public URL; human visual acceptance (Step 63) and public branded-demo acceptance (Step 64) |
| OFFLINE functionality | Public cited answer for the refund question, 3 indexed chunks |
| LIVE BYOK availability and gating | Offered publicly with masked fields, two unticked consents and status "Not validated". No owner AI credentials, no `AZURE_*` settings, no owner-funded anonymous AI |
| Resource and budget preservation | Resource envelope, scale rule 0 to 1 and the USD 10 budget unchanged; budget spend USD 0 observed at that checkpoint |
| Private registry protection | Anonymous manifest and token requests refused; publisher token revoked; the existing pull token was preserved |
| Credential cleanup | Temporary `write:packages` token revoked; Docker login removed |
| Rollback readiness | Previous image `3b5c71e1...` retained as the rollback baseline; kill switch unchanged |

Documented limits and qualifications that remain:

- The USD 10 monthly budget is an alert mechanism and **not** a hard spending cap. The USD 0
  spend was an observation at the Step 64 checkpoint, not a guarantee of future zero
  charges.
- Scale-to-zero is demonstrated (Step 54) but not guaranteed. One replica was running at
  the close of Step 64 because browser sessions were open, and scale-to-zero was not
  re-measured.
- Paid hosted LIVE evidence is the Step 54 evidence. It was not re-executed on revision
  `0000006`, and no paid provider calls were made in Step 64 or Step 65.
- Runtime observability remains NOT MET (R6). The "multi-agent" orchestration is a
  retrieval role plus a deterministic verifier, and the app uses the deterministic agent
  planner.
- The deck `DEMO_PRESENTATION.pptx` slide 10 still describes the C07 branded release as a
  pending candidate (see [DEMO_PRESENTATION.md](DEMO_PRESENTATION.md)). This is a
  non-blocking presentation correction that needs separate authorization.
- Release disposition of the engineering candidate is separate from public repository
  readiness. The repository is private. See [PROJECT_STATUS.md](PROJECT_STATUS.md).
