# Six-source corpus vs rank vs pack audit (metadata-only)

## Scope and method

Read-only independent arithmetic over five archived scored JSONs, pinned in
audit.py, no re-label, raw questions, qrels, rankings, PDFs or answer-body
inspection. Distinguish studies: P1, P1S, R1 evaluated five editions /315
passages; P2/T2 six editions /384. P2 positive family evidence analysis
restricts the sixth source, whereas T2 open queries search the six-edition
eligible pool, R1 is within known DOI source, and P1S only sees a pooled panel.
They are not equivalent tasks, and no combined proportion is reported.

For each group or complete answerable question/family, a mutually exclusive
observed waterfall is [not credited in entire approved pool, available but
not Top5, Top5 but not packed, served in pack]. Each sums to the original
required denominator. This is nested evidence-set accounting rather than
causal error classification. In particular, a Top5-stage miss may be
structural when >5 passages required even under hindsight, and a packing-stage
miss may be budget-infeasible. Distinguish global oracle ceilings from actual
retrieved/selected evidence. P1S uses entire reviewed panel instead of full
pool; uncredited panel support is **unknown elsewhere**, not corpus absence.
All labels are frozen AI judgments, not exhaustive/expert/human gold, and
controls are not answer generation/abstention measurements.

## Non-overlapping group waterfall

| Study / reference | Method | Required | Pool gap | Top5-stage gap | Pack-stage gap | Served |
|--|--|--:|--:|--:|--:|--:|
| T2 author | BM25 | 23 | 14 | 4 | 0 | 5 |
| T2 author | Dense | 23 | 14 | 5 | 1 | 3 |
| T2 author | Hybrid | 23 | 14 | 5 | 1 | 3 |
| T2 independent | BM25 | 24 | 14 | 5 | 0 | 5 |
| T2 independent | Dense | 24 | 14 | 6 | 1 | 3 |
| T2 independent | Hybrid | 24 | 14 | 5 | 2 | 3 |
| P1 frozen exact | BM25 | 24 | 3 | 17 | 0 | 4 |
| P1 frozen exact | Dense | 24 | 3 | 18 | 0 | 3 |
| P1 frozen exact | Hybrid | 24 | 3 | 18 | 0 | 3 |
| P2 semantic N0/N1 (same) | BM25 | 11 | 5 | 6 | 0 | 0 |
| P2 semantic N0/N1 (same) | Dense | 11 | 5 | 4 | 1 | 1 |
| P2 semantic N0/N1 (same) | Hybrid | 11 | 5 | 6 | 0 | 0 |
| R1 both wrappers raw/normalized (same) | BM25 | 17 | 3 | 7 | 1 | 6 |
| R1 both wrappers raw/normalized (same) | Dense | 17 | 3 | 6 | 2 | 6 |
| R1 both wrappers raw/normalized (same) | Hybrid | 17 | 3 | 5 | 1 | 8 |

P2 sums family-weighted groups, P2-02/03 not independent questions. Strict
position criterion yields 0 of 18 original nominated spans in approved
independently screened units, 0/11 complete claim groups; whitespace-only
sensitivity 2/18 spans still zero complete groups. These are geometric
criteria, NOT proof of zero semantic evidence. P2 broad-to-narrow target
discovery is not a matched treatment, and broad target presence is not claim
support. R1 both wrappers means both agree, not 32 independent questions;
wrapper-mean group hits/packed for BM25 7/6, Dense 8/6.5→8/6,
Hybrid 9/8.5→9/8. Thus normalization consistency does not guarantee quality.

P1S panel-only, both graders jointly credited, n=24:

| Method | Uncredited entire panel (not corpus gap) | Panel-supported not Top5 | Top5 not pack | Pack |
|--|--:|--:|--:|--:|
| BM25 | 15 | 1 | 2 | 6 |
| Dense | 15 | 2 | 1 | 6 |
| Hybrid | 15 | 2 | 1 | 6 |

Each rater separate: entire panel/union 11 A and 9 B groups; actual Top5
A=(8,7,8), B=(8,7,7); actual pack A=(6,6,7), B=(6,7,6), ordered BM25/dense/hybrid.
Both=(8,7,7) and (6,6,6); either=(8,7,8) and (6,7,7). The retrieved union
(larger budget) supports 9 agreed groups and two complete questions. This
re-review shows semantic alternatives omitted by original sparse P1 labels;
DO NOT recompute/retroactively adjust original P1 or claim revised full-pool
coverage. P1 pack group loss zero in exact labels, but P1S found genuine
within-panel pack losses under both graders.

## Complete families and fixed budget ceilings

| Study / reference | Method | Required | Pool gap | Top5-stage gap | Pack-stage gap | Served |
|--|--|--:|--:|--:|--:|--:|
| T2 author | BM25 | 12 | 8 | 2 | 0 | 2 |
| T2 author | Dense | 12 | 8 | 3 | 0 | 1 |
| T2 author | Hybrid | 12 | 8 | 3 | 0 | 1 |
| T2 independent | BM25 | 12 | 7 | 3 | 0 | 2 |
| T2 independent | Dense | 12 | 7 | 4 | 0 | 1 |
| T2 independent | Hybrid | 12 | 7 | 3 | 1 | 1 |
| P1 exact | all 3 | 9 | 3 | 6 | 0 | 0 |
| P2 semantic N0/N1 | all 3 | 5 | 3 | 2 | 0 | 0 |
| R1 both wrappers raw/normalized | BM25 | 16 | 3 | 7 | 1 | 5 |
| R1 both wrappers raw/normalized | Dense | 16 | 3 | 6 | 1 | 6 |
| R1 both wrappers raw/normalized | Hybrid | 16 | 3 | 5 | 1 | 7 |

P1 full-pool exact-label complete6/9, full pool Top5 oracle4/9, pack
oracle3/9: of the six complete-pool observed Top5 failures, two are
structurally impossible under this exact-label Top5 cap and four globally
Top5-feasible but not actually retrieved. Three of six complete-pool
questions are structurally unable to complete 3/2400 under frozen labels.
P2 semantic full pool2/5, oracle Top5 2/5 and pack1/5; three pool misses and
two feasible Top5 misses. R1 13/16 complete pool and all 13 globally
oracle-feasible under Top5 and pack. P1S both-rater panel complete2/9; each
method Top5 complete1/9, BM25/hybrid pack1/9, dense pack0/9, but global
feasibility is unknown.

T2 actual full-pool oracle pack author4/12 (9/23 groups), independent5/12
(10/24 groups). All positives locate the target source in actual Top5 for
each mode, yet pack complete only 1–2/12. Separate internal K5/10/20
hindsight budget-feasible complete counts:
- author BM25 2/2/2, Dense 1/2/2, Hybrid 1/2/3;
- independent BM25 2/3/3, Dense 1/3/3, Hybrid 2/3/4.
Each triple is counts /12 for different depth ceilings, not improvement
from changing served budget. Actual public search/fetch stays Top5/fetch5
and rank-order whole-passages 3/2400; K20 is internal diagnostic,
label-aware affordable upper bound, not deployable selector. Paired
both-reviewer descriptive agreement retains new achievable Hybrid cases
T201/T210, while T203 is independent-only. Pool gaps are roughly 58–67%
of positive families in T2, so new authorized source/range evidence can
have higher leverage than additional depth alone. P1/R1 reveal distinct
rank-stage gaps; P2 source-specific segmentation misses. Prioritization is
conditional on study and rights, not a claim of overall quality or novelty.

## Exact six-source restoration prerequisites

Current publisher notices rechecked CC BY (historical manifest CC BY4.0),
but no PDF downloaded or rendered by this audit. Read-only SHA-only check
of the six already restored expected local paths at 11:54:54Z verified 6/6
historical edition bytes. This is a prereq only; no new content-derived
span IDs or ranking were computed. source-recovery.json records 384/384
metadata cross-consistency and original pinned source/page/span hashes;
pdf-byte-presence.json records current exact byte check separately.
Current publisher URL may serve changed bytes; reject unless exact SHA matches.

| Source (# spans / physical pages) | Publisher / exact recovery entry | Exact SHA256 |
|--|--|--|
| AGRA 107 /35 | [article](https://www.mdpi.com/2076-3417/16/20/10298), [updated PDF](https://www.mdpi.com/2076-3417/16/20/10298/pdf), [version notes](https://www.mdpi.com/2076-3417/16/20/10298/notes) | 758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14 |
| Training 46 /16 | [article](https://www.mdpi.com/2075-5309/13/2/482), [PDF entry](https://www.mdpi.com/2075-5309/13/2/482/pdf) | c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3 |
| Privacy 48 /33 | [article](https://www.mdpi.com/2227-7390/10/10/1675), [pinned publisher CDN](https://mdpi-res.com/d_attachment/mathematics/mathematics-10-01675/article_deploy/mathematics-10-01675.pdf) | aa97a57e7f6bd7002dace816e49303ed0a7b436fc73f06f593dc4fe14384625a |
| Maintenance 64 /25 | [article](https://www.mdpi.com/2076-3417/13/22/12483), [pinned publisher CDN](https://mdpi-res.com/d_attachment/applsci/applsci-13-12483/article_deploy/applsci-13-12483.pdf) | f90dcdd6b50a2faf09bd623d8ac7b841ef024a499dda73672da487f3b8367dfc |
| Offload 50 /31 | [article](https://www.mdpi.com/2079-9292/13/2/313), [updated V2 CDN](https://mdpi-res.com/d_attachment/electronics/electronics-13-00313/article_deploy/electronics-13-00313-v2.pdf), [notes](https://www.mdpi.com/2079-9292/13/2/313/notes) | eb7b903406b28c4a9e2a6d3e60c1381af7247532936667ee7f1339540cb5da5a |
| GMRACCF 69 /15 | [article](https://www.sciopen.com/article/10.26599/TST.2023.9010145), [pinned publisher PDF](https://www.sciopen.com/local/article_pdf/10.26599/TST.2023.9010145.pdf) | 774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167 |

AGRA updated record Oct25 2026, excluded 34p original CDN hash b1bb0e91...
Offload updated record Jan11 2024 16:19 CET, exclude Jan10 original 32p
9a94b597...; exact old training/privacy/maintenance metadata dates in
source-recovery.json. GMRACCF published online 2024-09-11, TST 2025
30(1), printed247–261. Source licenses do not equal operator external
recipient approval; no external/production release authorized.

Extraction: historical Python3.12.16, PYTHONHASHSEED=0, pypdf6.21.4,
cryptography51.0.1, **fonttools, pillow, charset-normalizer absent**.
GMRACCF X1 strict receipt reports 15/15 normalized page,12/12 referenced
pages,69/69 spans; system optional parser profile mismatched. Use private lean
venv, do not hide modules or change system libraries. One-based physical
page, zero-based half-open Unicode positions, exact UTF-8 hash. Default
pypdf extract_text(), join lower-case hyphen-linebreak, NFKC, collapse
whitespace only; no OCR, equation repair, trim or alternative extractor.
Verify X1 before bank.py, then bank exactly384, sorted IDs hash
0c92b4a0830a4a12c70501585e1d3120eb8672232c024dcb6e7c9742a7695611.
All metadata and full-page hashes/offsets must match; do not substitute a
changed PDF or source scope. bank.py reconstructs content in memory and does
not authorize external transfer. Do not print Evidence values.

If actual retrieval replay separately authorized, exact native PG16.16 /
pgvector0.8.7, MCP2.4.1 and archived lexical dependency manifest; dense
uses pinned official FP32 ONNX multilingual-MiniLM revision
e8f8c211226b894fcb81acc59f3b34ba3efd5f42, 384D,128 tokens, mean pool/L2,
CPUExecutionProvider, onnxruntime1.24.2/tokenizers0.22.2/numpy2.2.6,
official exact asset hashes in model-file-manifest.json. Do not claim
PyTorch equivalence or use lexical score as embeddings. No current model
downloads or inference conducted by this audit.

## Reproduce without any corpus text

From separate directory:

    python -B audit.py --repo /path/to/recovered-repo --out new-observed.json
    python -B verify_manifest.py --repo /path/to/recovered-repo --out new-sources.json
    python -B check_pdf_bytes.py --repo /path/to/recovered-repo --out new-pdf-prereq.json

Byte check only reads explicitly known approved paths, computes digests without
PDF parsing and exits2 on missing/mismatch. Audit/manifest scripts verify all
frozen input hashes and refuse overwriting result. Reconstruction/reranking
is separate, not performed here. No old labels/metadata changed.
