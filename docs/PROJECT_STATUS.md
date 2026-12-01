# Project status: Module 11, Track 3 (Agentic Knowledge Intelligence System)

Each state is recorded only once it has been verified. The status columns are
independent of each other. A later success never rewrites an earlier failure: historical
results are kept with their own dispositions.

## Status summary

| Chunk | Technical acceptance | Git commit | Git push | Deployment | Human UI validation | Final milestone acceptance |
|---|---|---|---|---|---|---|
| C01: Azure RAG | Accepted (Steps 4B to 15.3; live smoke PASS) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C02: Tool-using agent | Accepted (Step 16.2) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C03: Orchestration | Accepted (Step 17.4) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C04: Evaluation | Accepted (Step 18.2) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C05: MCP | Accepted (Step 19.2) | `91fd264` | `origin/main` | n/a | n/a | n/a |
| C06: Integrated app (local) | Accepted (Step 21.2) | `6c771b3` | `origin/main` | See D2 | See D2 | Not accepted |
| C06 D1: Public-demo security and deployment readiness | Accepted (Step 26.2 reciprocal) | `6c771b3` | `origin/main` | See D2 | See D2 | Not accepted |
| C06 D2: Azure deployment and human demo | Owner-restricted deployment PASS (Step 32) | `6c771b3` | `origin/main` | Owner-restricted, earlier `6c771b3` image; not public | **Pending** | Not accepted |
| C06 UI-01: Enterprise Streamlit presentation | Accepted (Step 34.2 reciprocal; loop closed) | Not committed | Not pushed | Not deployed | Pending (hosted) | Not accepted |
| C06 LIVE-01: Secure LIVE BYOK | Accepted (Step 46.2 reciprocal; loop closed). Actual local Azure LIVE 4 of 4 (Step 47) | Not committed | Not pushed | Not deployed | Pending (hosted) | Not accepted |
| C06 Step 48: Release documentation | Accepted (Step 48.2 reciprocal; loop closed) | Not committed | Not pushed | n/a | n/a | Not accepted |
| C07: Security, governance, deliverables | Not started | n/a | n/a | n/a | n/a | n/a |

"Git push" records the last verified state of the private repository's `origin/main`
(Step 27 closeout, reconfirmed by the Step 32 baseline). UI-01, LIVE-01 and the Step 48
documents exist only as uncommitted working-tree changes on top of `6c771b3`.

Overall engineering story counts are not recorded in this repository's authorized
material, so this file tracks chunks, milestones and steps only.

## Current state at a glance

- **Enhanced release candidate:** 16 working-tree paths on `main` over HEAD `6c771b3`.
  It combines UI-01 and LIVE-01. The application source, tests and configuration were
  accepted by the Step 46.2 reciprocal verification. The release documents are under
  independent review.
- **Accepted engineering candidate:** binding `0121ed723a5ab5f55f0f053333828766`.
  The binding is the MD5 of the ordered `sha256sum` lines (`<sha256>  <path>` + LF).
  Step 48 changes only the four documentation paths, so the final documentary
  candidate has a new binding. That binding is recorded in the Step 48 evidence.
- **Formal quality gates on the accepted bytes (Step 46.2):**
  - Ruff PASS;
  - focused suite 286 passed;
  - full suite 730 passed;
  - compilation of 32 files PASS.
- **Actual local Azure LIVE acceptance: 4 of 4.** Validate, Ask and Agent passed in
  Step 41. Orchestration passed in Step 47.
- **Existing hosted deployment:** the owner-restricted Container App from Step 32. It
  runs the earlier D1 image built from commit `6c771b3`, not the enhanced candidate.
  No hosted LIVE BYOK has ever been enabled.
- **Public activation:** pending separate authorization. Anonymous access is OFFLINE
  only and requires the LIVE BYOK flag to be absent.

## C06 LIVE-01 history

### Implementation and engineering acceptance

| Step | Result | Disposition |
|---|---|---|
| 36 / 36.1 / 36.2 | Request-scoped, read-only LIVE BYOK. Includes the pinned transport, strict consent, session-bound authorization, admission and concurrency limits, revocation and the public-ingress BYOK guard. Built into the UI-01 design. | ACCEPTED (36.2 reciprocal). Socket-level simulator and controlled browser evidence only. |
| 41 | First actual local Azure session: Validate PASS, Ask PASS (citation [1] `refund_policy.md`), Agent PASS (`final_answer`). Orchestration ran but did not reach `verified_answer`: the generated answer was withheld by the verifier, a fail-closed result. Explicit revocation confirmed. | **FAIL** (3 of 4 positive outcomes). |
| 44 / 44.1 / 44.2 | Sanitized diagnostic propagation. Orchestration reports `"<tool>: <category>"` from fixed tool names and allowlisted categories. Exception messages are never read. State is isolated per run with a `ContextVar`. | ACCEPTED (44.2 reciprocal). |
| 45A | Targeted actual Validate PASS. Orchestration returned `retrieval_failed` (stop reason `tool_error`, `answer_with_citations: citation_error`). The answer was withheld. Local credential cleanup was confirmed and the authority-holding process was stopped. | **FAIL** (cumulative 3 of 4). Explicit server-side revocation acknowledgement **unconfirmed**. |
| 45.1 | Offline diagnosis. Confirmed a generation-contract defect: Orchestration's answer tool used the shared prompt, which allows paraphrase and repeated markers, while the C03 verifier requires verbatim, singly cited sentences. No parser, verifier or propagation defect was demonstrated. | The exact Step 45A citation-parser rejection branch **remains undetermined**. |
| 46 | 46-F01: Orchestration-only generation contract. 46-U01: native `enter_to_submit=False` on the LIVE connection form. 46-U02: "How to connect" guidance before the first LIVE field. Plus a Builder-found watchdog timeout-classification fix. | READY_FOR_REVIEW. |
| 46.1 | Reviewer correction W01: a deadline-aborted exchange that ended in a clean EOF could have been returned as a success. Added a per-request abort `Event` and a post-cleanup timeout check. Added a citation-renumbering identity regression. | Corrections made. |
| 46.2 | Reciprocal verification, including negative controls that reproduce the EOF defect in the pre-correction code. Ruff PASS, 286 focused, 730 full, 32 compiled. | **ACCEPTED**; corrections required: none; loop closed. |

### Actual LIVE acceptance

| Capability | Accepted evidence | Result |
|---|---|---|
| Azure Validate Connection | Step 41; refreshed in Step 45A and Step 47 | PASS |
| LIVE Ask | Step 41 | PASS |
| LIVE Agent | Step 41 | PASS |
| LIVE Orchestration | Step 41 FAIL and Step 45A FAIL (historical); Step 47 on binding `0121ed72...` | PASS (Step 47) |

The Step 41 Validate, Ask and Agent results carry forward because their successful
execution paths, prompts, probe and call ceilings are unchanged. The provider-path
changes in Steps 46 and 46.1 affected the Orchestration-specific generation prompt
and deadline-aborted transport exchanges. Step 46 also made two UI changes recorded
above (Steps 46.2 and 47).

Step 47 Orchestration (2026-11-29), local loopback runtime with `KNOWLEDGE_RAG_BYOK_ENABLED=true`:

- Outcome `verified_answer`; grounding `supported`; retrieval stop reason `final_answer`.
- Two evidence sources. One verified citation with complete-sentence support and
  100 percent lexical overlap.
- Answer, as continuous prose: *Customers may request a full refund within 30 days of
  purchase. [1]*
- Citation [1]: `refund_policy.md`, chunk index 0. The verifier checked that the cited
  chunk ID exists in the first-search evidence and that its source and index match.
  The opaque storage identifier is not shown in the UI and was not inspected by the
  human.
- Provider requests: 3 embeddings, 3 Search and 2 chat, 8 in total. These counts are
  derived from the code paths of the observed successful run. No per-request provider
  telemetry was collected.
- Configured aggregate chat output ceiling: 516 tokens. Actual token usage is
  unverified.
- Estimated incremental cost: up to USD 0.00048 under the historical pricing and usage
  assumptions. Actual billed cost is unverified.
- Automatic retries 0. Additional LIVE attempts 0.
- Cleanup:
  - Clear Credentials reported that the local credentials were cleared and that the
    server-side authorization was revoked (explicit revocation confirmed for this
    session);
  - End LIVE Session returned the UI to OFFLINE;
  - all 4 owned processes were terminated and the loopback listeners were released.
- Candidate integrity 16 of 16 before and after. Protected state unchanged. No hosted
  action.

Later evidence does not fill earlier gaps. The Step 45A revocation acknowledgement stays
unconfirmed, and the exact Step 45A parser branch stays undetermined.

### Known limitations of the LIVE evidence

- Actual token usage and billed cost for the LIVE-01 acceptance runs remain unverified.
- The model is untrusted. Step 47 shows one compliant answer, not guaranteed compliance.
  The verifier still withholds non-compliant answers.
- The narrow-layout (375 px) UI checks used viewport emulation, not a physical device.
- An intermittent Streamlit AppTest timeout has been observed in development runs. Its
  cause is unconfirmed, and it did not occur in the Step 46.2 formal runs.

## Remaining release obligations

Each item needs its own authorization. None is complete.

1. Step 48 documentary acceptance, by independent review.
2. Separately authorized private GitHub release: commit and push of the accepted
   candidate.
3. Enhanced immutable container image build and private GHCR publication, verified by
   digest.
4. Enhanced owner-restricted Azure deployment: update the existing app to the new
   digest with the owner-only ingress rule kept.
5. Personal hosted application verification, OFFLINE first. Owner-restricted hosted
   BYOK is optional and separately authorized.
6. Separately authorized public activation. LIVE BYOK must be removed first; the public
   surface is the OFFLINE demonstration.
7. C07: security, governance and production-readiness closeout.
8. Final portfolio and LinkedIn publication.

The procedures are in [DEPLOYMENT.md](DEPLOYMENT.md). The security boundaries are in
[PUBLIC_DEMO_SECURITY.md](PUBLIC_DEMO_SECURITY.md).

## C06 D2 detail (Step 32, deployment execution)

- 2026-11-24: Container App `ca-taie-m11-t3-demo` created in one atomic request with
  the owner-only ingress rule already in place. The existing environment
  `cae-taie-m11-t3-demo` and budget were reused unchanged.
- Revision `ca-taie-m11-t3-demo--fqd37pa`. Both containers use
  `ghcr.io/dmortalla/knowledge-rag@sha256:086a4f0da5f017114158fc54e4f61e19dae648e8e4c9d801def0fdcc9841ea33`.
- Verified:
  - OFFLINE public-demo environment and readiness;
  - HTTPS health 200 and HTTP to HTTPS redirect;
  - no FastAPI response on the public path, and external port 8000 unreachable;
  - Consumption profile with 0 to 1 replicas;
  - the private registry pull secret as the only secret.
- Not yet done:
  - independent deployed acceptance;
  - second-network denial;
  - cold-start and scale-to-zero measurement;
  - the human browser validation;
  - public activation.
- These are historical deployment facts, not a current cloud inspection.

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
- Image publication, the pull credential and the owner-restricted deployment were later
  completed in D2 (above).

## C06 UI-01 detail (Step 34, accepted in Step 34.2)

- Enterprise presentation layer in `streamlit_app.py` and `.streamlit/config.toml`.
  It adds the project title, subtitle and Techademy attribution, and a dark theme with
  measured contrast.
- Two Reviewer corrections:
  - known evaluation failures are shown in full;
  - the off-origin favicon was removed, leaving 0 off-origin assets.
- Functional baseline preserved: 3 chunks; the 30-day refund answer citing
  `refund_policy.md`; Agent `final_answer` with 1 tool call; Orchestration
  `verified_answer`; Evaluation 10/8/2.
- Mobile real-device touch is unverified (viewport emulation only).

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
    and the API and UI containers interoperate.
- C06 is **not complete** until the enhanced candidate is deployed, verified, and
  personally accepted by the human in the deployed Streamlit UI.
