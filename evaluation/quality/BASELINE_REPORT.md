# Research Copilot Quality Baseline

Audit date: 2026-12-03
Repository baseline: `main` at `b7a4ae6` (`feat: improve Research Copilot reliability and UI`).
Scope: local source, deterministic tests, read-only PostgreSQL/Ollama checks, and two strictly bounded local pipeline requests. No Cloudflare configuration, deployment, source PDF, or corpus write was performed.

The working tree already contained uncommitted Research Copilot naming and avatar/theme changes from the preceding task. They were preserved. This report separates implementation from runtime evidence and does not treat historical reports as current verification unless identified as historical.

## Runtime snapshot

| Component | Observation | Verification boundary |
|---|---|---|
| FastAPI | Docker API healthy; `/health` returned `{"status":"healthy"}`; OpenAPI title is `E-CARGO Research Copilot`. | Local liveness only; `/health` does not itself query PostgreSQL or Ollama. |
| PostgreSQL / pgvector | PostgreSQL container healthy; pgvector extension is 0.8.7. | Read-only SQL transaction. |
| Academic corpus | 25 papers, 1,012 chunks, 1,012 pinned 384-dimensional embeddings. Chunk-ID fingerprint: `43a22186b20384ec732d563bb166add5`. | Read before and after the bounded Literature request; counts and fingerprint matched. No corpus update or re-ingestion. |
| Section metadata | 0 `paper_sections` rows and 0 chunks linked to sections. | Read-only count. This limits bibliography filtering for legacy indexed chunks. |
| Embedding model | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, 384 dimensions. | Matches source configuration and the persisted vector family. |
| Ollama | Configured tags endpoint reachable; `qwen3:4b` available. RTX 4060 reports 8,188 MiB VRAM. | Availability only; no model download. |
| Cloudflare containers | Existing `cloudflared-dev` remained up; PostgreSQL and API remained healthy. | Docker status only. No Access, Tunnel, DNS, or Worker request was made. |
| Frontend | ESLint, Cloudflare build, and all 20 frontend tests passed. | Local checks; no deployment in this mission. |

## Capability inventory

| Capability | Current implementation | Status and evidence |
|---|---|---|
| PDF ingestion | PyMuPDF extraction; physical PDF page mapping; section classification for newly ingested PDFs; page-bounded chunks. | **VERIFIED — LOCAL** by deterministic tests. Existing legacy chunks are not backfilled. OCR is not implemented. |
| Embedding persistence | Model/revision-scoped 384-dimensional vectors in PostgreSQL/pgvector. | **VERIFIED — INTEGRATED** for the current 25-paper / 1,012-vector snapshot. |
| Active retrieval | Dense pgvector cosine search with model/revision filtering; current RAG path retrieves five candidates; evidence selection defaults to at most three items, 3,600 characters, and similarity >= 0.45. | **VERIFIED — LOCAL** in the current bounded request and unit/integration tests. Retrieval relevance is not human-labeled. |
| Bibliography filtering | New section-linked records can exclude confirmed bibliography sections by default; explicit bibliography queries opt in. | **IMPLEMENTED — PARTIALLY VERIFIED**. New-ingestion fixtures pass, but all current legacy chunks are unlinked/unknown and therefore remain eligible. Global legacy filtering is not verified. |
| Literature Q&A | `/api/v1/ask` uses the grounded orchestrator, local Qwen provider, JSON output constraints, request-evidence citation references, and database-backed structural validation. | **VERIFIED — LOCAL** for one bounded request returning `answered`; semantic answer correctness is **UNVERIFIED**. |
| Research Agent | `/api/v1/agent/ask` uses one bounded agent and five fixed read-only research tools. Tool output is treated as untrusted evidence; model citations resolve through request-visible evidence and the server validator. | **VERIFIED — LOCAL** for one bounded pipeline request with one tool call and structurally valid citations; answer relevance and semantic support are **UNVERIFIED**. |
| Distinct E-CARGO mode | The UI currently offers Literature Q&A and Research Agent. The benchmark's `ecargo` label has no distinct endpoint/mode. | **NOT IMPLEMENTED** as a separate mode. No third mode is claimed. |
| Citation correctness | Persisted source/chunk/page identity and request-selected provenance are validated. | **VERIFIED — LOCAL** for structural provenance only. Semantic claim support and academic interpretation remain unreviewed. |
| Hybrid retrieval | Lexical, RRF, phrase reranking, and source diversity exist only in evaluation code. | **IMPLEMENTED — UNVERIFIED** for human quality; not active in the app. |
| Frontend/API edge | Static frontend with same-origin API routes and Cloudflare Access/Service Auth deployment configured previously. | Local frontend tests pass. This audit made no Cloudflare changes and did not re-verify the authenticated edge. |

## Test baseline

- Backend and Phase 3 Python suite: **143 passed** in an ephemeral Python 3.12 container with `RAG_PROVIDER=mock`; PostgreSQL fixtures use transaction rollback. The host Python is 3.13.5, outside the backend's declared `>=3.12,<3.13` range.
- The first full-suite invocation inherited the development `.env` setting `RAG_PROVIDER=ollama`; one test named for the Mock boundary then returned `answered` instead of `evidence_retrieved`. The test now explicitly selects `RAG_PROVIDER=mock`; the repeat suite passed. No persistent policy or `.env` value changed.
- Frontend: **20/20** Node tests, ESLint, and Cloudflare-mode build passed.
- Evaluation runner: **9** standard-library tests pass after this mission's schema/export and timed-search fixes.
- The full-suite run does not include an answer-quality judgment. Mock-provider test success is not live Qwen evidence.

## Current bounded live observations

Two requests were run sequentially from the existing reliability harness. Both had a 30-second hard worker deadline, a 512-token cap, and no raw answer/evidence persistence.

| Case / mode | Result | Latency | Retrieval / selection | Citations | What this proves |
|---|---:|---:|---:|---:|---|
| A01 / Literature (`What is E-CARGO?`) | `answered` | 11,423.51 ms | 5 / 2 | 1 structurally valid, 0 invalid | The local retrieval → Qwen → citation-validator path completed. It does not prove answer relevance or semantic citation support. |
| R01 / Research Agent (`why role based assignment is important`) | `answered` | 14,909.23 ms | 5 / 5 evidence items; one tool call | 5 structurally valid, 0 invalid | The bounded Agent planning/tool/final path completed. The answer text was not saved, so directness, topic drift, and claim support are unverified. |

The R01 case was run once before and once after correcting an evaluation-wrapper signature defect. The first run's sanitized `TypeError` is retained separately and is not treated as an Agent failure. See [results](../results/README.md).

## Existing evaluation evidence

- The 32-query retrieval benchmark has 28 automatically proposed supported targets and four unsupported/false-premise cases. It has no human-reviewed targets; its metrics are proxy observations only.
- The separate 63-case cross-mode matrix has 52 development cases and 11 provisional held-out candidates. All are `UNLABELED` / `NEEDS REVIEW`; all required evidence and expected-answer-element arrays remain empty.
- The corpus bibliography audit estimated 185 bibliography-only, 26 mixed, 767 main-content, and 34 unknown legacy chunks based on read-only PDF/page alignment analysis. These are estimates, not persisted classifications or exact contamination counts.
- A prior user-reported request running for more than 20 minutes remains **NOT VERIFIED — request did not complete within the observation window**. No cause is assigned to that historical request.

## Highest-priority gaps

1. Human-review source relevance and answer-claim support; do not publish proxy metrics as scientific accuracy.
2. Decide and safely address legacy bibliography classification; do not backfill, split, or re-embed without reviewed page mappings.
3. Keep active dense retrieval until hybrid retrieval is measured on a genuinely reviewed, leakage-resistant holdout.
4. Capture sanitized per-stage timings and answer evaluation labels separately; a single live answer is not a quality rate or SLO.
5. Resolve the repository instruction's two-tool MVP statement against the implementation's five read-only tools before changing Agent permissions.

See the [Development Roadmap](../../docs/DEVELOPMENT_ROADMAP.md) and [Quality Engineering Handoff](../QUALITY_ENGINEERING_HANDOFF.md).
