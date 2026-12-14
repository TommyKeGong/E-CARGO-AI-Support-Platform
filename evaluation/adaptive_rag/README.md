# Adaptive RAG Evaluation

This directory records the 2026-12-10 local investigation into query understanding, book coverage, bounded definition retrieval, and evidence-context expansion. Local raw answers, source excerpts, IDs, and request diagnostics remain Git-ignored under `evaluation/results/local-private/`.

- [Baseline pipeline report](BASELINE_REPORT.md)
- [Query understanding report](QUERY_UNDERSTANDING_REPORT.md)
- [Final mission report](ADAPTIVE_RAG_FINAL_REPORT.md)
- [Unlabeled candidate questions](query_candidates.jsonl)
- [Post-fix bounded cases](post_fix_cases.jsonl)
- Read-only scripts: [`audit_book.py`](audit_book.py), [`hierarchical_probe.py`](hierarchical_probe.py)
- [Book coverage audit](../corpus/BOOK_DEFINITION_COVERAGE_AUDIT.md)
- [Hierarchical retrieval probe](../retrieval/HIERARCHICAL_RETRIEVAL_REPORT.md)
- [Definition index proposal](../retrieval/DEFINITION_INDEX_DESIGN_AND_EVALUATION.md)
- [Adaptive reranking comparison](../retrieval/ADAPTIVE_RERANKING_COMPARISON.md)

The Qwen sample is `VERIFIED — LOCAL` for technical execution only. Human relevance labels, semantic answer support, and hosted Worker/Tunnel integration remain unverified.
