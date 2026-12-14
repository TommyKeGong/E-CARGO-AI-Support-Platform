# E-CARGO Pre-Benchmark Baseline

**Snapshot date:** 2026-12-14
**Purpose:** preserve the locally verified implementation, runtime, corpus, and test state before human-annotated scientific benchmarking.
**Status:** baseline verified and pushed; annotated tag `pre-benchmark-v1` is present on GitHub.

## Git and runtime identity

- Repository: `TommyKeGong/E-CARGO-AI-Support-Platform`, branch `main`.
- Before synchronization, local `main` and fetched `origin/main` both pointed to `2260f0794a5f0acd7e08b8137ef36f80ebc3a8a1` with zero divergence.
- The reviewed baseline commit is `3c99e2746d7d5a7a459f9785a68eccc75ed942b9`. At push verification, local `main`, `origin/main`, and the peeled `pre-benchmark-v1` tag all resolved to this SHA.
- The four baseline commits are `e4af717` (`fix(rag): improve query routing and evidence retrieval`), `11671db` (`fix(ui): surface categorized research failures`), `7602392` (`test(evaluation): prepare benchmark and reliability baseline`), and `3c99e27` (`docs: record adaptive RAG baseline and project status`).
- Running FastAPI build ID and workspace source build ID both equal `54907cedcfb252a2`. Local `/health` returned HTTP 200. No API rebuild, container restart, deployment, or Cloudflare change was performed for this synchronization task.
- The active API configuration selects Ollama `qwen3:4b`; provider timeout is 120 seconds, output cap is 1,024 tokens, and the Research Agent deadline is 90 seconds. Agent defaults are five tool calls, eight steps, 15 evidence items, and 20,000 tool-result characters. No secret values are included here.

## Corpus and retrieval snapshot

The database was inspected in a read-only transaction. The fingerprint matched the Dec 10 audit:

| Item | Observed |
|---|---:|
| Academic documents | 26 |
| Chunks | 1,687 |
| Embeddings | 1,687 |
| Document sections | 2 |
| Corpus fingerprint (SHA-256) | `26abd9812a08b81efc0d59da75d04880aba03c97a87b48848099c5119c164840` |
| PostgreSQL / pgvector | 16.15 / 0.8.7 |
| Alembic revision | `0005_document_retrieval_weight` |
| Embedding model | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |
| Embedding revision / dimension | `e8f8c211226b894fcb81acc59f3b34ba3efd5f42` / 384 |

Ordinary retrieval uses model/revision-scoped dense pgvector search. Explicit single-target definitions use bounded dense plus PostgreSQL full-text candidate fusion; one budgeted dense fallback is available when target-bearing evidence is missing. Hierarchical context expansion and a stored definition index are not integrated production capabilities.

## Verification results

Checks run on Dec 14 for this baseline:

- Backend: **189 passed** in a disposable Python 3.12 container using a disposable pgvector database seeded only with synthetic API-list test records. The development database was read-only inspected.
- Reliability evaluation runner: **12 passed**.
- Ruff and Python `compileall`: passed.
- Frontend: **20 Node tests passed**, lint passed, Cloudflare-mode build passed.
- Worker/config checks: **10 passed**; Cloudflare dev preflight passed without reading or changing secret values.
- Candidate matrix: 30 candidate questions across two modes, 60 combinations validated as `NOT_RUN`; zero inference requests were made by this validation.
- `git diff --check` and Markdown local-link/fence validation: passed after final baseline documentation is added.

The disposable test database container is absent after verification. No development data, persistent volume, embedding, or model was changed. No live Qwen request was made on Dec 14.

## Latest bounded Qwen evidence

The latest reported real local sample is from Dec 10: seven serial Research Agent requests using Qwen3:4b, a 30-second case limit, and a 512-token cap. Six returned `answered`; one returned `insufficient_evidence`. Sixteen citations passed structural provenance validation and zero were structurally invalid. This small diagnostic sample does not measure scientific accuracy, retrieval relevance, or claim-level citation support.

## Remaining gates

- Human semantic evaluation, reviewed evidence labels, and verified gold answers: **not completed**.
- `What is an example of role collaboration?`: unresolved insufficiency result.
- Owner-reported request exceeding 20 minutes: **NOT VERIFIED — request did not complete within the observation window**; cause not established.
- Authenticated hosted Worker-to-FastAPI end-to-end verification: incomplete.
- Runtime Research Agent exposes five read-only operations, while `AGENTS.md` and the project Skill specify a two-tool MVP. This governance mismatch is documented for owner review and must be resolved before treating the architecture as an approved scientific benchmark target.
- A structurally valid citation establishes provenance, not semantic support.

## Privacy and deployment boundary

The commits contain source, tests, aggregate evaluation reports, and documentation only. The local `.env`, private answer/evidence diagnostics, PDF page renders, machine-specific environment audit, source PDFs, database dumps, model files, and credentials are excluded. No Docker rebuild, deployment, database write, corpus ingestion, Cloudflare change, or model fine-tuning was performed.

## Tag and remote verification

The annotated `pre-benchmark-v1` tag was created because local and remote checks confirmed that the name was unused. Its peeled target is `3c99e2746d7d5a7a459f9785a68eccc75ed942b9`; the normal push succeeded, and `git ls-remote` confirmed that GitHub `main` and the tag target matched. This status update is a documentation-only follow-up above the immutable tag; it does not move or replace the tag.
