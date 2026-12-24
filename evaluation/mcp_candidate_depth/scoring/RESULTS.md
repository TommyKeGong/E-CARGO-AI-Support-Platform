# T2 results: candidate-depth diagnostic, not a deeper deployed result

Sealed full result SHA256: 0e6166115a05357689648ee56e058057da50e6df95f1c27c21b4c85b62abe3fc.
Both raw isolated official SDK/PG rank receipts matched exactly after excluding measured timing fields.
Each cell below is complete families /12 (supported designated evidence groups / reviewer denominator).

| Reviewer | Method | Approved pool ceiling | Actual Top5 | Actual 3/2400 pack | Hindsight K5 | Hindsight K10 | Hindsight K20 |
|---|---|---:|---:|---:|---:|---:|---:|
| author | bm25 | 4/12 (9/23) | 2/12 (5/23) | 2/12 (5/23) | 2/12 (5/23) | 2/12 (5/23) | 2/12 (5/23) |
| author | dense | 4/12 (9/23) | 1/12 (4/23) | 1/12 (3/23) | 1/12 (4/23) | 2/12 (6/23) | 2/12 (6/23) |
| author | hybrid | 4/12 (9/23) | 1/12 (4/23) | 1/12 (3/23) | 1/12 (4/23) | 2/12 (6/23) | 3/12 (7/23) |
| independent | bm25 | 5/12 (10/24) | 2/12 (5/24) | 2/12 (5/24) | 2/12 (5/24) | 3/12 (6/24) | 3/12 (6/24) |
| independent | dense | 5/12 (10/24) | 1/12 (4/24) | 1/12 (3/24) | 1/12 (4/24) | 3/12 (6/24) | 3/12 (6/24) |
| independent | hybrid | 5/12 (10/24) | 2/12 (5/24) | 1/12 (3/24) | 2/12 (5/24) | 3/12 (7/24) | 4/12 (8/24) |

Actual Top5 is the real official search response; actual pack preserves the existing rank-order packing. Hindsight is an exact label-aware combinatorial optimum under the same <=5 returned and <=3 full passages /2400 chars, not a deployable result. All available groups in each K could fit a jointly optimal subset in this fixture; actual selection lost groups in some dense/hybrid cells.

## Diagnostic reason counts at K20

| Reviewer | Method | Missing approved pool | Missing K20 | Affordable but not served | Actual complete |
|---|---|---:|---:|---:|---:|
| author | bm25 | 8 | 2 | 0 | 2 |
| author | dense | 8 | 2 | 1 | 1 |
| author | hybrid | 8 | 1 | 2 | 1 |
| independent | bm25 | 7 | 2 | 1 | 2 |
| independent | dense | 7 | 2 | 2 | 1 |
| independent | hybrid | 7 | 1 | 3 | 1 |

* Conservative both-reviewer complete agreement: BM25 actual pack2/12, K5/10/20 all2; dense actual1, K5/10/20=1/2/2; hybrid actual1, K5/10/20=1/2/3. Pool complete under both=4/12. This is descriptive agreement, not merged gold.
* Hybrid K20 affordable complete gains against actual serving agreed in both review schemes for T201 and T210; T203 is independent-reviewer-only. Dense gains T210 in both, T203 independent-only. BM25 gain T203 independent-only. K20 delivered none of these gains in the tested public tool.
* Both unsupported controls returned five result items under every method, all with designated paper present; no model or answer was generated and no unsupported answer is inferred. Source location across positives was 12/12 Top5 for all methods, pack 11/12 BM25 and 12/12 dense/hybrid. This is not claim support.
* Every run: 42 public searches, 210 public fetches and 840 separate internal candidate authority rechecks, not 840 public fetches. Real local spot timings depend on load; see detailed receipt for both runs. The extra internal workload is not a deployed selector cost estimate.
* Pool coverage dominates: 8/12 author or 7/12 independent positive families are missing one or more designated required evidence groups from the approved pool. A deeper internal candidate pool cannot manufacture those spans. Better no-label selection remains a future independent held-out experiment; no default or live host change recommended from these upper bounds alone.

Family-level original group numerators/denominators, per-depth witness, and all separate costs are in observed.json and family-summary.csv. No source text, generated answer or protected material in these outputs.
