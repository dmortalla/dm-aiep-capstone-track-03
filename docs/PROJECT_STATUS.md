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
| C06 D2: Azure deployment and human demo | Owner-restricted deployment PASS (Step 32). Dual-mode release deployed owner-restricted (Step 54) and independently accepted (Step 55) | `6c771b3`; release `e46974d` (now the rollback baseline) | `origin/main` | **Public** since Step 60 (revision `0000004`, image `3b5c71e1...`, now the rollback baseline); superseded by the branded release, revision `0000006`, image `15705b5d...9368` (Step 64) | Accepted (Step 54, hosted OFFLINE and LIVE); public demo accepted (Steps 60 and 64, independent cellular network) | Not accepted |
| C06 UI-01: Enterprise Streamlit presentation | Accepted (Step 34.2 reciprocal; loop closed) | `a83d8a3` (later `5b4b76f`, `e46974d`) | `origin/main` | Public (revision `0000004`, Step 60) | Accepted (Step 54) | Not accepted |
| C06 LIVE-01: Secure LIVE BYOK | Accepted (Step 46.2 reciprocal; loop closed). Actual local Azure LIVE 4 of 4 (Step 47). Hosted LIVE 4 of 4 (Step 54) | `a83d8a3` (later `5b4b76f`, `e46974d`) | `origin/main` | Public, visitor-funded BYOK (revision `0000004`, Step 60) | Accepted (Step 54) | Not accepted |
| C06 Step 48: Release documentation | Accepted (Step 48.2 reciprocal; loop closed) | `a83d8a3` | `origin/main` | n/a | n/a | Not accepted |
| C06 public readiness and activation preflight (Steps 53 to 57) | Candidate accepted (Step 53.2). Deployed release accepted (Step 55, O2 closed). Preflight terminal ACCEPT (Step 56.1) | `e46974d` (application); `4c1b3db` (guard, Step 57) | `origin/main` | Revision `0000004`; `4c1b3db` built no image | Accepted (Step 54) | Preflight closed. Public activation performed in Step 60 |
| C06 Step 58: Documentation reconciliation | Accepted (Step 58.2 reciprocal; binding `da62c859...`) | `ee38106` (Steps 59 and 59.0.1) | `origin/main` | n/a | n/a | Not accepted |
| C06 Step 60: Public activation | PASS (Step 60): Steps 0, 5 and 6 in one fresh shell; the only mutation was removing the `owner-preflight` rule | n/a (no repository change) | n/a | **Public**: revision `0000004`, image `3b5c71e1...` | Public demo ACCEPTED (human, independent cellular network) | Not accepted |
| C07: Closeout (deliverables, branding, documentation) | Scope reconciled (Step 61). Implementation (Step 62), independent review ACCEPT with no corrections (Step 62.1), human visual acceptance (Step 63) | `672daed` (17 paths, Step 64) | `origin/main` (private, fast-forward) | **Public, branded**: revision `0000006`, image `15705b5d...9368` (Step 64) | Public branded demo accepted (human, independent cellular network, Step 64) | Not accepted (final documentation review and publication decisions pending) |

"Git push" records the last verified state of the private repository's `origin/main`,
which is `672daed` after Step 64. Step 65's final documentation reconciliation exists
only as uncommitted working-tree changes on top of `672daed` and needs independent
review before any commit.

Overall engineering story counts are not recorded in this repository's authorized
material, so this file tracks chunks, milestones and steps only.

## Current state at a glance

- **Deployed application release (established by Step 64):** commit
  `672daed27c4b0ef09b3cf8e0c098a4d4d5822699`, candidate binding
  `b530136c80d3881618944fcd1fe480eb` (17 paths). Image
  `ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d12b0f66fab20e354c05b6bc1296c8bc0511c7ee390969310ad269368`
  (private GHCR). Revision `ca-taie-m11-t3-demo--0000006`. Ingress is public with no
  access-restriction rules. Public application:
  <https://ca-taie-m11-t3-demo.livelysmoke-66bd643b.centralus.azurecontainerapps.io>.
  The repository and the package are private.
- **Immediate rollback baseline:** commit `e46974d1c6db323e4a5373772c0c87ac9bfcee1a`,
  image `ghcr.io/dmortalla/knowledge-rag@sha256:3b5c71e1ea2d8de769b5edb3d961b3698f3ca3495502baac639c61d4d86cbf85`,
  historical revision `ca-taie-m11-t3-demo--0000004` (binding
  `8d1646da96df8997b0496ac75a15cf78`, Steps 53.2 and 54). A redeployment creates a new
  revision identifier.
- **Published activation guard:** commit `4c1b3dbd488d050e946a46ff41b32a0ae0306e1b`,
  binding `b18c1050f40f12135b366da24d48eac4` (Step 57). It changes only
  `docs/DEPLOYMENT.md` and one test file. It produced **no** new image or revision.
- **Both operating modes are deployed.** The Offline Demo is credential-free and
  deterministic. LIVE Azure AI runs visitor-funded RAG on Azure AI Search with explicit
  BYOK (`KNOWLEDGE_RAG_BYOK_ENABLED=true`). No owner AI credentials are in the app.
- **Hosted acceptance (Step 54):**
  - OFFLINE workflows passed.
  - LIVE Validate, Ask, Agent and Orchestration passed once each, using the human's
    own resources.
  - Clear Credentials revoked the authorization on the server, and End LIVE Session
    returned the app to OFFLINE.
  - Human UI acceptance: ACCEPT.
- **Quality gates on the deployed release:** Ruff PASS, full suite 766 passed, targeted
  292 passed (reused in Step 54). The Step 57 guard correction added targeted checks:
  3 passed, plus 27 guard fixtures (Steps 56 and 56.1).
- **Actual local Azure LIVE acceptance: 4 of 4.** Validate, Ask and Agent passed in
  Step 41. Orchestration passed in Step 47.
- **Public activation (Step 60, 2026-12-08):**
  - The human approved O3 (cost tolerance and budget-alert monitoring), O4 (residual
    risks) and O5 (activation).
  - In one fresh shell, Step 0, Step 5 with `$ExpectByok = $true` and Step 6 passed.
    The human typed the three Step 6 confirmations.
  - The only Azure mutation was `ingress access-restriction remove` of
    `owner-preflight`. Image, revision, resources, budget and secrets are unchanged.
  - Post-activation checks from the owner network passed: HTTPS health, HTTP 301 to
    HTTPS, no FastAPI route, port 8000 unreachable, OFFLINE Ask, the LIVE form and the
    consent gate.
  - Human public-demo acceptance came from an independent cellular network.
  - Step 7 was not repeated after activation. 0 paid provider calls.
- **C07 branded release (Steps 62 to 64):** the approved DM AI Engineering artwork (byte
  copies of the Module 7/10 assets), the Module 10 theme, the seven course deliverables
  and documentation reconciliation.
  - Step 62 Builder: 772 tests passed, none failed.
  - Step 62.1 independent review: ACCEPT, no corrections. It confirmed the exact 17-path
    candidate, 439 core tests passing, five deployment tests passing and one
    environmental failure, reproduced evaluation and OFFLINE Ask, Agent and
    Orchestration results, and verified security and packaging. Browser rendering was
    inherited. The deck's structure and content were verified, but independent visual
    rendering was unavailable.
  - Step 63: the human accepted the integrated branding and presentation without
    corrections.
  - Step 64: private publication (`672daed`), image build and private GHCR publication,
    owner-restricted deployment, BYOK restoration, guarded public reactivation and
    human acceptance of the public branded demo. 0 paid provider calls.
  - Step 64 deviations: (D1) the first build, made with `git archive` under the global
    `core.autocrlf=true`, produced CRLF text files and was not published; the rebuild used
    `git -c core.autocrlf=false archive` and the `rel-<commit>` tag and matched all 23
    runtime files byte for byte. (D2) Step 5 first stopped because the previous revision
    stayed active for a few seconds after revision `0000005` was ready. The unchanged
    rerun passed, with no corrective Azure mutation.
  - Step 65 (this reconciliation): documentation-only changes in seven files plus a
    read-only public-repository disclosure review. Independent review is pending.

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

Each remaining item needs its own authorization.

Completed:

1. Step 48 documentary acceptance (Step 48.2).
2. Private GitHub releases: `a83d8a3` (UI-01 and LIVE-01), `5b4b76f`, `e46974d` (per-caller
   release) and `4c1b3db` (Step 57 guard correction). The repository is private.
3. Immutable image build and private GHCR publication, verified by digest: `3b5c71e1...`
   (Step 54).
4. Owner-restricted Azure deployment of that digest, with the owner-only rule kept:
   revision `0000004` (Step 54).
5. Personal hosted verification of the Offline Demo and of owner-restricted hosted LIVE
   BYOK (Step 54). Independent deployment acceptance (Step 55, O2 closed).
6. Technical activation preflight: O1 caller separation (Step 56), repeated forwarding
   fields (Step 56.0.2), and terminal independent acceptance (Step 56.1).

7. Step 58 documentation reconciliation, accepted in Step 58.2 and published as
   `ee38106` (Steps 59 and 59.0.1).
8. **O3, O4 and O5 human decisions** (Step 60): hosting-cost tolerance with
   budget-alert monitoring (the USD 10 budget alerts and does not cap spending; about
   USD 58.32 per continuous 30-day month is a historical estimate, not a bill), residual
   risk acceptance, and activation authorization.
9. Public activation in one fresh shell, Steps 0, 5 (`$ExpectByok = $true`) and 6
   (Step 60).
10. Post-activation verification: bounded checks and human acceptance from an
    independent network (Step 60). Step 7 was not repeated; the Step 54 measurements
    stand.

11. **C07 closeout (Steps 61 to 63):** the seven course deliverables and the approved
    personal branding with the Module 10 theme: implemented (Step 62), independently
    accepted (Step 62.1) and human visually accepted (Step 63).
12. Private Git publication of the accepted C07 candidate: `672daed` (Step 64).
13. C07 branded release: image build, GHCR publication, governed redeployment and public
    reactivation, with human acceptance of the public branded demo (Step 64).

In progress:

14. **Step 65 final documentation reconciliation and public-repository disclosure
    assessment.** Builder candidate complete. It is uncommitted and awaits independent
    review.

Pending, each separately authorized:

15. Independent review of the Step 65 candidate, then a separately authorized private
    docs-only commit and push.
16. Public repository publication. It has **not** been authorized or performed. The
    disclosure assessment is CONDITIONAL on human decisions (license, course-material
    and artwork provenance, and account-identifier exposure); see the Step 65 evidence.
17. Ongoing O3 budget-alert monitoring.
18. Academic reviewer access to the private repository, and academic submission (a
    submission-time decision).
19. Optional deck correction to slide 10 (needs separate authorization).
20. LinkedIn and portfolio publication (not authorized).

Engineering acceptance, the actual application release, the final documentation
candidate, private Git publication, public repository publication, academic submission
and LinkedIn publication are separate states. Engineering acceptance, the actual
application release and the private Git publication of that release are done. The final
documentation candidate awaits independent review. Public repository publication,
academic submission and LinkedIn publication are not done. The capstone is **not**
formally complete.

The procedures are in [DEPLOYMENT.md](DEPLOYMENT.md). The security boundaries are in
[PUBLIC_DEMO_SECURITY.md](PUBLIC_DEMO_SECURITY.md).

## C06 hosted dual-mode release, public readiness and activation, and C07 (Steps 52 to 65)

| Step | Result | Disposition |
|---|---|---|
| 52 | Owner-restricted revision `0000003` (image `e71c1218...`): both operating modes and second-network denial accepted. | ACCEPTED. Retained as the owner-restricted rollback baseline. |
| 53 / 53.1 / 53.2 | Per-caller public admission: 40 actions per minute, 10 LIVE per minute, 60 LIVE per hour, one LIVE call in flight, keyed by the ingress-observed address. Visitor disclosure. Step 6 replaced by the dual-mode acceptance contract. | ACCEPTED (53.2 reciprocal). Binding `8d1646da...`. |
| 54 | Private release `e46974d` and private GHCR image `3b5c71e1...` deployed owner-restricted as revision `0000004`. Hosted OFFLINE and LIVE 4 of 4, revocation and End LIVE Session verified. Per-caller limits enforced across sessions; forged headers ignored. Scale-to-zero demonstrated about 5.5 minutes after activity. Cold start 54.9 s to HTTPS, about 57 s to a usable UI. Human UI acceptance. | PASS_QUALIFIED. O1 to O5 left open. |
| 55 | Independent acceptance of the exact commit, image and revision. The committed Step 6 budget guard was found incompatible with the live Azure budget. | O2 CLOSED. Activation blocked pending O1 and the guard fix. |
| 56 | Budget guard corrected (local candidate `b18c1050...`). O1 two-network check: separate caller budgets observed. The temporary rule was removed and owner-only ingress restored exactly. | O1 PASS. The report was appended after creation; the original prefix is preserved and verified in Step 56.1. |
| 56.0.2 | Hosted repeated forwarding fields consume the owner's caller budget. | PASS. |
| 56.1 | Independent reciprocal review of the guard and the preflight evidence. One replica was seen running about 11 minutes after the last known activity, cause not proven. | Terminal ACCEPT; no corrections; loop closed. |
| 57 | Private publication of the guard correction, commit `4c1b3db`. No image build, publication or Azure change. | PASS. |
| 58 | Documentation reconciliation of README.md, docs/PROJECT_STATUS.md and docs/DEPLOYMENT.md. | ACCEPTED (Step 58.2 reciprocal; binding `da62c859...`). Published as `ee38106` (Steps 59 and 59.0.1). |
| 60 | Public activation under O3, O4 and O5: Steps 0, 5 and 6 in one fresh shell; `owner-preflight` rule removed; no other Azure change. A clipboard contamination incident in the first shell caused no mutation; that shell was abandoned. | PASS. PUBLIC_ACTIVATION=ACTIVE. Human public-demo acceptance from an independent cellular network. 0 paid calls. |
| 61 | C07 consolidated closeout scope reconciliation (seven deliverables, Module 7/10 branding precedents). | READY_FOR_IMPLEMENTATION. |
| 62 | C07 consolidated implementation: deliverables, branding assets, Module 10 theme, documentation reconciliation. Local browser verification at 375 to 3440 px. 772 tests passed, 0 failed. | Builder READY_FOR_REVIEW (accepted in Step 62.1). |
| 62.1 | Independent review: 17-path candidate `b530136c...`, 439 core tests, five deployment tests passed and one environmental failure, evaluation and OFFLINE workflows reproduced, security and packaging verified, deck structure and content verified (visual rendering unavailable). | ACCEPT; corrections required: none; loop closed. |
| 63 | Human visual acceptance of the integrated branding and the deck. | ACCEPTED; no corrections. |
| 64 | Private release `672daed`; branded image `15705b5d...9368` in private GHCR; owner-restricted revisions `0000005` and `0000006`; guarded public reactivation; public branded demo accepted by the human. Deviations D1 (CRLF build, not published, byte-exact rebuild) and D2 (transient Step 5 revision overlap, unchanged rerun passed). 0 paid calls. | PASS. Branded release public. |
| 65 | Final documentation reconciliation of seven files and a read-only public-repository disclosure review. | Builder READY_FOR_REVIEW. Publication readiness CONDITIONAL. Not committed. |

Operational notes:

- Scale-to-zero was demonstrated, but it is not guaranteed. An open browser tab can
  keep a replica running.
- The USD 10 monthly budget sends alerts at actual 50 percent, actual 100 percent and
  forecast 100 percent. It does not stop spending.
- Cost figures are the historical estimates in item 8 above, not measured bills.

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
- These are historical deployment facts, not a current cloud inspection. The items above
  were completed later for the dual-mode release (Steps 52 to 56.1), and public
  activation followed in Step 60.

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
  personally accepted by the human in the deployed Streamlit UI. (Step 21 criterion. The
  owner-restricted deployment, verification and personal acceptance were met in Step
  54. Final C06 milestone acceptance has not been recorded.)
