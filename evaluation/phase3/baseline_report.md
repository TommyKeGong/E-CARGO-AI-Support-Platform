# Dense Retrieval Baseline

Run: 2026-12-02T19:19:03.910018+00:00
Git revision: `a38a8823577056a74e19ce6e79eed0309835e87a`
Corpus counts (read-only): 25 papers, 1012 chunks, 1012 pinned embeddings.
Canonical chunk ID fingerprint: `43a22186b20384ec732d563bb166add5` (MD5 over sorted chunk IDs joined by newline). The earlier hash `0673d7315c9a4c4dd0f2e508a3e0d640` has no recorded algorithm and is not comparable.
Benchmark target chunks present in the corpus: 27/27.
Embedding: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2@e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, 384 dimensions; dense candidate depth 20.

## Dense baseline (provisional proxy only)

- Document recall@1/3/5/10: 0.649 / 0.798 / 0.839 / 0.952
- Chunk recall@1/3/5/10: 0.000 / 0.143 / 0.250 / 0.536
- MRR@5: 0.077; nDCG@5: 0.119
- Retrieval-only latency p50/p95: 21.8/50.8 ms.
- Human-verified relevance labels: 0. Formal metrics are therefore null; recall/MRR/nDCG values are exploratory proxies over proposed labels.
- Unsupported questions are excluded from relevance recall. Their retrieved evidence remains for human review, not a false-abstention score.

## Candidate comparison

See `baseline_retrieval.json` and `.csv` for rankings, scores, stage timings, and candidate summaries. The ranking candidates are experimental; this run does not change the live retrieval path.

## Index-plan observations

```json
{
  "dense_nodes": [
    {
      "node_type": "Limit",
      "index_name": ""
    },
    {
      "node_type": "Sort",
      "index_name": ""
    },
    {
      "node_type": "Hash Join",
      "index_name": ""
    },
    {
      "node_type": "Seq Scan",
      "index_name": ""
    },
    {
      "node_type": "Hash",
      "index_name": ""
    },
    {
      "node_type": "Index Only Scan",
      "index_name": "paper_chunks_pkey"
    }
  ],
  "lexical_nodes": [
    {
      "node_type": "Limit",
      "index_name": ""
    },
    {
      "node_type": "Hash Join",
      "index_name": ""
    },
    {
      "node_type": "Seq Scan",
      "index_name": ""
    },
    {
      "node_type": "Hash",
      "index_name": ""
    },
    {
      "node_type": "Seq Scan",
      "index_name": ""
    }
  ],
  "lexical_index_expected": false
}
```

No schema/index changes or writes were made. The benchmark transaction was read-only.
