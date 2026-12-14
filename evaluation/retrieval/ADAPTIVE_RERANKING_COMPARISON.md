# Adaptive Retrieval and Reranking Comparison

**Status:** dense remains the general baseline; direct-definition retrieval is a bounded specialized path; no new reranker is promoted.

## Current routing observed

- Ordinary research queries continue to use the existing dense pgvector path.
- Direct, single-target definitions use the existing bounded dense plus PostgreSQL full-text candidate path, exact normalized target checks, generic definition-cue ranking, and reciprocal-rank fusion. This path does not infer authority from author names or filenames.
- The mission's parser changes clarify task/aspect interpretation and prevent a non-definition query from receiving the definition-only evidence gate.
- The Research Agent now makes at most one additional bounded dense search for an extracted definition target when the initial definition-aware result lacks target-bearing passages, when the tool budget permits. Off-topic initial passages are removed from model-facing observations for that fallback. Citation validation is unchanged.
- The fallback is a narrow recovery path, not a general adaptive planner. No candidate strategy is selected from a learned relevance or sufficiency score.

## Historical candidate comparison

The prior Phase 3 benchmark had 32 query cases against an older 25-document / 1,012-chunk snapshot. Its automatically proposed evidence IDs are not human-reviewed. These values are proxy diagnostics, not verified relevance metrics.

| Strategy | Document Recall@3 (proxy) | Chunk Recall@3 (proxy) | MRR@5 (proxy) | nDCG@5 (proxy) | p50 retrieval |
|---|---:|---:|---:|---:|---:|
| Dense baseline | 0.798 | 0.143 | 0.077 | 0.119 | 21.8 ms |
| Hybrid RRF | 0.792 | 0.429 | 0.292 | 0.380 | 285.7 ms |
| Hybrid RRF + phrase rerank | 0.827 | 0.500 | 0.430 | 0.492 | 285.7 ms |

The lexical FTS pass had no dedicated GIN index and was about 13 times slower at median in that run. The labels were automatically proposed, not independently judged; there was no valid independent holdout. These results do not establish a quality gain and do not justify routing all queries through hybrid retrieval.

## Current-request diagnostic set

The candidate matrix has 30 questions for two modes. Validation produced 60 `NOT_RUN` combinations and zero requests. Seven bounded Research Agent post-fix cases were run separately. Six answered and one “What is an example of role collaboration?” case abstained. The latter still needs relevance review. There was no controlled reranker ablation on a human-labeled set.

## Decision and acceptance criteria

Keep dense retrieval for ordinary requests. Keep direct-definition fusion and the single bounded fallback only as the local code path under test; do not claim general retrieval improvement. A future strategy promotion requires:

1. Independent, human-reviewed evidence labels and a topic-isolated holdout.
2. Paired comparisons of dense, hybrid, and any contextual expansion using the same candidate set.
3. Judged evidence relevance/completeness, appropriate abstention, latency, context size, and citation provenance.
4. No raw-score addition across incompatible rank scales; no global author/title boost without reviewed source metadata.
5. Regression coverage and a reversible local rollout before any hosted change.

See the [hierarchical retrieval report](HIERARCHICAL_RETRIEVAL_REPORT.md) and [final report](../adaptive_rag/ADAPTIVE_RAG_FINAL_REPORT.md).
