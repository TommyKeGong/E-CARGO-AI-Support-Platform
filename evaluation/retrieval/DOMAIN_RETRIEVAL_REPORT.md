# Domain-Aware Retrieval Audit

Audit date: 2026-12-03. This report uses the current source, the prior read-only Phase 3 retrieval artifacts, and a bounded local A01 request. The database corpus was not modified.

## Active path

The request path is deterministic intent routing → query embedding with the pinned multilingual MiniLM model → PostgreSQL/pgvector cosine search filtered by model ID and revision → bibliography eligibility filter → evidence selection → Qwen grounded generation → structural citation validation.

- The active Research Copilot path uses dense pgvector retrieval. Its current search is capped at 20 candidates; the API's normal Literature route requests five. The selector defaults to a maximum of three evidence items, 3,600 total characters, and a 0.45 minimum cosine-similarity threshold. A similarity score is a ranking signal, not answer confidence.
- Query embedding and retrieval happen in `semantic_search`; the pipeline does not store a new document vector for a query.
- The runtime pipeline does not currently apply lexical search, RRF, phrase reranking, or source diversification. Those alternatives are evaluation-only.
- Query-intent routing is active before RAG. Domain acronym expansion is an evaluation helper, not part of the live search query.
- Source filename, document ID, chunk ID, and physical PDF page are preserved through retrieval and citation validation.

## Terminology checks

The evaluation helper has controlled, context-limited English expansion rules for E-CARGO, RBC, GRA, and GMRA. Unit tests ensure GRA remains `group role assignment`, GMRA remains `group multi-role assignment`, ambiguous `CT` is not expanded, and expansion count is bounded. These checks establish string-transformation behavior, not retrieval quality.

The pinned embedding model is multilingual and the cross-mode matrix contains Chinese terminology cases. There are no human-reviewed Chinese relevance labels, so Chinese retrieval quality is not established. Acronym expansion does not translate arbitrary Chinese queries.

## Observed retrieval gap

The previous Phase 3 read-only audit found that the dense top five for `What is E-CARGO?` missed literal E-CARGO/domain-definition evidence despite the corpus containing exact E-CARGO mentions in 163 chunks across 19 papers. That is a query-specific recall risk, not a benchmark accuracy score. The current bounded A01 request retrieved five and selected two candidates; its retrieved IDs and scores are stored in the sanitized result, but no reviewer judged relevance.

The original evaluation targets include 28 automatically proposed supported queries and four unsupported/false-premise prompts. No target was human-verified. Consequently, Recall@K, MRR, nDCG, and unsupported-query rates are not scientifically established.

## Bibliography filter coverage

For newly ingested sources, PDF section extraction can separate high-confidence bibliography segments, persist `paper_sections` relationships, and exclude confirmed bibliography headings for ordinary questions. Existing tests cover heading boundaries, mixed page splitting, unknown layout preservation, reference-specific queries, and new-ingestion persistence.

The current 25-paper database has zero section rows and zero chunks linked to sections. The active SQL filter deliberately includes `section_id IS NULL` / unknown chunks so legacy evidence is not silently discarded. Thus the current source does **not** globally exclude estimated legacy bibliography material. A read-only estimate classifies 185 legacy chunks as bibliography-only and 26 as mixed, but those labels are not persisted and have three page/chunk boundary mismatches. The contamination issue is unresolved for legacy data; no safe corpus mutation is justified without reviewed classifications.

## Recommendation

Keep dense retrieval as the live baseline. Review a held-out subset of the 32-query benchmark, add query language and source-coverage labels, then compare controlled expansions and hybrid candidates. Treat legacy bibliography remediation as a separate reviewed data-maintenance task; do not re-ingest or re-embed as part of a ranking experiment.
