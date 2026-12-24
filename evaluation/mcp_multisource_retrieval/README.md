# E3.1: independent multi-source evidence retrieval diagnostic

**Result:** no tested policy satisfies the preregistered replacement rule. A modest packed-evidence advantage for the fixed MMR comparator is not a general retrieval or answer-quality improvement. No production behavior changed.

## Frozen sources and setup

[Metadata-only fixture and rights](frozen/README.md) · [frozen protocol](protocol.json) · [first/repeat comparison](results/observed.json) · [aggregate CSV](results/summary.csv) · [per-question CSV](results/per-question.csv).

This test uses 265 individually screened excerpts from four licensed scholarly articles, including 112 new passages and the unchanged 153 E2 excerpts as distractors. The 24 new answerable non-formula English questions (12 single-group, five same-paper, seven cross-paper) and four insufficient-evidence controls were frozen by a separate dataset preparer before observing retrieval. There are 43 designated evidence groups. The groups are non-exhaustive and not expert reviewed. E2 question labels were not used for retrieval or E3 scoring.

Exactly four separately obtained CC BY 4.0 publisher PDF editions are required:

| Local filename | Publisher, DOI, edition | Physical pages | SHA-256 |
|---|---|---:|---|
| `privacy.pdf` | Liu, Zhu & Chen (2022), [10.3390/math10101675](https://www.mdpi.com/2227-7390/10/10/1675), PDF VoR 2022-05-13 ([version history](https://www.mdpi.com/2227-7390/10/10/1675/notes)) | 33 | `aa97a57e7f6bd7002dace816e49303ed0a7b436fc73f06f593dc4fe14384625a` |
| `maintenance.pdf` | Wu et al. (2023), [10.3390/app132212483](https://www.mdpi.com/2076-3417/13/22/12483), PDF VoR 2023-11-18 ([version history](https://www.mdpi.com/2076-3417/13/22/12483/notes)) | 25 | `f90dcdd6b50a2faf09bd623d8ac7b841ef024a499dda73672da487f3b8367dfc` |
| `agra.pdf` | Sheng et al. (2026), [10.3390/app162010298](https://www.mdpi.com/2076-3417/16/20/10298), C2/E2 pinned publisher PDF | 35 | `758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14` |
| `training.pdf` | Yan et al. (2023), [10.3390/buildings13020482](https://www.mdpi.com/2075-5309/13/2/482), C2/E2 pinned publisher PDF | 16 | `c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3` |

The new PDFs' printed copyright notices explicitly license authors' material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Exact publisher downloads are recorded in [frozen/sources.json](frozen/sources.json); the two older sources are the exact [E2 fixtures](../mcp_licensed_retrieval/frozen/README.md). The publisher also served a 34-page variant of AGRA which was not used. **If the specified editions cannot be obtained, stop: do not substitute another PDF or web HTML**. A publisher's linked file under a DOI can change. Physical PDF pages and normalized offsets refer to the pinned bytes, not printed numbering or future editions. No paper body, PDF, vectors or weights are committed.

## Execution and same-budget protocol

All modes use the same authorized principal, 265 excerpt candidates, source identifier restrictions and identical queries. BM25 is existing lexical relevance (title, excerpt and identifiers). Dense uses the pinned upstream MiniLM FP32 ONNX 384-dimensional local encoder on the exact authorized excerpt, with 128-token truncation, masked mean pooling and normalization. PyTorch numerical equivalence is not established. Hybrid uses equal reciprocal rank fusion (constant 60). The two evaluation-only diversity comparators use that same hybrid ranking and first 20 candidates: deterministic source round robin and fixed relevance 0.7 / redundancy 0.3 MMR. No qrels, reference answers, or subquestion labels entered ranking. Round robin is not xQuAD, and neither comparator is an implementation of E-CARGO.

Shared budget: return at most five results and fetch at most those five; then keep whole passages in rank order under **three excerpts and 2,400 Unicode characters**. This character budget is not a token budget. Each tool call ran the actual official SDK TCP loopback against a scoped PostgreSQL/pgvector corpus. Every returned fetch was checked against the exact expected local text and metadata. The database is disposable PostgreSQL 16.16 / pgvector 0.8.7, using the same private loopback fixture mechanism as D2. No Qwen, external AI host, paid API, external generation or user database.

## Results

Denominators exclude the four controls unless noted. Any@1/5 means at least one designated support item; complete means all eligible designated evidence groups are represented. Group totals count 43 labeled groups rather than 24 questions. The oracle is computed **after** ranking, only over the same five returned passages, and chooses any subset satisfying the identical packing budget. It is a diagnostic upper bound, never an available retriever, and does not become answer accuracy.

| Method | Any@1 | Any@5 | All groups@5 | All groups packed | Same-top5 oracle packable | Groups@5 | Groups packed | MRR@5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BM25 | 13/24 | 16/24 | 12/24 | 9/24 | 12/24 | 21/43 | 18/43 | .5868 |
| Dense | 6/24 | 12/24 | 7/24 | 6/24 | 7/24 | 13/43 | 10/43 | .3368 |
| RRF hybrid | 10/24 | 12/24 | 9/24 | 8/24 | 9/24 | 16/43 | 14/43 | .4583 |
| Hybrid source round robin | 10/24 | 13/24 | 10/24 | 6/24 | 10/24 | 17/43 | 13/43 | .4562 |
| Hybrid MMR | 10/24 | 14/24 | 11/24 | 10/24 | 11/24 | 18/43 | 16/43 | .4792 |

For complete packed evidence by category:

| Method | Single (12) | Within paper (5) | Cross paper (7) |
|---|---:|---:|---:|
| BM25 | 7 | 2 | 0 |
| Dense | 5 | 1 | 0 |
| RRF hybrid | 6 | 2 | 0 |
| Source round robin | 5 | 1 | 0 |
| MMR | 8 | 2 | 0 |

One BM25 cross-paper query reached complete evidence in its five results but lost it in the three-passage pack; none of the other methods reached full cross-paper evidence at five. Thus a packer alone cannot recover missing supports. Among all 24 answerable questions, a post-hoc oracle over the *entire* frozen pool subject to the same packing budget finds 23 possible; C05 has four distinct required passage groups and therefore cannot be satisfied within a three-passage cap under these labels. This structural upper bound does not grant the system access to the labels.

The best simple primary comparator is BM25 (9/24). MMR gained M02 and P01 but lost P06 against BM25, net **one question** (+4.17 percentage points). It did not improve within-paper or cross-paper complete coverage and returned fewer designated groups overall. This pairwise effect and the small test set do not support a default replacement. Round robin performs worse after packing despite increasing top-five question completeness. The explicit unavailable DOI returned empty in every mode. The three other controls had candidate results; these are not validated answers or successful refusals.

### Independent replay

A second encoder execution generated 293 vectors (265 excerpts plus 28 queries), with the vector JSON byte-identical (SHA-256 `d389e0d1a47169c0e1a92b707db02d0d63645e0a4c2a9ada826b8ee0e38670b1`). A newly initialized independent PG cluster and SDK run reproduced all 140 query-method ranked IDs, packed IDs and diagnostic scores exactly. Two runs each had 28 searches and 135 fetches per method (163 calls × 5 methods = **815** actual tool calls), totaling **1,630** actual loopback tool calls. Both private clusters stopped; zero generation and external hosts. Timing fields intentionally are not expected to match, and ranking/fetch timings exclude precomputed encoder costs. These are reproducibility and retrieval diagnostics, not a full host/chat evaluation, semantic citation audit or new scientific advantage.

## Exact reproduction (Linux)

Use Python 3.12, the repository's MCP SQL requirements, `psycopg[binary]==3.3.2`, `pypdf==6.21.4`, and `numpy==2.2.6` in a dedicated evaluation Python environment. Use installed PostgreSQL 16 and matching pgvector as in [D2](../mcp_pgvector_smoke/README.md). Do not run with `python -O`; the runner uses assertions. Use a separate encoder environment as in [E2 encoder instructions](../mcp_licensed_retrieval/encoder/README.md), obtaining only the manifest's fixed official Apache-2.0 model assets. Keep all fixture PDFs, reconstructed text, vectors, model assets and outputs on an operator-owned private scratch volume outside Git. The two private fixture directories contain copies of metadata and exact PDFs:
- `$F2`: files from `evaluation/mcp_licensed_retrieval/frozen/`, plus agra.pdf and training.pdf.
- `$F3`: files from `evaluation/mcp_multisource_retrieval/frozen/`, plus all four PDFs.
- `$ENCODER_DIR`: independent local copy of the E2 encoder scripts and verified assets, with `$ENCODER_PYTHON` its Python interpreter.
- `$WORK`: empty authorized scratch directory; `$PG_BIN` is the local private PostgreSQL bin path.

From repository root, with the dedicated SQL environment active:
```sh
E2=evaluation/mcp_licensed_retrieval
E3=evaluation/mcp_multisource_retrieval

python "$E2/frozen/rebuild_from_metadata.py" --directory "$F2" --output "$F2/corpus.jsonl"
# Automatically writes both full and new-only source corpus; verifies exact
# hashes, frozen original E2 distractors, every PDF, offset and passage SHA.
python "$E3/frozen/rebuild_from_metadata.py" --directory "$F3" \
    --output "$F3/corpus.jsonl" --new-output "$F3/new-corpus.jsonl" > "$WORK/rebuild.json"

PYTHONPATH=backend python "$E3/run.py" prepare --e2-dir "$F2" --e3-dir "$F3" \
    --inputs "$WORK/inputs.json"
"$ENCODER_PYTHON" "$ENCODER_DIR/verify.py"
for run in first replay; do
    "$ENCODER_PYTHON" "$ENCODER_DIR/encode.py" "$WORK/inputs.json" "$WORK/$run-vectors.json" \
         --receipt "$WORK/$run-encoder.json"
    PYTHONPATH=backend python "$E3/run.py" run --e2-dir "$F2" --e3-dir "$F3" \
         --inputs "$WORK/inputs.json" --vectors "$WORK/$run-vectors.json" \
         --encoder-receipt "$WORK/$run-encoder.json" --pg-bin "$PG_BIN" \
         --scratch "$WORK" --out "$WORK/$run-receipt.json"
done
cmp "$WORK/first-vectors.json" "$WORK/replay-vectors.json"
python "$E3/aggregate.py" --first "$WORK/first-receipt.json" \
    --replay "$WORK/replay-receipt.json" --frozen "$F3" --output "$WORK/summary" \
    --rebuild-receipt "$WORK/rebuild.json"
```
The pinned runner does not accept a DSN. Its test harness creates and stops a fresh protected loopback database each time. The aggregation program refuses a replay mismatch, checks all metadata-only packing/scoring again, and computes the top-five and entire-pool oracle diagnostics post hoc. Raw ID-only receipts are preserved [first](results/first-receipt.json) and [replay](results/replay-receipt.json).
