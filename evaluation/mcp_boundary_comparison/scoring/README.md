# Frozen V1 geometry scorer (metadata only)

**This is strict source-coordinate coverage, not semantic question answering,
expert correctness, citation support, or an empirically winning retrieval
strategy.** The code was written and tested before reading any V1 ranking or
new candidate blocks. It can be used on the fixed A0 bank in other independently
frozen retrieval studies, but scores remain specific to their label sets.

## Definitions

Both reviewers are evaluated independently and all alternatives retain original
reference IDs. No label is rewritten to suit a corpus arm, section boundary,
fixed-width chunk or query strategy. The author and source-only independent
review have different claim definitions and denominators. They must not be
merged, averaged into "ground truth", or used to select a winner after seeing
results. Reviewers are AI, not independent human subject-matter experts.

A span is keyed by **paper, exact PDF SHA256, one-based physical page, exact
canonical normalized page SHA256, zero-based half-open Unicode interval**. A
different paper/version/page cannot supply coverage. A conflicting page
normalization for a fixed paper version/page is rejected; one missing character,
including whitespace, prevents full coordinate coverage of a range.

* Split all required ranges at required/candidate interval endpoints to build
  weighted disjoint atoms. Union bits cover atoms only if the fetched original
  source interval completely contains them. This counts overlap once, including
  adjacent snippets jointly covering one range, without requiring a single
  chunk ID to match. No fuzzy lexical match, page-only partial credit, or
  normalization beyond the frozen exact PDF extraction is performed.
* An alternative is an AND of its constituent source ranges. A group is an OR
  of independently authored alternatives, and a complete question requires
  every group. The per-group output includes the exact original reference
  IDs for each alternative, with number of required/covered Unicode characters.
  This preserves full/short alternatives and their different lengths.
* Unique-character coverage is the covered fraction of the **union of all
  required intervals in all alternatives**, irrespective of how many groups
  use the same characters. It need not be 100% when an OR-satisfied question
  is already complete. The second fractional metric is the mean across groups
  of the best alternative's intersected characters divided by that
  alternative's unique character length; within a group the alternative's
  actual character lengths weight this fraction, and across groups each has
  equal weight. Neither fractional metric is interchangeable with completeness.
* Positive questions receive full pool, retrieved Top5, delivered and
  recomputed rank-order scores. The source insufficiency controls are
  **NOT_APPLICABLE** for positive coordinate completeness; we report
  whether a run returned a nonempty delivery, not infer fabrication or
  conclude that retrieved boundary explanations are incorrect.
* A pool may completely contain an answer's reference coordinates but still
  be incapable of covering them within the declared span/character budget.
  The budget oracle deduplicates equivalent masks (lowest cost), drops
  noncontributing and exactly dominated masks, restricts itself to <=512
  distinct relevant masks, and runs a suffix-union-pruned depth-first search.
  YES has a witness, NO is proven by missing pool support or exhaustive
  pruned search. A hard work bound (default 200,000 state/inspection steps)
  yields INDETERMINATE; it is not a NO result. The cost is sum of snippet
  lengths, including overlaps between separately delivered spans, not
  deduplicated coverage. The witness is not a deployable algorithm or
  guarantee that a human can understand the assembled text.
* Actual ranked and delivery IDs must map uniquely to approved bank aliases.
  The delivery must be a rank-ordered subset and fit the declared span and
  character ceilings. Recomputed rank-order packing skips an item if it
  would exceed the remaining budget, then continues. Any mismatch is
  reported independently from actual delivery. Missing/failed execution is
  not silently treated as an ordinary no-hit and is tracked separately.

A semantically sufficient nearby paraphrastic passage may fail strict range
coverage. Physical PDF extraction can reorder numbers, tables and symbols,
and a contiguous reference may straddle an explicitly excluded block.
Such source/permission and representation limits are legitimate outcomes
rather than an excuse to add corpus text or tune scoring. Separate blind
content reviews can examine semantic equivalence later, but do not change
these preregistered coordinates or scores.

## Inputs, no original text

`make_pages.py` (requires pypdf 6.21.4) reconstructs a canonical page receipt
from separately authorized, exact local PDF copies using locked T2 source
edition metadata SHA 001d0f70...; `canonical-pages-six.json` has 155 pages and
SHA a614378c92c4606d770cbb75f32e9d224fdf11b6633b3278c497212dcafdab52.
No raw source content is emitted. This is the original-six source sidecar,
not an approval decision or a substitute for upstream verification of actual
excerpt text hashes and authorization.

The remaining scorer uses pure Python stdlib. Every bank, identity map and
wire receipt supplied to the CLI is hash-pinned by a separately verified
metadata manifest; its SHA is required at entry. Exact source label pins
are constants in the evaluator. Inputs from upstream remain responsible for
before-ranking corpus membership review, span-hash validation, and genuine
runtime execution receipts—hash checking here doesn't establish those facts.

Canonical bank JSONL fields:
`id, paper, edition, physical_pdf_page, normalized_page_sha256, start_char,
end_char, span_sha256, char_cost`. Existing approved-v1 bank adapter instead
uses `id,paper,edition,page,start_char,end_char,sha256`, with optional
`normalized_page_sha256,char_cost`; default cost is the exact Unicode
length iff verified wire text is precisely that normalized original range.
Page hash sidecar JSON array:
`paper,edition,physical_pdf_page,normalized_page_sha256,normalized_chars`.
Identity-map JSON array `[{public_id,approved_id},...]`, complete and
bijective within each arm.
Wire JSONL fields:
`arm,method,id,query_sha256,status,public_top5_excerpt_ids,
public_packed_excerpt_ids,public_packed_chars,public_search_calls,
public_fetch_calls,public_search_ms,public_fetch_ms`.
The query hash is SHA256 of the frozen question UTF-8 string. All rows must
match the explicit planned arm/method/question Cartesian product.

The manifest uses the following shape (placeholder digests are not accepted):

```json
{
  "pages_sha256":"<digest>", "rows_sha256":"<digest>",
  "banks":[
    {"arm":"A0", "schema":"approved-v1", "bank":"a0.jsonl",
     "bank_sha256":"<digest>", "id_map":"a0-map.json",
     "id_map_sha256":"<digest>"}
  ],
  "plan":[{"arm":"A0","method":"bm25"}],
  "protocol":{"k":5,"max_count":3,"max_chars":2400,
              "max_nodes":200000,"success_status":"ok"}
}
```

Run full arms A0/A1/B and any 640-character segmentation sensitivity as
distinct arm identities, all using the same scorers and budgets. Do not pool
their results or change the denominator; if the sensitivity actually changes
the delivery budget, it requires a separate manifest and run with that
explicit parameter rather than claiming equal budget.

```sh
python evaluate.py --questions ../questions/questions-frozen.jsonl \
  --origins ../questions/origins.json \
  --author ../questions/source-qrels-candidate.json \
  --independent ../independent/source-qrels.json \
  --pages canonical-pages-six.json --manifest /private/approved-run.json \
  --manifest-sha256 '<verified SHA256>' --rows /private/paired-wire.jsonl \
  --output /private/new-scored-receipt
```

The output directory must be new. Per-query CSV, summary CSV and scored JSON
carry only span IDs, labels, counts/costs and timings. This evaluator performs
no retrieval or provider call.

## Tests before any ranking unblinding

```sh
python -m unittest discover -s . -p 'test_*.py' -v
```

18 synthetic unit cases, including 250 randomly generated small exact
exhaustive oracle comparisons. Tests include 1-character gap, overlap
deduplication, multi-interval conjunction, alternatives, page/source/version,
budget failure, work limit, rank-order checks, two reviewer schemas, runtime
ID bijection and missing/wrong/operational-failure receipts. Independently
reconstructed six exact local PDFs and validated both reviewer adapters'
page identities (10 questions each); no semantic ranking is part of this
receipt.
