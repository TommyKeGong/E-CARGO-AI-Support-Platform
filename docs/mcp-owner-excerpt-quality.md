# Full owner corpus retrieval quality diagnostic — 2026-12-30

## Why this experiment

The actual owner Codex trial showed that hitting the correct physical page
is not enough under a four-by-520-character excerpt budget. On LX3 the
model retrieved the target page but none of two available reviewed anchors
were inside the fetched snippets. The independent owner corpus remained
complete: 26 documents, 714 physical pages and 1650 local spans. Prior
TASE severe extraction was repaired by explicit OCR. The V2 SQLite audit
found 110 pages with 810 flagged control/private-use/replacement characters
in total, no page at or above 1% flagged characters (the TASE digit-only
failure was a separate indicator). Therefore no blanket OCR rewrite was
justified: it risks formula/table/locator fidelity.

## Experimental protocol

Same actual frozen local owner corpus, unchanged exact snapshot and source
identities; no GPU, model generation, embedding load, external article
transfer or new server. Same top 5 retrieval list, simulated first 4 exact
fetches, each at most 520 characters and total at most 2080. This is a
retrieval proxy, not an end-to-end model answer test.

19 existing, previously exposed English diagnostics: six exact
monograph target-page cases (BQ); six distinct previously reviewed local
paper cases with 12 available exact normalized anchors (LX); an additional
seven natural-book frozen page-labelled cases (NB/NC). The additional
seven were not used to set candidate parameters; they are separate
historical questions, not a freshly blinded expert holdout. 23 target
physical pages in total. All cases matched exact source edition review.

First protocol: current whole-span BM25 + existing short clip vs fixed
IDF-weighted term coverage clip on the same candidates vs direct BM25
over word-aligned 520-character windows with 260-character stride.
Second: independently verify whole physical pages by stitching exact
stored overlapping spans and comparing the original page SHA-256.
Reconstruct only exact matches, and generate fixed 520-character windows
on those pages. Evaluate full-page lexical rank selecting best short
window; equal reciprocal-rank fusion (k=60, no weight tuning) of page
rank and best-window-induced page rank; and equal page/window rank
fusion allowing different windows on one page but suppressing >50%
overlap relative to the shorter window. These later comparisons were
exploratory after the first result, not an independent confirmatory test.

## Observed quality — no release

| Method | Any target page /19 | All target pages /19 | Target pages /23 | Paper anchors /12 | Complete anchor questions /6 |
|---|---:|---:|---:|---:|---:|
| current whole-span BM25/clip | 10 | 9 | 10 | 5 | 2 |
| IDF weighted clip (same ranks) | 10 | 9 | 10 | 5 | 2 |
| direct short-window BM25 | 12 | 11 | 12 | 4 | 1 |
| page BM25 / short-window | 11 | 10 | 12 | 4 | 1 |
| equal page/window rank fusion | 13 | 12 | 13 | 4 | 1 |
| equal page/window rank fusion, nonoverlap | 11 | 10 | 11 | 4 | 1 |

- All 714 reconstructed pages exactly matched their original page digest.
  No conflicting overlaps, held pages or inferred missing whitespace; 9,649
  distinct exact short windows from pages, versus 10,322 from the original
  overlapping spans. This is a sound reusable derived representation,
  not a change of source pages, authority or original SQLite bytes.
- Equal page/window RRF gave the highest physical-page recall: three
  paired page wins and no losses, but one anchor loss. The strongest
  page score is not the strongest actual evidence score. LX3's short
  excerpts still missed both available anchors. The IDF clip had no
  paired page/anchor improvement. Nonoverlap selection did not fix it.
- Whole-span median query times approximately 0.27–0.33s across cohorts;
  page/window options about 0.56–0.66s. No statistical significance or
  semantic correctness reported. Unknown DOI yielded nothing, precise
  book DOI remained source-only; arbitrary private principal denied.
- Promotion decision: **no-go**. Preserve current tested owner-Codex and
  remote runtime behavior. Page representation is a candidate input to
  a future hierarchical or semantic retrieval system after separate
  independent validation; do not deploy a page-only improvement that
  loses exact source anchors.

## Next practical improvement

Gather a small independent, pre-reviewed nonformula question set with
exact answers and alternative evidence spans/anchor groups (not merely
page hits, no retuning on these 19). Then compare a mainstream lightweight
query rewriting / semantic reranking method and explicit evidence selection
using identical source and transfer constraints. Evaluate retrieved,
packed and cited exact evidence separately from expert answer support.
The existing Windows RAM guard remains in force; no new model or large
encoder started. If/when the actual remote owner OAuth/HTTPS account and
hosting scope are approved, the standalone no-SQL package remains the
deployment candidate. The future AWS/QR onboarding is independent of this
diagnostic, and no cloud transfer or provisioning has occurred.