# Phase 3 Architecture Audit

Audit date: 2026-12-02
Git revision at audit start: `a38a8823577056a74e19ce6e79eed0309835e87a`

## Current request path

`POST /api/v1/ask` calls `GroundedRAGOrchestrator.answer` in `backend/app/rag/orchestrator.py`. The
orchestrator calls `semantic_search` from `backend/app/embeddings/local.py`, passes its ranked results to
`EvidenceSelector`, calls the configured provider, and validates returned citations against request evidence
and PostgreSQL. Retrieval and generation are synchronous. The HTTP response exposes retrieval counts but no
stage timings or Ollama telemetry.

The default production code path remains a single dense pgvector cosine search over the pinned 384-dimensional
embedding family. The semantic-search endpoint accepts `top_k` up to 20. The RAG evidence selector has a fixed
default of three chunks, a 3,600-character budget, and a 0.45 minimum cosine similarity. These are eligibility
and context limits, not answer confidence. Phase 3 candidates are isolated in `evaluation/phase3` and are not
connected to production retrieval.

## Feature audit

| Feature | Implemented | Connected to live retrieval | Tested | Action |
|---|---|---|---|---|
| Pinned multilingual dense embeddings | Yes | Yes | Existing tests and live queries | Keep as baseline |
| Query normalization / domain expansion | Experimental evaluation helper | No | Unit tests + 32-query provisional comparison | Exact expansions had no proxy gain; keep out of live path |
| Intent classification | Experimental evaluation helper | No | Unit tests + 32-query diagnostic | Conservative cues/general fallback; not wired live |
| PostgreSQL lexical search | Separate bounded `ILIKE` API endpoint; FTS candidate in evaluation only | No | 32-query read-only FTS run | `websearch_to_tsquery(simple)` OR terms; no index or migration |
| RRF | Evaluation-only | No | k=20, 60, 100 compared | Similar aggregate proxy metrics; not wired live |
| Phrase-aware reranking | Evaluation-only | No | Dense and hybrid comparisons | Hybrid phrase candidate led provisional metrics; human labels absent |
| Source diversification | Evaluation-only | No | 32-query comparison | Mixed proxy result; not wired live |
| Neighbor-chunk expansion | No | No | Not run | Defer because no section IDs/headings; adjacent chunk may cross structure |
| Adaptive evidence count/context | No | No | Three Qwen profiles measured context size | Defer until human-supported answer quality is assessed |
| Duplicate chunk suppression | Exact normalized duplicate removal in selector | Yes | Existing selector tests | Keep; database audit found no exact duplicate groups |
| Citation provenance validation | Request-scoped + database-backed | Yes | Existing tests + new provider-contract test | Preserve unchanged |
| Semantic claim support evaluation | Review queue created; no labels adjudicated | No | Three answer outputs had structural validation only | Human claim/evidence review remains required |
| Stage-level RAG timing | No backend instrumentation | No | Three bounded local Qwen runs | External harness records embedding, retrieval, selector, prompt, Ollama telemetry, parse estimate, citation validation |

## Database integrity (read-only transaction)

| Check | Result |
|---|---:|
| Papers | 25 |
| Chunks | 1,012 |
| Pinned 384-d embeddings | 1,012 |
| Chunks without the pinned embedding | 0 |
| Chunks without physical page number | 0 |
| Page-number/index mismatches | 0 |
| Exact duplicate normalized chunk groups | 0 |
| `paper_sections` rows | 0 |
| Title / year / venue / DOI missing | 25 / 25 / 25 / 25 |
| Benchmark target chunk IDs found | 27 / 27 |
| Canonical chunk ID fingerprint | `43a22186b20384ec732d563bb166add5` |

The canonical fingerprint is the MD5 of newline-joined, lexicographically sorted `paper_chunks.chunk_id`
values. An earlier audit recorded `0673d7315c9a4c4dd0f2e508a3e0d640` without its fingerprint algorithm; it is
retained as a legacy value and cannot be directly compared. No database write or corpus re-ingestion occurred
during this task.

All records use `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, revision
`e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, dimension 384. The schema has a partial HNSW cosine index and
model/revision indexes. `EXPLAIN (FORMAT JSON)` showed a sequential scan plus sort for dense retrieval over
1,012 vectors; HNSW was not selected by the current planner for this small corpus. FTS also scanned rows and
used no index.

## Extraction and structure observations

- The database contains no persisted section headings or section rows, so section-aware scoring and safe
  same-section neighbor expansion cannot be evaluated from current metadata.
- `Liu-Huang-Zhu-2020-TASE-TSTA.pdf` has visibly corrupted control-glyph extraction in its first chunk.
  Several math-heavy E-CARGO chunks also contain control glyphs in formula notation. This may affect formula
  retrieval and prompt readability; no re-ingestion or data mutation was performed.
- Filename/title fields are not authoritative metadata. Evaluation questions use text already indexed in PDF
  chunks; `source_filename` remains a locator only.

## Inference baseline and bounded profiles

The API container reports `RAG_PROVIDER=ollama`, `OLLAMA_MODEL=qwen3:4b`, timeout 120 seconds, and the model
available through its configured endpoint. `OllamaProvider` sends `stream=false`, temperature 0, and a JSON
schema. It does not set `think`, `num_ctx`, `num_predict`, or request-level `keep_alive`; its parser discards
Ollama telemetry. The Phase 3 wrapper captured telemetry from three sequential calls without saving generated
answers or evidence text. All three produced structurally valid output with one valid citation each and zero
invalid citations; semantic support was not independently reviewed.

GPU snapshots before/after showed 37%/41% utilization and 1,415/1,500 MiB of 8,188 MiB in use. `ollama ps`
showed no resident Ollama model at either snapshot; these system snapshots cannot attribute utilization to
Qwen or determine per-request VRAM. The request-level load/eval telemetry is recorded in `inference_profiles.json`.

## Personal RAG transfer boundary

Personal RAG was reviewed read-only. E-CARGO adapts only generic methods: conservative acronym expansion,
deterministic query intent, phrase-aware ranking, source diversity for broad queries, and a reproducible
benchmark. It does not reuse profile/publication-specific routing or transfer Personal RAG's metrics. GRA is
kept distinct from GMRA, and RBC from E-CARGO.

## Deployment gate

The existing development Worker remains `API_ACCESS_READY=true` and `SITE_ACCESS_READY=false`. No backend or
Worker code, configuration, Access policy, Tunnel, Worker Secret, `.env`, Personal RAG service, or production
portfolio resource was changed. No deployment was performed. Keep the dense live strategy until a human-reviewed
held-out set and semantic citation review demonstrate a worthwhile improvement without unacceptable latency or
answer-quality regression.
