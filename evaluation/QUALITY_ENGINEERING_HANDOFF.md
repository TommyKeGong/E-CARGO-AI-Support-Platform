# E-CARGO Research Copilot — Quality Engineering Handoff

Audit date: 2026-12-03. Repository: `C:\Users\kegon\OneDrive\Desktop\E-CARGO RAG`, branch `main`, starting commit `b7a4ae6`. Local quality/evaluation work only. No deployment, commit, push, Cloudflare change, research download, corpus write, re-ingestion, training, or model-weight download occurred.

## A. Executive Summary

This mission established a reproducible local baseline and reusable evaluation artifacts. Current source and local dependencies are functioning enough to complete one bounded Literature request and one bounded Research Agent request with structurally valid citation provenance. **Semantic correctness, answer relevance, and claim-to-source support were not reviewed**, because answer text was intentionally not retained. Hybrid retrieval remains exploratory. Legacy bibliography filtering is incomplete for the current unlinked corpus. A previous owner-reported request exceeding 20 minutes remains unresolved and must not be assigned an unsupported cause.

## B. Initial Baseline

- FastAPI local `/health`: HTTP 200; liveness only.
- PostgreSQL healthy; pgvector 0.8.7.
- Ollama tags reachable and configured `qwen3:4b` available; RTX 4060 reports 8,188 MiB.
- Corpus: 25 papers, 1,012 chunks, 1,012 pinned 384-dimensional embeddings; zero section rows and zero linked chunks. Read-only before/after fingerprint matched: `43a22186b20384ec732d563bb166add5`.
- Frontend: 20 Node tests, ESLint, and Cloudflare-mode build passed.
- Backend + Phase 3: 143 tests passed in an ephemeral Python 3.12 container with `RAG_PROVIDER=mock`.
- Evaluation runner: 9 standard-library tests passed after harness/schema/export fixes.

## C. Bibliography Verification

New-ingestion classifier and section-link behavior have deterministic local tests. The current legacy corpus has no persisted section links; the SQL intentionally includes unknown `section_id IS NULL` chunks so it does not silently discard existing evidence. Read-only document/page audit estimated 767 main-content, 185 bibliography-only, 26 mixed, and 34 unknown chunks, with three boundary mismatches. These are estimates, not persisted labels. **Legacy bibliography contamination is unresolved.** No backfill/re-ingestion was performed.

## D. Retrieval Improvements

Active retrieval remains pinned multilingual MiniLM embeddings and dense pgvector cosine search, model/revision scoped, then bibliography eligibility and evidence selection. Controlled acronym expansion is in evaluation helpers, not wired into live retrieval. Chinese retrieval has no human-reviewed relevance labels. Keep dense retrieval as the active baseline until reviewed query/evidence labels exist.

## E. Hybrid Retrieval Findings

Historical Phase 3 proxy comparison reported dense Recall@3 document/chunk 0.798/0.143, MRR@5 0.077, nDCG@5 0.119; hybrid RRF@60 plus phrase rerank 0.827/0.500, 0.430, 0.492. These targets were automatically proposed, not human-reviewed; lexical search also increased retrieval latency (reported p50 285.7 ms vs dense 21.8 ms). **Do not promote hybrid** based on these results. See [`retrieval/HYBRID_COMPARISON.md`](retrieval/HYBRID_COMPARISON.md).

## F. Answer Relevance

Literature A01 (“What is E-CARGO?”) completed in 11,423.51 ms; 5 retrieved/2 selected. Agent R01 (“why role based assignment is important”) completed in 14,909.23 ms; 1 tool call and 5 evidence items. Both had 30-second deadlines and 512-token output caps. Answer bodies were not stored. **Directness, relevance, topic drift, and evidence-induced contamination remain unverified.** The 63-case matrix has empty expected elements and all labels need review.

## G. Citation Faithfulness

Observed structural counts: Literature 1 citation/0 invalid; Agent 5 citations/0 invalid. The validator ties source identity and request-visible document/chunk/page provenance to persisted records. These results do not establish that citations support particular claims or that scholarly interpretation is accurate. No citation rule was weakened.

## H. Research Agent

The bounded R01 pipeline completed with one tool call, five evidence records, five structurally valid citation references, and zero invalid references. The first harness attempt failed because its timing wrapper used a stale keyword; the wrapper now matches `query=` and has regression coverage. Source protections include role-separated `/api/chat`, preservation of the original question, untrusted/bounded tool observations, request-local citation aliases, and a narrow known-pattern output guard. This is **not** semantic relevance verification. The source exposes five fixed read-only tools, while `AGENTS.md`/Skill specify a two-tool MVP; reconcile this policy before changing tool capability.

## I. Evaluation Framework

Reusable assets are in `evaluation/benchmarks`, `evaluation/runners`, `evaluation/results`, and domain reports under `evaluation/{quality,retrieval,citations,agent,performance}`. The reliability runner now validates required fields, expected-answer elements, duplicate IDs/queries, topic leakage, and can export allowlisted metrics to CSV. Its timed Agent wrapper defect is fixed. Existing 63-case cross-mode and 32-query retrieval sets remain unreviewed/proxy datasets, not ground truth.

## J. Fine-Tuning Preparation

[`../docs/FINE_TUNING_DATASET_PLAN.md`](../docs/FINE_TUNING_DATASET_PLAN.md) and `evaluation/benchmarks/finetuning-example.schema.json` define provenance, review, rights, category, and split gates. The schema requires human verification, reviewed status, and training authorization for every source if a record is marked training-licensed. **No examples or dataset were created; no training occurred.**

## K. Performance

Single-run local timings: Literature 11.42 s end-to-end (provider 1.85 s, retrieval 0.14 s); Agent 14.91 s (provider total 7.46 s, retrieval 0.25 s). These are not p50/p95 or an SLO. The historical >20-minute request remains **NOT VERIFIED — request did not complete within the observation window**. No cause is established. No new inference beyond the two bounded requests was run.

## L. Automated Tests

- Backend + Phase 3 suite: 143 passed (Python 3.12 disposable container, mock provider).
- Reliability runner unit tests: 9 passed.
- Frontend tests: 20 passed; ESLint and Cloudflare build passed.
- Backend Ruff: `ruff check app tests` passed in an ephemeral Python 3.12 container. Evaluation runner: `python -m unittest discover -s evaluation/reliability/tests -v` passed 9/9. Schema validation accepted one authorized, reviewed record and rejected three invalid review/rights variants. Local Markdown file links checked across 32 files; none broken. `py_compile` passed for the runner and tests; `git diff --check` passed.
- The backend mock-boundary test now explicitly sets `RAG_PROVIDER=mock` to avoid inheriting the local `.env` Ollama setting.

## M. Modified Files

Quality-mission changes: evaluation runner/tests, candidate matrix metadata, finetuning and cross-mode schemas, sanitized results, evaluation reports, `docs/FINE_TUNING_DATASET_PLAN.md`, roadmap, and `PROJECT_STATE.md`. This checkout also had pre-existing uncommitted branding/avatar/theme/UI changes at mission start; they are preserved and are not attributed to this quality mission. The exact Git status is in section P and should be refreshed at handoff.

## N. Unresolved Problems

1. The >20-minute owner-reported request is not verified and has no established failure cause.
2. No human relevance labels or answer-level semantic review; no semantic citation-support score.
3. Historical bibliography estimates are not reviewed/persisted; 0 of 1,012 legacy chunks link to section metadata.
4. Hybrid performance/quality is based on proxy labels and incurs higher latency; not promoted.
5. The five-tool implementation conflicts with the documented two-tool MVP.
6. No distinct E-CARGO mode; no claim is made that one exists.
7. No current authenticated Worker/browser test, deployment, or Cloudflare verification was performed.

## O. Recommended Next Development Mission

Have a domain reviewer label a small, topic-isolated set of source evidence and expected answer elements, including the three reported classes of question. Separately review claim-to-citation support and legacy bibliography page boundaries. Then run the existing bounded harness on the approved sample, preserving no answer/source text in public artifacts, compare dense with hybrid on the same reviewed holdout, and decide the two-tool/five-tool policy. Track latency across multiple bounded serial runs. Only after local acceptance should a separately authorized deployment/browser verification be considered.

## P. Git Status

No commit or push was performed. The working tree began dirty with branding/avatar/theme and associated code/docs changes. This mission added evaluation and roadmap/state files and modified the reliability runner, tests, and matrix. Review `git status --short` and the final diff before staging; do not stage PDFs, `.env`, secrets, or private research material. No deployment or corpus changes were made.
