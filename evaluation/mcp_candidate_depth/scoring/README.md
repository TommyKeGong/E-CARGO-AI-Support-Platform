# T2 independent metadata-only scoring protocol (frozen before real ranks)

The scorer reads only the pinned 384-entry six-document metadata bank, the
frozen 14 question records/query-only text, two pre-rank reviewer label files,
and two complete real metadata-only raw receipts. It has no database, PDF,
excerpt text, network, model, provider, ranking, or query rewrite path. Both
reviewer versions are scored independently as authored; author draft and
independent AI review are not human/professor gold. Unsupported controls remain
out of the 12 positive-family numerator/denominator; author has one empty-group
requirement per unsupported control while independent reviewer has zero groups;
both mean no proven support, not vacuous true.

All 42 method/family cells per run must exist; SHA pins, source/edition/page/hash,
alias-to-opaque-ID mapping, current-bank dimensions, exact query SHA, ordered
public Top5 == private prefix5, nested K5/10/20, exact rank-order whole-passages
pack <=3/2400 Unicode chars, <=5 public fetch and <=20 internal rechecks,
actual measured timing lists, authorization controls and entire non-timing
replay parity validated before label scoring is performed. Inputs require both
actual raw SHA and two opaque pre-run parent freeze hash receipts. No
permitted metadata or labels can change due to scores.

Each labelled group is OR across alternatives, AND across the IDs in each
alternative. Nonmatching/partial/wrong-source aliases never score. A question
is complete only if all required groups are met. Source discovery (whether the
author-specified paper appears) is measured separately for Top5, served
pack, K5/10/20; the natural query did not necessarily specify that source,
so discovery is not a proxy for claim support.

* Actual full paper source review; pool availability using any available
  approved IDs; exact full-pool fitting oracle under 3/2400.
* Actual Top5 group coverage (before final budget), actual served rank-order
  3/2400 pack. K5/10/20 availability before packing.
* Within each K, exact hindsight upper bound for a returned set of <=5
  items (ignoring final character budget; clearly labelled diagnostic).
  Enumerate at most 21,700 subsets for K20 through size5.
* Exact further <=3 items and <=2400 chars final fitting bound; any such
  subset fits inside <=5 returned items, so an independent five-item
  enumeration is not needed to calculate this final joint optimum. At K20
  enumerate at most 1+20+190+1140=1351 subsets with deterministic tie rules:
  maximize satisfied groups, then fewer items, fewer chars, lexical alias order.
  Only relevant aliases are enumerated because irrelevant items never help a
  monotone predicate under positive cost. Full-pool fitting oracle caps label
  union at64, at most 43,745 subsets through size3; invalid oversized labels fail.
  All these are label-aware hindsight bounds, not possible deployable selectors.
* Family-level classification: missing in approved pool, missing in K,
  all groups present but jointly budget-impossible, affordable but not served,
  or served complete. Source review insufficiency separately named. Full-pool
  budget limitation separately reported. Per-group counts distinguish missing
  versus budget loss, with individual affordability also recorded. Aggregate
  paired gain/loss against actual served and K5 oracle; both reviewer-complete
  descriptive agreement only, never merged or a new gold set.

Output retains exact per-family original group numerators/denominators,
candidate counts, witnesses (aliases only), source location, controls, budget
classes, 12-positive counts, public search/fetch counts separate from deeper
internal DB rechecks, first/replay spot timings. Internal rank/recheck latency
includes different workloads, not public production latency. A full-paper
required claim absent from approved pool is not a retrieval failure that can
be repaired by increasing depth.

## Reproduce (no new retrieval)
Pure synthetic validation and label-only schema preflight:
```sh
PYTHONDONTWRITEBYTECODE=1 ../.venv/bin/python -m pytest -q -p no:cacheprovider \
 evaluation/mcp_candidate_depth/scoring/test_score.py
```
After parent independently authorizes two sealed raw receipts:
```sh
../.venv/bin/python -B evaluation/mcp_candidate_depth/scoring/score.py \
 --first <raw-first> --first-sha <exact-SHA> \
 --replay <raw-replay> --replay-sha <exact-SHA> \
 --qrel-freeze-sha <opaque-parent-pre-run-pin> \
 --matrix-freeze-sha <opaque-parent-pre-run-pin> \
 --author-qrels evaluation/mcp_t2_candidate_depth/qrels-candidate.json \
 --independent-qrels evaluation/mcp_t2_candidate_depth/qrels-independent.json \
 --out evaluation/mcp_candidate_depth/scoring/observed.json
```
Pre-run 13 tests passed; reviewer-specific pool preflight author 23 required
groups/9 approved available, 4/12 affordable complete; independent 24/10,
5/12. No T2 ranks read for this preflight. Both graders remain independent and
any reviewer disagreement is reported rather than modified to match retrieval.

## Real-mode schema compatibility note (pre-result, frozen original retained)
The original score.py SHA798b077bf9d5fcaf90e1b49cf283ccb6d3d50c01420d9b52dd96e26eeb0188cd
incorrectly expected a real run to report the synthetic-only active grant
withdrawal recheck as true. Reading run.py (not real outputs) establishes
that real mode explicitly avoids changing the pinned grant/vector bank.
Use score_live.py (SHA d42ba842342b220ce9213cccad7a79007f4b04f0fc9edb603db6877b21f06e3b)
in the command above for real runs. Its entire diff is a validation-only
change in verify_receipt: require revoked_grant_recheck=False and all three
revocation control costs zero; all other checks unchanged. The original would
reject an otherwise valid real receipt before labels/scoring. No receipt bytes
are rewritten and no result-derived exception is granted. All scoring, oracle,
classifications, costs and reviewer comparisons are exactly the same source code.

test_live_compat.py checks the original hash and that only verify_receipt
differs, plus identical quality/cost results on stable synthetic rows/labels.
Combined with the original test suite: 15 tests passed, no live ranks accessed.
