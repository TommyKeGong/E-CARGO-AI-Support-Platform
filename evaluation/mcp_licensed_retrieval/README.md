# E2: real MCP two-paper retrieval diagnostic

Does a local evidence service find the predesignated passages needed for an English research question before, and after, a fixed context budget? Here the tool server only returns evidence. No answer generation, model-provider API, private corpus, or user session is involved.

## Frozen inputs

[Fixture, licenses and limitations](frozen/README.md) · [preregistered evaluation settings](protocol.json) · [encoder and checksums](encoder/README.md)

The 153 excerpts were drawn from two CC BY 4.0 articles. Paper bytes, extracted text, weights and vectors are deliberately not in the repository. Obtain the **exact** PDF editions named in the fixture. If a publisher supplies different bytes or a different page count, stop; do not silently substitute it. The metadata-only reconstruction preserves edition, source, physical page, exact normalized-text offset and hash. The source preparer did not see ranks before recording questions and support groups. A single reviewer's designated groups are not exhaustive or expert-validated relevance judgments.

13 single questions, five within-paper comparisons, five cross-paper comparisons, plus four insufficient-evidence controls. A designated group is covered if any labeled passage from that group is returned; a question is complete only when *all* its groups are covered. These are retrieval outcomes, not factual accuracy, citation entailment or an independent benchmark across the literature.

## Like-for-like comparison

All three conditions use the same principal, grants, physical editions, candidates, English questions, exact-source constraints, official Streamable HTTP SDK, and maximum five results. The local CPU ONNX encoder runs once over 153 passages and 27 queries. It uses the project's pinned MiniLM upstream revision with masked mean pooling and normalization, but is **not proven bit-equivalent** to the production PyTorch encoder. The encoder sees only the authorized individual excerpt, not neighboring text. BM25 also includes title and source identifiers; dense sees only excerpt text. `hybrid` is the unchanged equal-weight RRF (k=60). Different retrieval pools or source switching methods must not look at hidden labels.

For each ranked ID the test does a real TCP MCP fetch and validates its text, stable identity, current access and metadata. The packing comparator takes whole excerpts in rank order, up to three excerpts and 2,400 Unicode characters; an excerpt that cannot fit is skipped. It is not an oracle, reranker, or a token-count equivalent. Per-request ranking time excludes the separately measured precomputed CPU query encoding; do not report it as chat latency. A nonempty result for an unanswerable question may be relevant background, not proof the question can be answered.

## Reproduce locally (Linux)

Use Python 3.12, repository requirements `backend/requirements-mcp-sql.txt`, `psycopg[binary]==3.3.2`, `pypdf==6.21.4`, and an independent PostgreSQL 16/pgvector installation as in `evaluation/mcp_pgvector_smoke`. Start from repo root. Use an empty operator-owned scratch directory. No DSN is accepted: the test creates and stops its own isolated database on a random loopback port. Obtain the assets listed under `encoder/` in a separate environment; verify hashes before encoding. Never use this harness against a running user database.

```sh
E=evaluation/mcp_licensed_retrieval
# F contains copies of $E/frozen/{corpus-metadata.jsonl,versions.json,frozen_manifest.json,queries.jsonl}
# and the two exact local publisher files agra.pdf and training.pdf.
python "$E/frozen/rebuild_from_metadata.py" --directory "$F" --output "$F/corpus.jsonl"
PYTHONPATH=backend python "$E/run.py" prepare --fixture-dir "$F" --inputs "$WORK/inputs.json"
"$ENCODER_PYTHON" "$E/encoder/verify.py"
"$ENCODER_PYTHON" "$E/encoder/encode.py" "$WORK/inputs.json" "$WORK/vectors.json" --receipt "$WORK/encoder.json"
PYTHONPATH=backend python "$E/run.py" run --fixture-dir "$F" --inputs "$WORK/inputs.json" \
  --vectors "$WORK/vectors.json" --encoder-receipt "$WORK/encoder.json" --pg-bin "$PG_BIN" \
  --scratch "$WORK" --out "$WORK/results.json"
```

Do not use `python -O`: this evaluation uses assertions to verify consistency. To compare outcomes across runs, compare per-question ranked/packed ID lists, not timing fields. Production web and default MCP retrieval behavior are unchanged.

## Observed diagnostic

| Method | Any designated support @1 | Any @5 | All groups @5 | All groups after pack | Groups found @5 | MRR@5 |
|---|---:|---:|---:|---:|---:|---:|
| BM25 | 11/23 | 18/23 | 11/23 | 10/23 | 18/34 | .5870 |
| MiniLM | 5/23 | 16/23 | 9/23 | 6/23 | 18/34 | .3964 |
| RRF hybrid | 9/23 | 21/23 | 12/23 | 9/23 | 21/34 | .5790 |

Hybrid found more *somewhere in the first five*, but did not beat BM25 for the packed, all-required evidence endpoint. Ten questions required multiple support groups. Of these, dense returned complete evidence for two at five (one within-paper and one cross-paper), while BM25 and hybrid returned none. **None of the three methods retained full evidence after packing on any of these ten questions.** There is no basis here to claim universal superiority.

The known-absent explicit DOI returned empty in all methods; the other three insufficient-evidence questions returned potentially related passages, not answers. Search/fetch never called a generator. A second full encoding and separately initialized PostgreSQL session reproduced all 81 ranked and packed ID lists and identical vector file bytes; 471 actual SDK tool calls per run. This tests replay and fidelity, not statistical significance. [Observed IDs, per-question and aggregate metrics](observed.json).
