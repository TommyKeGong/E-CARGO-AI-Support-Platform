# Dense and Hybrid Retrieval Comparison

Source: the read-only Phase 3 run recorded in [`../phase3/RETRIEVAL_COMPARISON.md`](../phase3/RETRIEVAL_COMPARISON.md), against the existing 25-paper / 1,012-chunk corpus. It compares the current dense baseline with evaluation-only candidates; no strategy switch or corpus write occurred in this mission.

## Provisional proxy results

The benchmark has 28 automatically proposed supported-query targets and four unsupported/false-premise prompts. It has zero human-verified labels. Values below are therefore **proxy metrics**, not verified relevance scores.

| Strategy | Document Recall@3 | Chunk Recall@3 | MRR@5 | nDCG@5 | Retrieval p50 (ms) | Retrieval p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Dense baseline | 0.798 | 0.143 | 0.077 | 0.119 | 21.8 | 50.8 |
| Domain-expanded dense + RRF@60 | 0.798 | 0.071 | 0.063 | 0.108 | 30.9 | 50.8 |
| Dense + phrase rerank | 0.726 | 0.071 | 0.056 | 0.094 | 21.8 | 50.8 |
| Hybrid RRF@20 / @60 / @100 | 0.792 | 0.429 | 0.292 | 0.380 | 285.7 | 353.3 |
| Hybrid RRF@60 + phrase rerank | **0.827** | **0.500** | **0.430** | **0.492** | 285.7 | 353.3 |
| Intent + hybrid + phrase + source diversity | 0.798 | 0.357 | 0.320 | 0.382 | 299.6 | 373.7 |

## Interpretation and decision

Hybrid phrase ranking had the highest automatic proxy values in that sample. Its lexical FTS pass ran without a GIN index and made median retrieval about 13 times slower than dense retrieval. The target IDs and labels were not human-adjudicated, there was no independent held-out set, and the four unsupported questions still returned candidate chunks. These results do not justify promoting hybrid retrieval.

**Decision:** retain dense pgvector as the active behavior. Before a production ranking change, establish human-reviewed source labels, an independent query/topic holdout, lexical index cost, unsupported-query abstention checks, and end-to-end answer/citation regressions. The full historical configuration and limitations remain in [`../phase3/RETRIEVAL_COMPARISON.md`](../phase3/RETRIEVAL_COMPARISON.md).
