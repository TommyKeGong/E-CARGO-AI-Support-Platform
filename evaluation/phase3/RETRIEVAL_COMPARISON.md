# Retrieval Strategy Comparison

Run date: 2026-12-02. All values below are **provisional proxy metrics** over 28 automatically proposed
supported-query labels. Four unsupported/false-premise prompts were excluded from relevance metrics. There are
no human-verified labels, so formal Recall/MRR/nDCG are null.

| Strategy | Document Recall@3 | Chunk Recall@3 | MRR@5 | nDCG@5 | Retrieval p50 (ms) | Retrieval p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Dense baseline | 0.798 | 0.143 | 0.077 | 0.119 | 21.8 | 50.8 |
| Domain-expanded dense + RRF@60 | 0.798 | 0.071 | 0.063 | 0.108 | 30.9 | 50.8 |
| Dense + phrase rerank | 0.726 | 0.071 | 0.056 | 0.094 | 21.8 | 50.8 |
| Hybrid RRF@20 | 0.792 | 0.429 | 0.292 | 0.380 | 285.7 | 353.3 |
| Hybrid RRF@60 | 0.792 | 0.429 | 0.292 | 0.380 | 285.7 | 353.3 |
| Hybrid RRF@100 | 0.792 | 0.429 | 0.292 | 0.380 | 285.7 | 353.3 |
| Hybrid RRF@60 + phrase rerank | **0.827** | **0.500** | **0.430** | **0.492** | 285.7 | 353.3 |
| Intent + hybrid + phrase + source diversity | 0.798 | 0.357 | 0.320 | 0.382 | 299.6 | 373.7 |

## Interpretation

- Hybrid RRF improved the provisional target-chunk metrics relative to dense, but the dense and lexical lists
  use different score scales; RRF combines rank positions only.
- Phrase reranking had the best proxy metrics in this run. Its gain is not validated by independent relevance
  judgments, and its FTS stage makes retrieval about 13 times slower at the median. It is **not selected for
  production**.
- RRF k=20/60/100 had identical reported aggregate metrics at the displayed cutoffs; this sample does not
  establish a meaningful k winner.
- Domain expansion and dense-only phrase reranking were below dense on most proxy measures. They are not
  promoted.
- Intent/source diversification was mixed and did not beat the hybrid phrase candidate.
- Dense HNSW was present but `EXPLAIN` chose sequential scan + sort at 1,012 vectors. The full-text experiment
  also used sequential scans because no GIN index exists.

## Unsupported-question diagnostics

All four unsupported/false-premise prompts received 2–3 chunks from the existing dense evidence selector; the
hybrid phrase selector also returned 2–3. Example top dense cosine scores ranged from 0.415 to 0.553. These
scores are not confidence values and do not establish that a supported answer exists. No Qwen calls were made
for these four prompts, so false acceptance/abstention rates are **not measured**.

## Limitations and decision

The benchmark has 32 questions, 28 provisional supported targets, four unsupported prompts, 27 unique target
chunk IDs, and zero human-verified annotations. It is a single development set; it has no held-out split, so
the candidate results are exploratory and likely optimistic. Review or replace target IDs and add required
claims in `benchmark_annotation_queue.csv` before ranking a winner.

The strongest candidate is recorded for follow-up only. Live retrieval remains dense. Before any switch, add
human-reviewed labels, held-out queries, unsupported-query generation tests, evidence-selection/citation
regressions, and a persistent FTS index evaluation to address the measured scan latency.
