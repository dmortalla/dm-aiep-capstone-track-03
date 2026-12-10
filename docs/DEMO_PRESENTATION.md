# Demo presentation and live demonstration script

The course deliverable **Demo presentation** has two parts:

1. **[DEMO_PRESENTATION.pptx](DEMO_PRESENTATION.pptx)**: a 12-slide PowerPoint deck with
   speaker notes. Each slide's notes contain its talking points.
2. **This document**: the slide-by-slide outline and the timed live demonstration
   script for the public application.

No video recording is part of this deliverable.

| Item | Value |
|---|---|
| Talk length | About 18 minutes: 11 minutes of slides and a 7-minute live demo, plus questions |
| Public application | <https://ca-taie-m11-t3-demo.livelysmoke-66bd643b.centralus.azurecontainerapps.io> |
| Credentials needed | None for the demo. LIVE BYOK is shown without entering keys. |
| Cost to the presenter | None. The OFFLINE Demo makes no paid call. |

The public application runs the branded C07 release as established by Step 64: commit
`672daed`, image `15705b5d...9368`, revision `ca-taie-m11-t3-demo--0000006`. The live
demo therefore shows the same integrated branding as the deck. Prefer the credential-free
OFFLINE Demo for routine presentations. LIVE BYOK is described and its consent gate is
shown without entering keys, so no provider call is needed.

**Deck note (slide 10).** `DEMO_PRESENTATION.pptx` is the human-accepted deck and is not
modified here. Its slide 10 box "PUBLIC RELEASE (STEP 60)" lists commit `e46974d`, image
`3b5c71e1...` and revision `0000004`, and states that the branded candidate "is not
deployed yet". Its speaker notes for slide 10 call the branded version a "pending
candidate". Those statements predate the Step 64 release. When presenting slide 10, say
aloud that the current public release is commit `672daed`, image `15705b5d...`, revision
`0000006`, and that the earlier release is the rollback baseline. The required deck
correction is cosmetic and is **not** a release blocker. Changing the deck needs separate
authorization.

## Slide outline

| # | Slide | Message |
|---|---|---|
| 1 | Title | Agentic Knowledge Intelligence System: AI Search Using Retrieval Augmented Generation on Microsoft Azure |
| 2 | The problem | Enterprise answers must be checkable. A model alone can paraphrase, invent or cite the wrong document. |
| 3 | What was built | One platform covering the seven Module 11 topics, live on Azure |
| 4 | Architecture | Streamlit UI to FastAPI to service layer to RAG, agent, orchestration, evaluation and MCP |
| 5 | Grounded RAG | Retrieval with bounded top_k, numbered citations resolved to chunks, an explicit non-answer when there is no evidence |
| 6 | Agent and orchestration | Bounded tool agent plus a retrieval role and a deterministic verifier that withholds unverified answers |
| 7 | Dual-mode execution | Credential-free OFFLINE by default; LIVE only with the visitor's own Azure keys and consent |
| 8 | Security and governance | Limits, BYOK custody, HTTPS-only ingress, a 12-condition activation contract and human authorization gates |
| 9 | Evaluation results | 10 cases: 8 pass, 2 documented known limitations, 0 errors; LIVE 4 of 4 locally and hosted |
| 10 | Deployment | Private GHCR image by digest, Azure Container Apps at 0 to 1 replicas, guarded runbook, kill switch |
| 11 | Production readiness | What is met, what is partial, what is not met |
| 12 | Live demo and close | The live walkthrough, then lessons and next steps |

## Live demonstration script (7 minutes)

Before the talk: open the public URL about two minutes early. The app scales to zero
when idle, and a cold start takes about one minute. Close the tab after the talk,
because an open tab keeps a replica running.

| Time | Action | Say / point out |
|---|---|---|
| 0:00 | Open the public URL. | "Anyone can open this without signing in. It starts in the Offline Demo." Point to the branded header, the **Public demo** notice and the **Offline deterministic evidence** badge, and, at the bottom, the footer with the author's GitHub, LinkedIn and Portfolio links. |
| 0:40 | **Knowledge**: show the three approved samples (refund policy, security handbook, onboarding guide). | "The public demo is limited to approved samples. The server refuses uploaded documents." |
| 1:20 | **Ask**: keep the default question, "How many days do customers have to request a refund?", and click **Run**. | Answer: "Customers may request a full refund within 30 days of purchase. [1]". Point to **Grounded in cited sources** and the citation table (`refund_policy.md`, chunk 0). |
| 2:20 | **Agent**: click **Run**. | Stop reason `final_answer`, 1 tool call, and the step trace. "Tools come from an allowlist, and the step budget is bounded." |
| 3:10 | **Orchestration**: click **Run**. | Outcome `verified_answer`, verification `supported`, and the role table (retrieval, then verification). "If any cited sentence fails the check, the answer is withheld." |
| 4:10 | **Evaluation**. | 10 cases, 8 passed, 2 known limitations, 0 errors. Read out the two known failures: "We report failures; we don't hide them." |
| 5:10 | Execution mode: select **LIVE Azure AI**. Do not type any key. | Read the disclosure: the visitor's keys, the visitor's bill, temporary custody, revocation. Both consent boxes start unticked and the status is **Not validated**. Say that hosted LIVE was demonstrated with the owner's own resources in Step 54 and is not repeated in the talk. |
| 6:00 | Click **Validate Connection** with empty fields. | The app shows **Consent required**: "No Azure call was made." "LIVE needs explicit consent, and the visitor pays for it. This deployment holds no owner AI keys." |
| 6:30 | Click **End LIVE Session**. | The app returns to OFFLINE and reports that local credentials were cleared. |
| 7:00 | Close. | Hand back to slide 12. |

### If something goes wrong

| Symptom | Response |
|---|---|
| The page takes about a minute to load | Expected cold start after scale-to-zero. Talk through slide 4 while it loads. |
| "Too many requests" | The per-caller limit (40 actions per minute) applies. Wait a minute, or continue with the slides. |
| The site is unreachable | Present slides 5 to 9, which carry the same results, and point to [EVALUATION_REPORT.md](EVALUATION_REPORT.md). |

### Claims to keep accurate when presenting

- The Offline Demo is deterministic and extractive. It is **not** a language model.
- LIVE results come from human-run sessions on one index with `text-embedding-3-small`
  and `gpt-4.1-nano` (Steps 41, 47 and 54). Token usage and billed cost were not measured.
- The "multi-agent" orchestration is a retrieval role followed by a deterministic,
  non-LLM verifier role. Both roles' plans are deterministic in the app. A language
  model is involved only in LIVE mode, where it generates the cited answer text.
- Observability is limited to evaluation traces and the agent step trace. There is no
  runtime telemetry export.
- The MCP server is a local stdio server. It is not part of the hosted deployment.
- The repository and the GHCR package are private. The deployment is a cost-bounded
  public demonstration with at most one replica, not an enterprise production service.
- The evaluation reports 10 cases with 8 passed, 2 failed (documented known limitations)
  and 0 errors. Do not describe answer accuracy as perfect.
- Hosted LIVE results are Step 54 evidence. They were not re-executed on the branded
  revision, which changed presentation only.

## Answers to likely questions

| Question | Answer |
|---|---|
| Why not let anyone use your Azure OpenAI? | Anonymous visitors would spend the owner's money. LIVE is visitor-funded BYOK only. |
| How is an answer verified? | Every sentence of an Orchestration answer must match its cited chunk verbatim, and the chunk must come from the first search's evidence. |
| What fails? | Paraphrases are withheld (conservative), and one abbreviation pattern slips through (c04-09). Both are documented. |
| What would make this enterprise-ready? | Entra ID and managed identity, a secret store, runtime telemetry, IaC with CI/CD, and more than one replica. See [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md). |
