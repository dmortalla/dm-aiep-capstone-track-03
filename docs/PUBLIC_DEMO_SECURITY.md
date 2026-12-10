# Security architecture: public demo (D1) and LIVE BYOK (LIVE-01)

The public demonstration lets anyone on the internet use the Agentic Knowledge
Intelligence System without signing in. It was first activated on 2026-12-08 (Step 60)
under the acceptance contract below, on revision `ca-taie-m11-t3-demo--0000004` (image
`3b5c71e1...`, now the rollback baseline). The branded C07 release, commit `672daed`,
image `ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d...9368`, revision
`ca-taie-m11-t3-demo--0000006`, was redeployed and publicly reactivated through the same
guarded Step 6 in Step 64 (2026-12-09), with the human's three typed confirmations. That
is the current public state as established by Step 64. Step 32 recorded the earlier
owner-restricted deployment, which is superseded. This document covers:

- what an anonymous visitor can and cannot do, and where each boundary is enforced;
- how the optional LIVE BYOK mode handles user credentials;
- how answers are kept grounded;
- the risk that remains.

The deployment procedure is in [DEPLOYMENT.md](DEPLOYMENT.md). Milestone and evidence
status is in [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Public activation acceptance contract

The approved final architecture is **dual-mode**: the deterministic OFFLINE demonstration
is the default, and LIVE Azure AI is an explicit, visitor-funded bring-your-own-key
(BYOK) opt-in. Neither mode may be removed to make public activation easier. This
contract replaces the earlier rule that public activation required the BYOK flag to be
absent (Step 53). DEPLOYMENT.md Step 6 enforces the deployment-checkable conditions
before it removes the owner-only ingress rule. Every condition must hold:

1. **Both modes preserved.** The API runs `KNOWLEDGE_RAG_MODE=offline` with
   `KNOWLEDGE_RAG_PUBLIC_DEMO=true` and `KNOWLEDGE_RAG_BYOK_ENABLED=true`, and nothing else.
2. **Explicit LIVE opt-in and consent.** OFFLINE is the default. LIVE needs both the
   execution consent and the cost acknowledgement, which the API schema and service enforce.
3. **No owner credentials or owner-funded provider access.** No `AZURE_*` variable, no
   secret other than `ghcr-pull-token`, and no managed identity. BYOK never reads the
   environment and never falls back to owner credentials.
4. **Effective server-side request limits.** The deployed image is the independently
   accepted digest that carries all of these limits:
   - the per-session limits;
   - the per-caller limits ("Per-caller limits", below);
   - the process-wide API limit;
   - the LIVE concurrency, rate and session limits.
5. **Endpoint validation and network protections.** The approved Azure host families,
   the pinned transport, public-address DNS checks and read-only Search operations.
6. **Credential isolation and revocation.** Keys are masked and held per session, and
   authorization tokens are bound to the session and the exact connection. Clear
   Credentials, End LIVE Session and expiry clear local keys and request server-side
   revocation. The UI reports when revocation could not be confirmed.
7. **External API isolation.** Ingress targets port 8501 only, with no additional port
   mappings. Port 8000 is unreachable, and the public API path returns no FastAPI response.
8. **HTTPS enforcement.** External ingress with `allowInsecure: false`, and HTTP
   redirects to HTTPS.
9. **Bounded hosting consumption.** Consumption profile, 0 to 1 replicas, API 0.25 vCPU
   and 0.5 GiB, UI 0.5 vCPU and 1 GiB, one HTTP scale rule, and the budget alert in
   place.
10. **Visitor disclosure.** The LIVE panel states:
    - the keys authorize calls to the visitor's resources;
    - the owning Azure account is billed;
    - keys are held temporarily in server-side session memory;
    - what Clear and End do;
    - a request already running may still finish;
    - memory erasure cannot be guaranteed.
11. **Independent technical acceptance** of the exact candidate and image digest.
12. **Separate, explicit human authorization** for the actual public activation. This
    contract, a passing review or a passing runbook check does not authorize activation.

The residual risks below remain after activation and are accepted only through
condition 12.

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
| Supply credentials | Only the LIVE BYOK validate and run routes take provider credentials, and only for the visitor's own Azure resources, after both consents. Without `KNOWLEDGE_RAG_BYOK_ENABLED=true` the UI hides LIVE controls and the API denies well-formed LIVE requests with 403 `not_permitted`. Request validation and HTTP limits can reject requests earlier. | API schemas, BYOK flag, "LIVE BYOK" below |
| Upload documents or grow the shared index | `ingest/documents` returns **403** `not_permitted` in the public demo. Sample ingestion accepts only approved names. The UI has no upload control, and Streamlit `maxUploadSize` is 1 MB. | `KnowledgeService.ingest_documents`, Streamlit config |
| Oversized or malformed requests | POST bodies over 2.5 MB get 413 before parsing, including streamed bodies with no length. Strict pydantic models return 422 with field paths only. Streamlit WebSocket messages are capped at 5 MB. | `_HttpBoundary`, API schemas, Streamlit config |
| Request floods (CPU and queueing) | The API allows 120 requests per process per 60 seconds and returns **429** with `Retry-After`. Only GET health and readiness probes are exempt. The public UI permits 12 actions per session per 60 seconds, and 40 actions per caller network per 60 seconds across all of that network's sessions ("Per-caller limits"). It shares one ready status across sessions for 10 seconds and caches evaluation results per session. Domain calls are serialized. There is at most 1 replica. | `RateLimiter`, `PublicStatusCache`, Streamlit session state, `CallerThrottle`, service lock, scale rule |
| Privileged tools or MCP expansion | The C02 agent's tool allowlist is unchanged. The C05 MCP server is a separate stdio process that the container never starts, with no HTTP surface. | Accepted C02/C05 code, Dockerfile `CMD` |
| Cloud resource changes | The app has no Azure credentials or managed identity. Azure's registry configuration references the app-level GHCR secret for private image pulls. | Deployment spec |
| Secret disclosure | The image contains no secrets. The pull token is used only by the platform's image pull and never reaches the app's environment. Errors are fixed strings, with no input echo or upstream detail. `/ready` reports setting names only. Streamlit shows no error details. | Dockerfile, API error handlers, Streamlit config |
| Arbitrary file access | No route reads files. Streamlit static serving is off, file watching is off, and the agent API is off. | Streamlit config |
| Markup or script injection in rendered output | Answers, source names and errors render with `st.text` or in data tables, never as Markdown or HTML. | `streamlit_app.py` |
| Developer controls | `toolbarMode = "viewer"` hides the Deploy button and the developer menu. | Streamlit config |
| Misleading evidence | Every result carries the OFFLINE badge. A **Public demo** notice says the answers are deterministic extractive output, not a live Azure AI model. | `streamlit_app.py` |
| Misconfiguration | After trimming whitespace and normalizing case, `KNOWLEDGE_RAG_PUBLIC_DEMO` accepts only `true` or `false`. A malformed value leaves the service unready with the public restrictions applied. The image default is `true`. The API readiness probe (`/ready`) keeps a misconfigured revision out of service. The D2 preflight refuses tags, the wrong subscription, tenant or region, and existing resources. | `service.build_service`, Dockerfile, deployment spec |

## Residual risks (accepted for a recruiter demo)

1. **Availability.** Every anonymous session shares the API budget and the LIVE capacity.
   Per-caller limits bound action and LIVE admissions across sessions from one network.
   Distributed clients with many addresses can still exhaust shared capacity.
   - Page loads and reruns still use UI resources. Sessions share ready status reads,
     but an unavailable backend can receive failed status refresh attempts.
   - The API sees Streamlit's connection and has no visitor identity. The Streamlit tier
     sees a network address, not an authenticated visitor.
   - Azure ingress IP rules restrict preflight access.
2. **Shared state.** All visitors share one in-memory index. In the public demo it holds
   only the samples and cannot be changed, so a visitor cannot affect another visitor's
   results. The index resets on every restart and is rebuilt from the samples.
3. **Pull-credential dependency.** Every cold start pulls the private image. An expired
   or revoked token, or a GHCR outage, makes the demo unavailable until it is rotated or
   restored. Rotation is described in DEPLOYMENT.md.
4. **GitHub Packages transfer.** The image is about 710 MB uncompressed. Record current
   GHCR transfer and billing terms at D2 and measure the private-image cold start.
5. **No authentication** on the public surface, by design. Privileged capabilities
   (owner-credential LIVE mode, caller documents) are not exposed there. Visitor-funded
   LIVE BYOK is exposed only under the acceptance contract above. Their separate deployment requires
   Entra ID or private ingress (DEPLOYMENT.md, "Private LIVE deployment").
6. **Supply chain.** Dependencies are pinned exactly, and the base image is pinned by
   digest. Security updates need a deliberate rebuild and re-verification.

## Cost exposure

Scale-to-zero, one replica and the budget alert **reduce** cost. **None of them is a
hard cap.** Any public traffic, including bots, wakes the replica, and an open Streamlit
tab keeps it awake through its WebSocket.

The example assumes one continuously active replica for a full month. Requests and
outbound bytes depend on traffic. The charges below come from the rates assumed when D1
was prepared. They are not a current price quote. **Verify rates with the Azure pricing
calculator for `centralus` before each deployment.**

| Meter | Monthly quantity (0.75 vCPU, 1.5 GiB, 730 hours, about 30.4 days) | Free grant | Approximate charge |
|---|---|---|---|
| vCPU-seconds (active) | 1,971,000 | 180,000 | about USD 43 |
| GiB-seconds (active) | 3,942,000 | 360,000 | about USD 11 |
| Requests | depends on traffic | 2 million | USD 0.40 per extra million |
| Outbound data transfer | depends on traffic | first 100 GB | per GB beyond that |
| Log Analytics | none (`--logs-destination none`) | n/a | USD 0 |

The free grants are per subscription and are shared with any other Container Apps usage
in it. Actual cost depends on replica uptime, traffic and remaining free grants. The USD 10
budget alert (50% and 100% of actual spend, 100% of forecast) is how unusual traffic is
noticed. Billing data lags by hours, so the alert can arrive after the money is spent.

## Safe shutdown

When a budget alert arrives, or anything looks wrong:

1. `az containerapp ingress disable --name ca-taie-m11-t3-demo --resource-group rg-darrellmortalla-4021`
   disables external ingress. Confirm the URL has stopped serving the application.
2. Verify that the replica scales down. Delete the app if usage must stop
   immediately or the replica persists (DEPLOYMENT.md, Step 8).
3. Check the cost the next day and again three days later. Tear down if the demo is no
   longer needed.

## LIVE BYOK (LIVE-01)

LIVE Azure AI lets a user run Ask, Agent and Orchestration against **their own** Azure
AI Search index and Azure OpenAI deployments. It is off unless the API runs with
`KNOWLEDGE_RAG_BYOK_ENABLED=true` (default `false`; malformed values mean off). With it
off, the UI shows no LIVE controls and well-formed requests reaching the LIVE service
are denied with 403 `not_permitted`. The flag is a deployment switch, not user authentication.

Public LIVE BYOK is permitted only under the "Public activation acceptance contract"
and a separate human activation decision. The public threat statement:

- **Visitor-funded provider usage.** Every provider call uses the visitor's keys against
  the visitor's resources, and the account that owns them is billed. The owner's AI
  resources are never used.
- **Stolen-key laundering.** Anyone could send stolen Azure keys through the app's egress
  address and hide their own origin. This is mitigated by:
  - the per-caller, session and process limits;
  - read-only Search operations, fixed provider operations and the 500-token chat cap.

  It is not prevented.
- **Credential custody.** Visitors trust a third-party demo with keys held temporarily in
  server memory ("Credential custody", below). The LIVE panel discloses this.
- **Owner-funded hosting.** LIVE requests keep the replica busy longer. The limits below
  bound the rate, and one replica bounds the size, but neither is a monetary cap ("Cost
  exposure").

### Credential custody and trust boundaries

| Boundary | What crosses it | Protection |
|---|---|---|
| Browser to Streamlit | The human enters keys in masked fields and submits the connection form | Streamlit WebSocket over HTTPS when hosted; `type=password` with `autocomplete=new-password`; no plaintext display |
| Streamlit session | The connection, keys included, in that session's `st.session_state` only | No `st.cache_*`, query parameters, logs or URLs; Clear and End overwrite the fields in the browser too |
| UI to API | The connection with each LIVE request, over in-pod loopback HTTP | Strict pydantic models with `SecretStr` keys; validation errors never echo values; no request-body logging |
| API to Azure | Each key only to its own approved host | Pinned transport (below) |

The API keeps **no** credentials, documents, answers or clients between requests. Each
operation builds a request-scoped pipeline from the submitted connection and discards it.
The BYOK path never reads `AZURE_*` environment settings, so the app owner's credentials
can never be inherited. Python cannot guarantee that memory holding a key is erased, and
Streamlit keeps a disconnected session for about two minutes
(`server.disconnectedSessionTTL`) before discarding it. Closing the tab does not instantly
clear server memory.

### Endpoint and transport controls

- Endpoints must be `https` origins in the approved Azure commercial families
  (`*.search.windows.net`, `*.openai.azure.com`, `*.cognitiveservices.azure.com`), port 443,
  lower case, with no IP literals, user-info, paths, queries or fragments. Index, deployment
  and vector-field names are bounded and path-safe.
- Each provider transport accepts only its own exact operations: Search `docs/search`;
  OpenAI `embeddings` and `chat/completions` on the named deployments, with server-fixed
  API versions. It accepts only its own key. A Search key can never reach the OpenAI host,
  and `docs/index` (a write) is refused before any network activity.
- DNS is resolved once, by a bounded resolver (at most 4 pending lookups). If **any**
  answer is not an ordinary public unicast address, the call is refused. That covers
  loopback, private, link-local and metadata, carrier-grade NAT, multicast, reserved and
  unspecified addresses, documentation ranges, every IPv4-mapped or IPv4-embedding IPv6
  form, and the Azure platform address 168.63.129.16.
- The connection goes directly to the vetted IP, with TLS certificate and hostname
  verification for the original hostname, so there is no second resolution and DNS
  rebinding cannot redirect it. Proxies are ignored, redirects are never followed, and
  there are no automatic retries.
- Limits: requests at most 256 KB, responses at most 2 MB, a 10-second connection
  timeout, a 20-second total deadline per provider call (DNS, connect, TLS, headers and
  body; a watchdog stops slow-drip responses), and a 60-second deadline per LIVE operation.
- **Watchdog deadline aborts fail closed.** When the deadline passes, the watchdog sets
  a per-request abort event and then shuts the socket down. A shutdown can end a
  close-delimited body read with a clean EOF instead of an error. After watchdog cleanup,
  any exchange whose abort event is set is rejected as `timeout`, even if it holds
  well-formed JSON. Network errors raised before the deadline keep their
  `network_error` classification. This closes the known EOF path, though not every
  conceivable transport failure. A response that completes at the same instant the
  watchdog fires is discarded as a timeout.
- Failures map to fixed, categorized messages such as `live_auth_failed` and
  `live_timeout`. Provider bodies, keys and tokens never reach responses or logs.
- **Sanitized diagnostics.** When an Orchestration retrieval tool fails, the run reports
  only `"<tool>: <category>"`. The tool name is fixed. The category comes from the
  exception type and an allowlist: a LIVE provider category such as `timeout` or
  `auth_failed`, then `citation_error`, otherwise `unknown`. Exception messages, which
  can carry provider or model text, are never read. Diagnostic state is isolated per
  run (`ContextVar`), so concurrent or reused runs cannot see each other's failures.

### Authorization, revocation and limits

- Validation requires explicit execution consent **and** provider-cost acknowledgement,
  checked by the API schema and again by the service before any provider call. It runs a
  minimal paid probe: 1 embedding, 1 search and 1 chat completion.
- A successful validation returns a session handle and an authorization token, both
  signed with a random process-local key. The token is bound to:
  - the server-generated session;
  - the session's current generation and a random nonce;
  - its issue and expiry times;
  - every connection field, keys included, through an unambiguous length-prefixed
    encoding.

  The token contains no keys, and it is checked in constant time.
- The server keeps only bounded, credential-free metadata per session: generation,
  nonce, timestamps and operation times. It holds at most 1,000 sessions. When full it
  refuses new sessions (fail closed) and never evicts an active one.
- Clear Credentials, End LIVE Session and leaving LIVE request revocation. Expired
  grants fail admission. Connection-form edits are drafts until submission. Submitting
  a replacement invalidates the prior grant even if the new form lacks consent or
  required fields. An in-progress validation cannot issue a grant after revocation or
  supersession.
- `POST /api/v1/live/revoke` takes the signed handle alone and makes no provider call.
  Its dedicated budget allows 60 attempts per process per 60 seconds and its request
  body is capped at 512 bytes. It remains available when ordinary or LIVE budgets
  are exhausted. If revocation cannot be confirmed, the UI clears its local keys,
  reports the failure, and the old authorization remains subject to server expiry.
- Revocation prevents subsequent admission. A previously admitted operation can still
  finish or time out, and a provider can charge for a request it already received.
- Lifetimes: authorization 30 minutes, idle 15 minutes, session 60 minutes.
- Budgets: 20 operations per session per rolling hour, enforced by the server and **not**
  reset by revalidation; 30 operations per rolling minute and 2 concurrent per API process.
  In the public demo the UI also applies per-caller LIVE limits (below).
  Validation and failed admitted operations count. A new browser session gets a new
  session budget; the process-wide limits still apply. These limits are not a monetary
  cap.
- LIVE never takes the OFFLINE service lock or uses its own operation budget to limit
  OFFLINE. Both modes still share process, host and ordinary HTTP capacity. There is
  no fallback between OFFLINE and LIVE or to owner credentials.

### Per-caller limits

In the public demo the Streamlit server applies these limits to each caller network,
across all of that network's browser sessions:

- 40 actions per 60 seconds;
- 10 LIVE operations (Validate or a LIVE run) per 60 seconds;
- 60 LIVE operations per hour;
- one LIVE call in flight at a time.

All earlier limits stay in force. A caller rejection prevents the requested operation
from reaching the backend or provider and shows a fixed message. An admitted LIVE
operation spends its rate budget even if the operation subsequently fails. A busy
caller spends the public action allowance for the submission, while the LIVE rate
budget counts only operations admitted into the in-flight slot.

- **Identity.** Azure Container Apps ingress appends the address it observed to
  `X-Forwarded-For`. Microsoft documents that only the rightmost value comes from the
  platform; earlier values are client-controlled. Only that rightmost entry is used.
  - IPv6 is grouped by /64.
  - A missing, malformed, loopback, unspecified or multicast value falls into one
    shared bucket.
  - Neither a new session ID nor a forged header mints a new budget.
  - Streamlit's `ip_address` and the API's peer address (the Streamlit container) are
    never used.
- **Trust assumption.** This relies on documented ingress behavior and on no proxy in
  front of ingress. On the hosted app, forged and prefixed headers were shown to be
  ignored (Step 54), repeated forwarding fields consume the owner's own budget
  (Step 56.0.2), and two networks get separate budgets (Step 56). A CDN or Front Door in
  front of ingress would still invalidate the assumption.
- **State.** Callers are stored as truncated HMAC-SHA-256 digests under random
  process-local keys. The public-action and LIVE throttles each track up to 2,048
  caller records. At capacity, each throttle reclaims expired records and refuses
  new callers when there is no space. Records with LIVE calls in flight stay until
  release. State is process-local and resets on restart.
- **Limits of the control.** It is an address-based fairness control, not
  authentication. Visitors behind one NAT or carrier-grade NAT share a budget, and a
  distributed client is bounded only by the process-wide limits. The LIVE limits count
  submissions in the UI, so a submission that the API later refuses still counts.

### Grounding, citation integrity and untrusted model output

The model and the retrieved documents are both untrusted.

- The system prompt tells the model to treat sources as data. The application has no
  injection detector or content filter of its own. Prompt injection remains a risk.
- Ask and Agent resolve `[n]` markers in substantive answers against the numbered
  sources. A missing or unknown marker causes a `CitationError` and the substantive
  answer is withheld. The explicit no-answer result can be uncited.
- Orchestration adds a deterministic verification role, which checks structure and
  extracts text but does not test semantic entailment. It releases an answer only when:
  - each statement matches a complete sentence in the cited chunk after limited
    normalization of whitespace, initial capitalization and terminal punctuation;
  - each sentence carries one distinct marker identifying a distinct chunk;
  - each cited chunk ID, source and chunk index matches the first-search evidence.

  Otherwise the answer is withheld, or the run reports `retrieval_failed`.
- The Orchestration answer tool gives the model stricter instructions that state the
  verifier's contract: verbatim sentences, one marker each, no wrappers or trailing
  text. Ask and Agent keep the shared prompt. Citation parsing and grounding acceptance
  are unchanged.
- Markers are renumbered for display without losing chunk identity: a source printed
  as `[2]` in the prompt can appear as `[1]` in the final answer.
- Model compliance is not guaranteed. A non-compliant answer is withheld (fail closed).
  It is never repaired, retried or replaced by a fallback.

### LIVE residual risks

1. Keys live in server memory for the session's lifetime and in API memory for each
   request. A host compromise or memory dump could expose them, and zeroization is not
   guaranteed.
2. A signed handle is a bearer capability held by the Streamlit server-side session.
   The internal API binds grants to the handle and the exact connection. It has no
   independent browser or human identity. A caller with a genuine handle can revoke
   its grant. Protect the internal API and keep grants and handles out of logs.
3. The app cannot detect whether a supplied Search key is an admin key. It stays
   read-only either way, but users should supply a query key.
4. Private-endpoint, sovereign-cloud and keyless (Entra ID) Azure access are unsupported.
5. Streamlit's frontend may offer a password manager save prompt despite
   `autocomplete=new-password`.
6. Real Azure verification of the BYOK path covers one index and one pair of
   deployments. Validate, Ask, Agent and Orchestration passed locally (Steps 41 and
   47) and on the hosted owner-restricted revision `0000004` (Step 54, accepted in
   Step 55), with human-only credential entry, clearing and explicit server-side
   revocation. Other provider scenarios are covered only by the simulator. Token usage
   and billed cost were not measured.

## Verification

Automated: `tests/test_public_demo_security.py` covers the mode lock, the
misconfiguration paths, the document refusal, no network access, the rate limit, no
secret disclosure, the route inventory, UI labelling, the hardened Streamlit and
Dockerfile settings, and the deployment spec's shape. The accepted C06 tests
(`tests/test_api.py`, `tests/test_service.py`, `tests/test_streamlit_app.py`,
`tests/test_deployment.py`) continue to cover body limits, error sanitization and plain
text rendering. `tests/test_byok.py` and the LIVE tests in `tests/test_streamlit_app.py`
cover the BYOK controls above against a socket-level Azure simulator. This includes the
watchdog EOF and deadline-abort regressions and citation renumbering with chunk identity.
They are simulated integration evidence, not real Azure execution. On the LIVE-01
candidate (Step 46.2): Ruff PASS, focused 286 passed, full 730 passed. On the deployed
release `e46974d` (Step 54): Ruff PASS, full 766 passed, targeted 292 passed. On the C07
candidate, the Step 62 Builder recorded 772 passed with none failed, and the Step 62.1
independent review reproduced 439 core tests passing, five deployment tests passing and
one environmental failure.

Actual local Azure LIVE (human-entered credentials): Validate, Ask, Agent and
Orchestration accepted, 4 of 4. Details are in PROJECT_STATUS.md.

Hosted: Step 32 verified the earlier D1 build under owner-restricted ingress. The
dual-mode release passed hosted OFFLINE and LIVE checks, second-network denial, and the
per-caller and forwarding-header checks while restricted (Steps 54 to 56.1). Public
activation through Step 6 was authorized separately and performed in Step 60. All
contract conditions passed, the only change was removing the owner-only rule, and
the human accepted the public demo from an independent network.

The C07 presentation release (branding and theme only) leaves every control in this
document unchanged. The no-HTML, no-script UI invariant and the hardened Streamlit
settings still apply.

**What Step 64 verified on revision `0000006`, versus what is inherited.**

- *Verified in Step 64:* the image holds 23 runtime files, each byte-equal to the
  committed blobs, and runs as uid `10001`. The image is in a private GHCR package
  (anonymous access refused). The owner-restricted phase returned HTTP 403 from a
  cellular network. Step 6 passed all guards, and the only public-exposure change was
  removing the `owner-preflight` rule. After activation: HTTPS health, HTTP 301 to
  HTTPS, no FastAPI route, port 8000 unreachable, no `AZURE_*` or secret-backed
  environment variables, no managed identity, a credential-free OFFLINE cited answer,
  and the LIVE panel offered with masked inputs, both consents unticked and status "Not
  validated". The human accepted the public demo from an independent cellular network.
  For the new digest, Step 64 recorded the human's digest acceptance (condition 11)
  after the byte-level image verification and before any Azure change. The candidate
  itself had independent acceptance in Step 62.1.
- *Inherited, not re-executed:* hosted LIVE Validate, Ask, Agent and Orchestration,
  credential clearing and server-side revocation, per-caller throttling and
  forwarding-header behavior were verified in Step 54 (accepted in Steps 55, 56, 56.0.2
  and 56.1). C07 left the runtime AI and security code unchanged. No new paid LIVE test
  was run in Step 64 or Step 65, and **public LIVE is available without any claim of a
  new paid run**. The responsive-layout matrix, abuse-control, forged-header and full
  regression tests were also not repeated. The monitoring and containment guidance in
  DEPLOYMENT.md ("Budget-alert monitoring and containment") continues to apply.
