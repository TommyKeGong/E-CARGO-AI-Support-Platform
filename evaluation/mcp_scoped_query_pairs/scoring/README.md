# R1 paired source-wrapper scoring (independent AI labels)

A negative quality result with improved consistency. Sixteen short English question families over five exact, previously approved local editions were labeled before any rankings were available. Each family has the same meaning in two DOI wrapper formats (A/B); these are **16** semantic units, not 32 independent samples. All 315 approved excerpts were reviewed article by article, and relevant original PDF pages were checked. The labels use alternative semantic evidence groups; IDs inside an alternative must all be found, alternatives OR. They are not exhaustive, expert-reviewed or human gold. No generated answers or model evaluation occurred.

All sixteen questions are supported in the underlying source PDFs. Thirteen are complete in the approved excerpt pool and all thirteen have an oracle-feasible witness under five retrieved/three packed passages and 2400 Unicode characters. R08 has one missing group; R14 and R15 are unavailable in the approved excerpts despite full-paper support. Thus failed retrieval of these three does not by itself indicate a bad ranking.

## First frozen score

All 192 quality rows passed the required source scope, exact-query/core normalization, metadata integrity, fetch, and budget checks. All 96 within-wrapper raw/normalized scope pairs match. The independent score reads wire evidence aliases/metadata, not source bodies. “Both” requires complete designated groups in both wrappers; “mean” averages A/B complete indicators per family before averaging across families.

| Method | Top5 both (/16) raw→normalized | Packed both (/16) raw→normalized | Packed paired mean (family equivalents /16) |
|---|---:|---:|---:|
| BM25 | 6→6 | 5→5 | 5→5 |
| Dense | 7→7 | 6→6 | 6.5→6 |
| Hybrid | 8→8 | 7→7 | 7.5→7 |

For the 13 pool-complete families, Top5 both is unchanged at 6/13, 7/13, 8/13 for BM25, Dense, Hybrid; packed both also unchanged at 5/13, 6/13, 7/13. Packed paired means are 5→5, 6.5→6, 7.5→7 family equivalents, respectively, with denominator 13. Top5 paired means equal both counts in all conditions. Among 14 available required groups, Top5 hits in both wrappers are unchanged at 7, 8, 9; packed paired group mean counts are 6→6, 6.5→6, 8.5→8. The two missing-pool questions and R08 missing group are not automatically counted as retrieval/packing failures.

- Top5 ordered-rank A/B consistency: BM25 16/16→16/16, Dense 2/16→16/16, Hybrid 3/16→16/16. Packed ordered IDs: 16/16→16/16, 6/16→16/16, 9/16→16/16. This measures representation sensitivity, not semantic generation.
- All Top5 family outcomes tie. BM25 packed outcomes tie for all 16 families. Dense packed family-level A/B pass counts improve R16 1→2 and regress R04 2→0, 14 ties; Hybrid regresses R04 1→0, 15 ties. R04 evidence still appears in Top5 but slips beyond the packed three. The associated consistency improvement can make both wrappers uniformly wrong as well as uniformly right. No default ranker change is recommended from this sample.
- R08’s available group is retrieved by each method; BM25/Hybrid retain it, Dense loses it in packing. R14/R15 have no approved supporting passage.
- 18/18 functional control families passed per method: 10 using only five approved real sources, 8 using separately isolated fictional DOI/ISBN fixtures. C13 negated-single case evaluates preserving original resolver behavior only, not claiming semantic understanding; the candidate does not broaden or strip it. No outside account, provider or production change.
- This is a within-source, small-sample diagnostic on a shared five-paper pool. It does not show improvement to scholarly answers, cross-document retrieval, an alternative model family, or scientific novelty.

## Schema-only adaptation and replay

The frozen `score.py` SHA is `b03f2acca691ecd319659ca747942b2e58c2b9e74308c5ead04af26e1ad154e7`; `qrels.json` SHA `98663843a0e5c882b745cc20a482ccf59cbb2fa8d8117150befe2c97a7ba941e`. These remain byte-identical to the pre-ranking originals. The original CLI expected all 108 control rows in one receipt, but the runner keeps 60 real and 48 synthetic control rows in separate receipts. Its first direct invocation therefore failed closed at the functional grid, before writing any score file. The separate `score-v2-adapter.py` SHA `c74642b7141be43f927da8f8385bf35ee3652b420d398dfade28a24e1eb65169` uses the unchanged original control logic on each separately authorized suite and merges counts and details; it does not change quality scoring, threshold, aliases or qrels.

As a separate verification, a private derived 108-row input combined the untouched real and synthetic receipts only for controls, SHA `33c6e4661af4baa09a44dd3ad2dca8e9d1c5568bde89e0d0f11406dee05636e8`; the unchanged original scorer produced SHA `e4b13a6cd85bf1dce5b15745a81cc101c6b3ce68157d608b0f4768928508bd7e`. Every method result and each control passed/count/details was exactly equal to the adapter result. Only input/source receipt metadata differs. Original receipts were not overwritten; the combined input was not published or used for ranking.

Run from repository root, Python 3.12 standard library only:

```sh
python evaluation/mcp_scoped_query_pairs/scoring/score.py --selftest \
  --controls evaluation/mcp_scoped_query_pairs/functional-controls.jsonl \
  --synthetic-control-receipt evaluation/mcp_scoped_query_pairs/synthetic-controls-observed.json
python evaluation/mcp_scoped_query_pairs/scoring/score-v2-adapter.py \
  --frozen-score evaluation/mcp_scoped_query_pairs/scoring/score.py \
  --synthetic-wire evaluation/mcp_scoped_query_pairs/synthetic-controls-observed.json \
  --qrels evaluation/mcp_scoped_query_pairs/scoring/qrels.json \
  --metadata evaluation/mcp_academic_scope/approved-315-metadata.jsonl \
  --families evaluation/mcp_scoped_query_pairs/families.jsonl \
  --queries evaluation/mcp_scoped_query_pairs/queries.jsonl \
  --controls evaluation/mcp_scoped_query_pairs/functional-controls.jsonl \
  --wire evaluation/mcp_scoped_query_pairs/ranking-first.json \
  --output /your/new/path/score.json
```

First actual wire SHA `cdf9a85a09e617b2546b9141f109d0d2295739126cbbfa0fcb2bdf0fb3f041a8` and separate synthetic wire SHA `2478b96c37a40faaaf5dca67b53beae1c696f5321080d54b09cdc2d135744e23`; first adapted score SHA `b172a29884663d74169d21f62b46fd9d12e7032ef41c3f520465c94eda61959f`. All scores contain only question IDs, labels, metadata and reviewer paraphrases, not article body text.

The second actual wire is byte-identical to the first and the independently rescored replay is byte-identical to the first score (see `replay-receipt.json`). `family-summary.csv` contains all 48 method × family comparisons, with A/B top5 and packed complete flags, ordering and evidence-effect stability, group counts and packed pass-count delta. A group pair count is a descriptive sum over two wrapper presentations, not two independent observations.
