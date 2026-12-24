# V2 frozen strict geometry metrics

This is the preregistered machine scoring core, evaluated on synthetic fixtures
before receiving real queries, qrels or rankings. Uses stdlib and the pinned
V1 strict coordinate implementation (bounds.py SHA 11db54ef02870616448ad33cf4af6064e38b08f58540d3b64883d8aed10f4ee6).
No model inference. The author examined V2 cut geometry solely as the prior
independent editor; does not participate in V2 question creation or evidence
judgment. All actual receipt adapters must be independently pinned and reviewed
after authors and wire runners freeze their own inputs.

* 37 parents and 74 children per arm, identical character totals and original
  intervals; geometry bank validator requires two nonoverlapping adjacent
  children of length 70–400 per arm per parent. Exact PDF byte/normalized
  page/span hashes and parent/child concatenation must also be verified by
  the existing approved geometry receipts upstream.
* Scope/edition hit is the presence of at least one retrieved or packed
  excerpt of designated source/version, NOT claim support. Strict coordinate
  coverage @5 and after the three-excerpt/2400-character pack is measured
  independently. Every required claim group is an OR of explicitly reviewed
  alternative AND sets. Coverage unions exact source/page/version/page-hash
  intervals; a 1-character gap fails. Overlap is not double-counted as
  coverage, but costs count each returned span individually.
* The oracle actually enumerates all 0–3 combinations of each arm's <=74
  approved chunks and of each Top5 list, checks the same 2400-character
  budget, then maximizes required group count. Witness tie: fewer chars,
  fewer spans, lexicographic IDs; this does not change YES/NO semantics.
  Oracle is inaccessible to real retrieval and is not proof of answer quality.
* Report separately per reviewer, arm, retrieval method and question.
  Paired B−A positive, negative and tie counts use only pairs with both
  statuses successful; failures are counted separately. 9 positive and
  3 source-bounded controls only; controls are not scored as hallucinations
  because of nonempty delivery. Small, source-familiar question-holdout data
  cannot support SOTA claims. This is coordinate sufficiency, not model answer
  accuracy, semantic evidence judgment or expert correctness.

The canonical input schema to the pure functions (no real inputs yet):
parents: `id,paper,edition,page,page_sha256,start,end`; children:
`id,parent_id,arm,ordinal,paper,edition,page,page_sha256,start,end,len`.
All coordinates normalized Unicode half-open and all identities upstream
verified. Reviewer parameters are original `bounds.Question` objects
with each `Group.alternatives` an OR of AND source `Span` references, not
chunk IDs. Keep independent reviewers unmerged and preserve source ranges exactly.
Expected sources map each question ID to (paper, edition SHA).
Wire rows: arm,method,question,status,ranked_ids,packed_ids,packed_chars,
search_calls,fetch_calls,search_ms,fetch_ms; IDs must map uniquely to verified
arm-specific bank aliases, query IDs/text digests verified in later adapter.
Only the exact status `ok` is scored; unknown statuses never imply no-hit.
The output writer produces metadata-only JSON and per-query/pair/summary CSV
to a new explicitly supplied directory.

Run synthetic tests from the repository root:
`python -m unittest discover -s evaluation/mcp_partition_metrics -p 'test_*.py'`.
No real ranking opened or scored at this stage.
