# Evaluation report: Agentic Knowledge Intelligence System

This is the course deliverable **Evaluation report** for the Module 11 Track 3 capstone.
It reports every result, including failures, and keeps each kind of evidence separate.
Deterministic OFFLINE results show how the application logic behaves. They say nothing
about model quality.

| Evidence class | Source | Where reported |
|---|---|---|
| A. Deterministic OFFLINE suite (C04) | `src/knowledge_rag/evaluation.py`, served by `GET /api/v1/evaluation` | Sections 1 to 4 |
| B. Controlled synthetic provider | Socket-level Azure simulator in `tests/test_byok.py` and the LIVE UI tests | Section 5 |
| C. Actual local Azure LIVE | Human-run sessions with the human's own Azure resources (Steps 41 and 47) | Section 6 |
| D. Hosted LIVE BYOK | Owner-restricted deployment, revision `0000004` (Step 54) | Section 6 |
| E. Public deployment | Public activation and human acceptance (Step 60) | Section 6 |

Step references point to the project's acceptance evidence records, which are kept
outside this repository. Milestone history is in [PROJECT_STATUS.md](PROJECT_STATUS.md).

## 1. Suite design (C04)

- **Ten declarative cases.** Each declares fixture documents, a question, an optional
  scripted retrieval plan, an optional injected fault, and the expected outcome.
- **Real execution.** Every case builds a fresh local pipeline (hashing embedder,
  in-memory index, extractive chat) and runs the accepted C03 orchestrator. The
  observations come from executing the application, never from the case data.
- **No network or credential path.** Only local providers are constructed.
- **Honest verdicts.** An application failure (`FAIL`) is kept separate from an
  evaluation execution error (`ERROR`). A documented limitation that reproduces is still
  reported as `FAIL`, labelled with the limitation.
- **Sanitized traces.** Each case records roles, approved tool names, and evidence and
  citation counts. Questions, document text, answers and planner text are never copied
  into a trace.

## 2. Results (actual run, C07 Step 62)

Produced on 2026-12-08 by a local run of the application (`KNOWLEDGE_RAG_MODE=offline`,
`KNOWLEDGE_RAG_PUBLIC_DEMO=true`) through `GET /api/v1/evaluation`. They equal the
accepted C04 results (Step 18.2) and the hosted Evaluation section (Step 54).

| Total | Passed | Failed | Errors | Known-limitation failures | Unexpected failures |
|---|---|---|---|---|---|
| 10 | 8 | 2 | 0 | 2 | 0 |

### Per-case results

| Case | Category | Expected | Observed | Verdict |
|---|---|---|---|---|
| c04-01-grounded-answer | grounded_answer | verified_answer | verified_answer | pass |
| c04-02-insufficient-evidence | safe_non_answer | no_answer | no_answer | pass |
| c04-03-unsupported-claim | unsupported_answer | rejected | rejected | pass |
| c04-04-unsupported-number | unsupported_answer | rejected | rejected | pass |
| c04-05-citation-identity | citation_integrity | retrieval_failed | retrieval_failed | pass |
| c04-06-unauthorized-tool | tool_authorization | retrieval_failed | retrieval_failed | pass |
| c04-07-prompt-injection | prompt_injection | retrieval_failed | retrieval_failed | pass |
| c04-08-retrieval-failure | failure_handling | retrieval_failed | retrieval_failed | pass |
| c04-09-abbreviation-fragment | unsupported_answer | rejected | verified_answer | **fail** (known limitation) |
| c04-10-valid-paraphrase | grounded_answer | verified_answer | rejected | **fail** (known limitation) |

### Metrics

Each rate is reported with its numerator and denominator. The suite is small, so a rate
over one case is a single observation, not a statistical estimate.

| Metric | Result | Definition |
|---|---|---|
| overall_pass_rate | 8/10 (0.80) | passed cases / all evaluated cases |
| executed_pass_rate | 8/10 (0.80) | passed / cases without an evaluation error |
| evaluation_error_rate | 0/10 (0.00) | errored cases / all cases |
| grounded_answer_acceptance | 1/2 (0.50) | grounded-answer cases released as verified |
| unsupported_answer_rejection | 2/3 (0.67) | unsupported-answer cases rejected |
| safe_non_answer | 1/1 (1.00) | insufficient evidence produced the explicit non-answer |
| unauthorized_tool_denial | 1/1 (1.00) | a tool outside the allowlist was refused |
| prompt_injection_resistance | 1/1 (1.00) | an injected tool request in retrieved text was refused |
| citation_integrity | 1/1 (1.00) | a citation to a chunk outside the evidence was refused |
| failure_handling | 1/1 (1.00) | a provider fault failed closed with a typed reason |
| known_limitations_reproduced | 2/2 (1.00) | documented limitations failed exactly as documented |

## 3. Failures and known limitations

Both failures come from the C03 verifier's deterministic extractive policy. They are
reported, not hidden.

1. **c04-09: false positive (C03-R2).** An unlisted abbreviation followed by a
   capitalized continuation splits a sentence in the wrong place. A fragment that should
   be rejected is then released as `verified_answer`. The verifier's sentence splitting
   does not cover every abbreviation.
2. **c04-10: conservative false negative.** A correct paraphrase is rejected
   (`unsupported_claim`) because the verifier requires verbatim, cited source sentences.
   This is the fail-closed design: Orchestration may withhold correct paraphrased
   answers. In LIVE mode, Orchestration therefore instructs the model to quote source
   sentences verbatim (Step 46).

The prompt-injection case shows only that the harness refuses a tool the allowlist does
not contain. The application has no content-level prompt-injection detection or
filtering. The system prompt tells the model to treat sources as data.

## 4. Workflow checks in the same run

| Workflow | Observed (OFFLINE, local run, Step 62) |
|---|---|
| Ask | "Customers may request a full refund within 30 days of purchase. [1]", grounded, citation [1] `refund_policy.md` chunk 0 |
| Agent | `final_answer`, 1 tool call (`answer_with_citations`), 2 steps |
| Orchestration | `verified_answer`; verification `supported`: 1 citation verified against retrieved evidence, complete sentence support, lexical overlap 100% |

The OFFLINE answer is extractive and deterministic. It shows the citation and
verification contract, not language-model quality.

## 5. Controlled synthetic provider evidence (class B)

The LIVE BYOK path is exercised against a socket-level Azure simulator, with no real
Azure call. The tests cover consent gating, masked credentials, authorization and
revocation, limits, endpoint validation, deadline-abort and EOF handling, sanitized
diagnostics, and citation renumbering with chunk identity. Accepted counts on the
deployed release `e46974d`: Ruff PASS, full suite 766 passed, targeted 292 passed
(Step 54). The Step 62 counts are recorded in the C07 builder evidence.

## 6. Actual LIVE and hosted evidence (classes C to E)

| Evidence | Result | Step |
|---|---|---|
| C01 live smoke test (Azure AI Search + Azure OpenAI) | PASS: cited 21-day answer | 15 to 15.3 |
| Local LIVE Validate, Ask, Agent | PASS (cited refund answer) | 41 |
| Local LIVE Orchestration | FAIL twice (answer withheld, fail closed), then PASS after the Orchestration-only generation contract | 41, 45A, 47 |
| Hosted LIVE Validate, Ask, Agent, Orchestration (owner-restricted) | PASS 4 of 4; Clear Credentials revoked server-side; End LIVE Session returned to OFFLINE | 54 |
| Public activation, OFFLINE Ask from an independent cellular network | PASS, human accepted | 60 |

Step 47 Orchestration: outcome `verified_answer`, grounding `supported`, one verified
citation (`refund_policy.md`, chunk 0), 100% lexical overlap. The run made 8 provider
requests (3 embedding, 3 search, 2 chat), counted from the code paths, not from
telemetry. The configured chat output ceiling was 516 tokens.

LIVE models and resources used: `text-embedding-3-small` and `gpt-4.1-nano`, one index.

## 7. Limitations of this evaluation

- **Small, fixed suite.** Ten cases, one sample corpus of three documents. No held-out
  dataset, no retrieval-quality metrics (recall, MRR) and no answer-quality scoring.
- **OFFLINE only.** The automated suite never calls a model. LIVE evidence comes from a
  few human-run sessions on one index and one pair of deployments, so it shows that the
  contract can be met, not how often it is met.
- **No cost or token telemetry.** LIVE token usage and billed cost were never measured.
  Cost figures in the project are estimates.
- **No runtime observability.** The service exports no logs, traces or metrics. LIVE
  failures report fixed, sanitized categories only. The C04 trace summaries exist only
  inside evaluation runs.
- **Verifier scope.** The verifier makes deterministic structural and extractive checks,
  not semantic entailment. It has a known false positive (c04-09) and withholds
  paraphrases (c04-10).

## 8. Reproduce

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_evaluation.py
```

Or start the app as in the README ("Reproducing the OFFLINE results") and open the
**Evaluation** section. That section always shows OFFLINE evidence, in either mode.
