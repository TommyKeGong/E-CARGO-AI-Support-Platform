# Retrieval Inventory

Audit date: 2026-12-02. The evaluation harness is isolated under `evaluation/phase3`; no candidate is wired
to live retrieval.

## Baseline request path

| Stage | Live implementation | Phase 3 measurement/action |
|---|---|---|
| Query validation | Pydantic question length 1–500 | Kept unchanged |
| Query understanding | None | Added a deterministic experimental intent classifier with a general fallback; not connected to the API |
| Domain expansion | None | Tested exact E-CARGO/RBC/GRA/GMRA terminology expansions, with a two-expansion cap and acronym ambiguity guards |
| Query embedding | Pinned multilingual Sentence Transformers model | Timed independently in the read-only benchmark |
| Dense retrieval | pgvector cosine search, model + revision filters, bounded `top_k` | Measured the existing dense ranker; no ranking behavior changed |
| Lexical retrieval | Separate keyword endpoint uses `ILIKE`; not part of live RAG | Experimental PostgreSQL `websearch_to_tsquery('simple', ...)` over sanitized OR terms, no index/DDL change |
| Candidate fusion | None | Tested rank-only RRF at k=20, 60, 100 |
| Phrase reranking | None | Tested a bounded technical-phrase/token signal over dense and hybrid candidate sets |
| Source diversification | None | Tested only for experimental comparison/publication intents |
| Evidence selection | Fixed 3 items / 3,600 chars / cosine floor 0.45; exact normalized duplicates skipped | Selector outcomes captured for every candidate; live selector unchanged |
| Prompt construction | Flat evidence blocks, evidence refs; no title/section context | Measured prompt length and construction time in the local Qwen profiler |
| Ollama generation | `/api/generate`, `stream=false`, temperature 0, JSON schema | Measured actual Ollama telemetry through a wrapped existing provider requester; no answer/document text persisted |
| Citation parsing/validation | Strict `evidence_ref` bounds then request evidence + database provenance checks | Existing rules unchanged; parser contract regression added |

## Retrieval benchmark results and limits

- `benchmark.jsonl` contains 32 provisional queries: 28 supported-label proposals and four unsupported or
  false-premise prompts. Every relevance label is `automatically_proposed`; there are zero human-verified
  labels, so the runner leaves formal metrics null and labels computed values as proxy diagnostics.
- All 27 unique proposed target chunk IDs resolve in the current corpus. The corpus contains 25 papers, 1,012
  chunks and 1,012 pinned embeddings. The canonical current chunk-ID fingerprint is recorded in
  `baseline_config.json`. The older audit hash is preserved as legacy because its algorithm was not recorded.
- Latest dense retrieval p50/p95 was 21.8/50.8 ms. Query-time FTS+RRF p50/p95 was 285.7/353.3 ms on this 1,012-row
  corpus. FTS uses sequential scans; a persistent `tsvector`/GIN index was not created.
- On automatically proposed labels, hybrid phrase reranking had the strongest proxy chunk metrics, but its
  quality labels require human review and its latency was about 13 times the dense median. This is not a
  production decision.

## Database structures and planner

- Existing indexes include a partial HNSW cosine index for the pinned 384-dimensional embedding family and
  model/revision filtering indexes.
- `EXPLAIN (FORMAT JSON)` showed the current dense query used a sequential scan and sort, not HNSW, for this
  small 1,012-vector corpus. The FTS expression also used sequential scans. The planner may choose differently
  at larger corpus sizes; the measured result describes this database and query plan.
- No `tsvector`, GIN full-text, trigram, or new vector index was added.

## Intent and terminology

- The deterministic classifier gives precedence to specific cues (definition, math, algorithm, experiment,
  comparison, publication) and returns `general` if it finds no clear cue. It no longer treats every “how does”
  question as an algorithm question.
- `GRA` expands only to *Group Role Assignment*; `GMRA` expands only to *Group Multi-Role Assignment*.
  `RBC` remains distinct from E-CARGO. Ambiguous `CT` is not automatically expanded.
- Domain expansion and intent behavior remain in the evaluation package. No production query transformation,
  provider call, migration, or Worker deployment was made.

## Evidence structure and extraction

- No `paper_sections` rows/headings are present. Neighbor expansion cannot be asserted to remain within a
  section, so section-aware contextual retrieval was not implemented or benchmarked.
- PDF extraction has previously observed control-glyph corruption in math-heavy text, including the first
  TASE/TSTA chunks. No PDFs were re-ingested and no stored chunks/embeddings were changed.
- Bibliographic title/year/venue/DOI remain null across all 25 records; filenames remain locators, not
  authoritative metadata. Structure-aware publication routing is therefore unsupported by current metadata.
- Chunk lengths range from 270 to 4,717 characters (median 2,037), with page mapping present. A fixed 3,600
  character evidence budget can truncate or exclude evidence; adaptive evidence sizing was not enabled because
  semantic labels and answer-quality measurements are absent.

## Citation and claim evaluation

- The project rejects citations outside selected evidence and verifies document/chunk/page values against the
  database. The Phase 3 test confirms that a valid evidence reference resolves to the real selected record and
  an out-of-range reference is rejected.
- Structural validity is not semantic entailment. Three bounded Qwen outputs had one valid structural citation
  each and zero invalid citations. Their answers were deliberately not persisted; claim support and factual
  correctness remain unreviewed. `citation_review_queue.jsonl` records the pending human-review state.
- RAGChecker describes fine-grained retrieval/generation diagnosis using claim-level checks; formal semantic
  support rates are deferred until E-CARGO answer claims receive independent labels. See the
  [NeurIPS 2024 paper](https://proceedings.neurips.cc/paper_files/paper/2024/hash/27245589131d17368cccdfa990cbf16e-Abstract.html).

## Research methods assessed

- Hybrid lexical+dense fusion and phrase features were implemented only as read-only evaluation candidates.
- Contextual Retrieval adds chunk-specific context to the search representation; this corpus currently lacks
  section metadata, so no contextual metadata was inferred or appended. See
  [Anthropic’s method description](https://www.anthropic.com/research/contextual-retrieval).
- Self-RAG introduces model-trained reflection tokens and retrieval control; it is not an appropriate
  untrained prompt toggle for the existing Qwen provider, so it was not implemented. See the
  [ICLR 2024 paper](https://proceedings.iclr.cc/paper_files/paper/2024/file/25f7be9694d7b32d5cc670927b8091e1-Abstract-Conference.html).

## Personal RAG transfer boundary

Personal RAG was inspected read-only. E-CARGO reuses only general techniques: conservative acronym expansion,
deterministic query intent, phrase-aware ranking, source diversity for broad queries, and a reproducible
benchmark. It does not reuse Personal RAG’s profile/publication rules or transfer its measured quality claims.
