# Reliability Before/After Record

Only measured values and clearly marked user observations are recorded here. The comparison does not use synthetic ground-truth answers.

## Starting reports

| Mode | Reported before this audit | Status of the report |
|---|---|---|
| E-CARGO | User reported that "What is E-CARGO?" produced an answer. | Not reproduced or verified as evidence-grounded; no distinct E-CARGO mode exists in the current source. |
| Literature | User reported `Insufficient`. | Not reproduced in the bounded diagnostic; it timed out during Qwen generation after evidence selection. |
| Research Agent | User reported citation rejection. | Not reproduced; the bounded diagnostic timed out during the first planning call before tool retrieval or citation handling. |

## Bounded baseline diagnostics before local fixes

| Check | Measured result | Interpretation |
|---|---|---|
| Literature, "What is E-CARGO?" | Retrieval: 5; selected: 2; selected cosine scores: 0.5516 and 0.4755; Qwen: hard timeout at 25 seconds; final status: `provider_error`; valid/invalid citations: 0/0 because no output was parsed. | Dense top-k relevance is weak by simple private text-feature checks; the timeout prevented attribution of the earlier `Insufficient` result to generation or citation handling. |
| Research Agent, "What is E-CARGO?" | First provider/planning call timed out at 12 seconds; tool calls: 0; evidence: 0; citation generation/validation: not reached. | Does not reproduce the earlier invalid citation. |
| Dense retrieval, "What is E-CARGO?" | Top 5 all lacked literal E-CARGO/domain-definition cues by a count-only text check. Similarities: 0.5516, 0.4755, 0.4213, 0.4144, 0.3906. | Scores are ranking signals, not confidence. Three candidates fell below the unchanged 0.45 selector threshold. |
| Corpus mention check | 163 chunks across 19 papers contained the exact E-CARGO term. | The top-five miss does not mean the corpus has no relevant material. This count is not a relevance label. |

The 32-question Phase 3 benchmark remains separate. It has 28 automatically proposed supported-source cases, four unsupported/false-premise proposals, zero human-verified labels, and no validated quality metric. Its strongest hybrid phrase candidate has proxy Chunk Recall@3/MRR@5/nDCG@5 of 0.500/0.430/0.492 versus dense 0.143/0.077/0.119, with measured median retrieval latency 285.7 ms versus 21.8 ms. Those labels are not sufficient to switch production retrieval.

## Changes and after evidence

| Change | Before | After verification | Scope |
|---|---|---|---|
| Agent citation prompt contract | Prompt example advertised citation objects incompatible with the implemented `citation_refs` schema. | Prompt and schema now agree. Regression tests assert the chunk-ID enum matches current candidates; out-of-scope references are rejected. | Local source only; not deployed. |
| Uncited Agent answer handling | No citations and invalid citations could share a generic message. | No-citation answer is rejected with a distinct reason; invalid citation count/strict validator are unchanged. | Verified by deterministic regression test. |
| Agent total execution budget | Agent checked total elapsed time between steps but gave each model call the full provider timeout. | Each model step now receives the remaining Agent budget, capped by provider timeout. | Verified by deterministic timeout-propagation tests; no live latency improvement claimed. |
| Output generation bound | Grounded RAG and Agent requests did not set Ollama `num_predict`. | Added configurable `OLLAMA_MAX_OUTPUT_TOKENS` (default 1,024; allowed 32..4,096), passed to both request types. | Verified by request-payload and configuration tests; answer quality impact is unmeasured. |
| Retrieval ranking | Dense pgvector top-k only. | No production retrieval change. Domain-specific dense query variations changed ranking but did not retrieve the proposed definition chunk in top ten. | Relevance gap remains open; hybrid strategy stays evaluation-only pending reviewed labels. |

## Current test and live status

- Candidate matrix validation: 63 cases across ten categories; 52 development and 11 provisional held-out; 0 human-verified. Nine answer-relevance/topic-drift cases are development candidates. The split is not a validated quality holdout because source/evidence overlap has not been reviewed.
- Reliability runner tests: 5 passed after adding relevance-case and safe provider-error classification checks.
- Backend plus Phase 3 regression suite: 138 passed in a disposable test container based on the existing Python 3.12 API image with `RAG_PROVIDER=mock`; no live inference was part of this test command.
- Ruff: check passed for changed Python files; formatting check passed for the runner and its tests. `git diff --check` and Compose validation are recorded in the latest `PROJECT_STATE.md` entry.

### Bounded post-change Qwen sample

Three serial requests were run after the Agent execution-budget and Ollama output-token changes, each with a 30-second per-request limit and `num_predict=256`. No request completed with an answer. A fourth planned job was not run because the explicit request cap was reached. No retries were made.

| Mode / case | Elapsed | Retrieved / selected | Provider outcome | Citation validation |
|---|---:|---:|---|---|
| Literature, “What is Group Role Assignment?” | 7,701.82 ms | 5 / 2 | `ProviderOutputError`; candidates 3–5 were excluded as `evidence_character_budget_exhausted`; the sanitized report from this run did not retain a safe provider reason code. | Not reached; 0 citations accepted/rejected. |
| Research Agent, same query | 3,609.62 ms | 0 tool calls / 0 evidence | `ProviderOutputError` during initial planning; reason code not captured in this run. | Not reached. |
| Literature, “What is Group Multi-Role Assignment?” | 3,840.71 ms | 5 / 2 | `ProviderOutputError`; safe reason code not captured in this run. | Not reached; 0 citations accepted/rejected. |

This sample changes the observed failure from the earlier hard timeouts to provider-output rejection in these three runs, but it does not establish the exact malformed-output cause or demonstrate a reliability improvement. It also does not verify answer quality or semantic citation support. The runner now maps known controlled provider messages to safe reason codes for future bounded runs, but no additional inference was made to capture one.

## 2026-12-02 follow-up: Agent answer boundaries and bibliography

| Change | Before | After deterministic verification | Scope |
|---|---|---|---|
| Agent message structure | `/api/generate` received one flattened prompt containing the question and serialized `tool_results` JSON. No message roles existed. | `/api/chat` receives a `system` contract, a `user` message preserving the exact original question, and paired `assistant` tool-call / `tool` result messages. Tool payloads are transformed into allowlisted navigation metadata and passage blocks. | Local code only; no live Qwen check. Ollama's documented chat endpoint accepts role-tagged messages and structured-output schemas. |
| Final-answer source identifiers | Model saw raw database chunk IDs in candidate lists. | Model cites request-local `E1` aliases; backend maps aliases only to passage records shown in tool messages and runs the existing strict provenance validator. Two-source fixture test confirms only the selected source is cited. | Structural mapping verified; claim support remains unmeasured. |
| Original question and follow-up | A contextual follow-up could replace the original question with the router's retrieval rewrite. | Exact original question stays in the user role; retrieval context is separately marked as untrusted, search-only context. | Verified through deterministic Agent orchestration test. |
| Internal-state narration | Any non-empty answer string could pass parsing if citations were structurally valid. | Common descriptions of tool payloads, candidate references, and internal IDs are rejected before the API response. Regression tests cover the owner-reported JSON and citation-list failure patterns. | Narrow guard only; it is not a semantic relevance classifier. |
| Bibliography scope | Existing 1,012 chunks are unlinked to `paper_sections`; bibliography records may be retrieved as ordinary evidence. | New ingestion records high-confidence sections; default retrieval excludes only confirmed bibliography sections and preserves unlinked legacy chunks as `UNKNOWN`. Explicit bibliography queries include those sections. | Verified with synthetic PDF/SQL fixtures; existing corpus remains unchanged and unclassified. |

These local tests do not reproduce either owner-reported answer. No live generation or post-change answer quality is claimed. The read-only corpus estimate and alignment caveats are in [`BIBLIOGRAPHY_AUDIT.md`](BIBLIOGRAPHY_AUDIT.md); the full prompt and leakage analysis is in [`ANSWER_RELEVANCE.md`](ANSWER_RELEVANCE.md).
