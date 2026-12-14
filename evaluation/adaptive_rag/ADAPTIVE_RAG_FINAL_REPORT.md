# Adaptive RAG Optimization Mission — Final Report

**Date:** 2026-12-10
**Scope completed:** local diagnosis, targeted query-routing fix, isolated regression tests, bounded local Qwen checks, read-only book/corpus audit, and evaluation-only neighbor-context probe.
**Overall status:** partial success within verified local scope; scientific answer quality is not established.

## A. Executive summary

The reported Research Agent failure for “What are the drawbacks of RBC?” was reproduced locally. At baseline it entered a restrictive direct-definition path and returned a fixed insufficiency response before Qwen generation. A generic deterministic task/aspect parser now routes the query as critical analysis. A post-fix local Qwen request answered with five selected evidence items and one structurally valid citation. This resolves the observed route/gate defect for that tested request, not the broader relevance question.

The previous “goal of RBC” citation failure was not reproduced; baseline and post-fix bounded requests answered with structurally accepted citations. Its historical cause remains unknown. The phrasing “What is an example of role collaboration?” remains an observed failure and is not claimed fixed.

The Zhu book has complete physical-page chunk coverage and one embedding per chunk in the current database snapshot. This does not prove formula, reading-order, definition, or citation fidelity. The stored bibliography section starts at physical PDF page 365; the owner's reference to printed page 341 cannot be mapped because printed labels are absent. No academic records or vectors changed.

## B. Query understanding

**Implemented:** transparent deterministic task/aspect parsing with original-question preservation, target/aspect/source/language/complexity fields, conservative direct-definition recognition, and general-retrieval fallback. No concept-specific answer rules, semantic classifier, LLM classifier, or calibrated confidence were added.

**Verified locally:** the drawbacks route defect was fixed and tested. Goal query answered but had no reproducible baseline failure. “An example of role collaboration” remains unresolved. See [query understanding report](QUERY_UNDERSTANDING_REPORT.md).

## C. Book coverage

Read-only audit: 389 physical pages; chunks represented on all 389; 675 book chunks and 675 embeddings; no chunk missing an embedding. Median unique-word overlap was 1.00; no text-bearing page was below the 0.50 heuristic threshold. A matching PDF/database SHA-256 and unchanged corpus fingerprint support data preservation.

These are extraction-coverage proxies. No manual visual review of a stratified PDF sample or gold definition trace was completed. Bibliography is 40 chunks / 40 vectors across physical pages 365–389; printed page 341 remains unverified. See [book coverage audit](../corpus/BOOK_DEFINITION_COVERAGE_AUDIT.md).

## D. Hierarchical retrieval

An evaluation-only same-section ±1 chunk probe found 45 unique available neighbors for the seven-case sample. Expanding all eligible neighbors increased aggregate context from 39,653 to 129,275 characters; largest per-case context grew from 7,628 to 37,643 characters. No Qwen comparison was run on expanded context. This identifies context-inflation risk and does not show a relevance improvement. No hierarchy expansion is integrated. See [hierarchical report](../retrieval/HIERARCHICAL_RETRIEVAL_REPORT.md).

## E. Definition index

No academic definition index was implemented or integrated. The report proposes a provenance-preserving `UNVERIFIED` sidecar candidate design and human-review evaluation criteria. Automatic cue pages are not a definition inventory. See [definition index design](../retrieval/DEFINITION_INDEX_DESIGN_AND_EVALUATION.md).

## F. Adaptive retrieval

General dense pgvector retrieval remains the baseline. Existing direct-definition dense + lexical RRF remains specialized. A single bounded dense fallback was added only when direct-definition retrieval lacks target-bearing evidence and budget allows. Historical hybrid retrieval numbers are unreviewed lexical proxies and are not grounds to promote hybrid ranking. See [reranking comparison](../retrieval/ADAPTIVE_RERANKING_COMPARISON.md).

## G. Evidence sufficiency

The direct-definition evidence gate remains active for actual direct definitions. It is no longer applied to the tested drawbacks request. The bounded fallback is limited to one additional search and respects the remaining request budget. It does not fabricate evidence or relax citation checks. Sufficiency for arbitrary task types has not been independently evaluated.

## H. Citation reliability

The post-fix seven-request Research Agent sample produced 16 structural citations and zero invalid citations. This verifies request-scoped provenance handling for those outputs only. It does not establish that each citation semantically supports every answer claim. Human claim-to-source review remains outstanding.

## I. Real Qwen results

Post-fix, seven serial local pipeline requests used Qwen3:4b, a 30-second request limit, and a 512-token cap. All completed within the limit. Six returned `answered`; one returned `insufficient_evidence`. No inference timed out. Latencies were 6.14–13.72 seconds. The five core cases and two affected/support cases are detailed in private diagnostics; aggregate facts are:

| Case | Outcome | Retrieved / selected | Structural citations / invalid | Latency |
|---|---|---:|---:|---:|
| GMRA definition | answered | 4 / 4 | 1 / 0 | 13.72 s |
| RBC drawbacks | answered | 5 / 5 | 1 / 0 | 7.54 s |
| RBC goal | answered | 3 / 3 | 2 / 0 | 8.73 s |
| Why role-based assignment matters | answered | 5 / 5 | 5 / 0 | 7.91 s |
| Unsupported quantum-gravity premise | answered | 5 / 5 | 5 / 0 | 6.73 s |
| Example of role collaboration | insufficient_evidence | 8 / 8 | 0 / 0 | 6.14 s |
| Papers discussing E-CARGO applications | answered | 5 / 5 | 2 / 0 | 7.33 s |

The short answer on the unsupported-premise case and its citations were not semantically reviewed; do not treat `answered` or citation count as correctness. Prompt-role sequences and raw outputs were captured only in ignored local-private artifacts, not copied into this report. These tests executed the local application pipeline, not the protected Worker/Tunnel/browser route.

## J. Benchmark status

- Candidate questions: 30.
- Candidate/mode combinations: 60; all `NOT_RUN` in validation-only execution; zero requests from that run.
- Automatically proposed evidence labels: none promoted as ground truth.
- Human-reviewed evidence: 0 in this mission.
- Verified gold answers: 0.
- Held-out evaluation: none suitable for quality claims.

## K. Before/after evidence

For the targeted drawbacks request: baseline Agent returned an insufficiency response in 5.29 seconds after retrieval, with no model exchange; post-fix returned `answered` in 7.54 seconds, five selected items, one structural citation, zero invalid. This is a changed runtime outcome for one wording, not an accuracy score. Goal-of-RBC was already answered at baseline, so no before/after improvement is established for that historical report. The example-of-role-collaboration query remains an insufficiency outcome.

## L. Runtime and deployment status

- Baseline API image matched the then-current source; stale runtime was not the cause of the reproduced route failure.
- After code changes, only the local `api` Compose service was rebuilt/recreated. Final build ID: `54907cedcfb252a2`, matching workspace source.
- FastAPI `/health` returned HTTP 200. PostgreSQL remained healthy; the cloudflared container was not restarted and remained running.
- No Cloudflare Worker deployment, Access/Tunnel configuration change, hosted API request, or authenticated browser verification was performed.
- No migration, re-ingestion, vector rewrite, database volume deletion, or intentional corpus write occurred.
- The >20-minute owner-reported request remains **NOT VERIFIED — request did not complete within the observation window**; no cause is assigned.

## M. Regression tests

- Ruff on changed source/test files: passed.
- Python `compileall`: passed.
- Focused backend tests (`test_query_understanding.py`, `test_definition_retrieval.py`, `test_agent.py`, `test_rag.py`): **100 passed** using an isolated disposable PostgreSQL test database.
- `git diff --check`: passed. Markdown local-link/fence validation: passed for the seven new reports plus `PROJECT_STATE.md`, `DECISIONS.md`, and `docs/DEVELOPMENT_ROADMAP.md`.
- Full backend suite, frontend suite, and end-to-end hosted tests were not run for this mission.

## N. Remaining limitations

1. Human relevance and semantic citation-support labels are absent.
2. The “example of role collaboration” failure has not been localized between retrieval relevance, evidence sufficiency, and generation quality.
3. Book page coverage does not prove mathematical or definition fidelity; printed page 341 mapping is missing.
4. Two detected section records do not provide a corpus-wide hierarchy; neighbor expansion can inflate context materially.
5. No independent comparison has justified hybrid ranking, a definition index, semantic classification, or an adaptive learned planner.
6. Local pipeline success does not verify the Cloudflare-protected website or Worker-to-FastAPI route.
7. The long-running user-reported request remains unverified with unknown cause.

## O. Recommended next mission

1. Have a domain reviewer label the 30 page candidates and a topic-isolated query/evidence sample, including the remaining role-collaboration example failure.
2. Review the exact cited claims against the private source excerpts and record semantic support without placing confidential passages in public reports.
3. With reviewed labels, compare flat dense retrieval, current definition retrieval, and one budgeted context expansion on a holdout. Only then consider a local code adjustment or hosted deployment.

## Related documentation

- [Baseline](BASELINE_REPORT.md)
- [Query understanding](QUERY_UNDERSTANDING_REPORT.md)
- [Book coverage audit](../corpus/BOOK_DEFINITION_COVERAGE_AUDIT.md)
- [Hierarchical retrieval](../retrieval/HIERARCHICAL_RETRIEVAL_REPORT.md)
- [Definition index design](../retrieval/DEFINITION_INDEX_DESIGN_AND_EVALUATION.md)
- [Adaptive reranking comparison](../retrieval/ADAPTIVE_RERANKING_COMPARISON.md)
- Detailed engineering handoff: [`PROJECT_STATE.md`](../../PROJECT_STATE.md)
