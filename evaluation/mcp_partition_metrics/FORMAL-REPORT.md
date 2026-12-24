# V2 formal BM25 equal-count partition results

The formal wire capture is SHA
378755201992615492766b08175b7f46300643ff33d2f8f8c0bcd03396f1c09b; its separately timed
requests are SHA 183885e04f09ebf87131b2ae57a51c01300e557297555491fa62aba930f11d06.
Four isolated real PostgreSQL/official SDK executions in AB BA order agreed
exactly on arm-specific rank and pack results; all negative checks passed.
The eight actual wire implementation files matched the execution code
receipt. The runner explicitly calls `protected_wire(...,"bm25",...)`: **BM25
lexical, not hybrid**. The draft wire adapter had a mistaken hybrid label;
the formal adapter corrects that label only, and binds actual per-query
timings by build ID, query ID and fetch-call count. No missing timings were
filled with zero. The first execution of each arm supplies the scored rows;
the second independently verifies ranking/packing determinism, rather than
doubling the number of questions.

Scoring implementation was frozen before any ranking: manifest SHA
601f6a097f2ba56e47e00a820c8814219584563808511184dd1c9ce157e97e32; all five files
still match, and existing V1 coordinate primitive pin is unchanged.
Adapter-only change: old wire_adapter.py SHA
38cab15fdc84b80446caed9fe3a0e80c5c688e82c733ff70272403efdc17cfee, formal
SHA 6775ccdabf0f801607a28d342aa505a8c8bc1e3840260169f532b4d271560c19.
Separate source adapter SHA 8102ab272140929f62278ee614c79072ea9be1dd61a1b82190e971d78baa6863,
verified input SHA c715f13ed2c88102349cee47289804a46977a5e80766c85b6d212a00b226cb78
reconstructs all 37 parents, 148 children and both reviewers' source ranges
from the exact permitted local PDFs. Neither label set was reconciled or
modified. An earlier technical preaudit is excluded and was not read.
A second scoring process reproduced all five output files byte for byte.

## Results (nine positive questions, three bounded controls)

A: mid-space mechanical partition, B: confirmed sentence-boundary partition.
Both arms hold 74 excerpts and 17,695 normalized Unicode characters across
the same 37 parents; retrieval and delivery budgets are identical. Packed
actual characters vary within the common cap, as expected.

| Reviewer | Measure | A | B |
|---|---|---:|---:|
| Author | Complete Top5 | 3/9 | 5/9 |
| Author | Complete packed | 2/9 | 5/9 |
| Author | Packed claim groups | 5/12 | 7/12 |
| Independent | Complete Top5 | 3/9 | 4/9 |
| Independent | Complete packed | 2/9 | 4/9 |
| Independent | Packed claim groups | 6/14 | 8/14 |

Both reviewers: 9/9 source-version hit and 9/9 full-bank and three-span-budget
oracle complete in both arms. Author Top5 budget oracle 3/9→5/9; independent
3/9→4/9; therefore the additional complete deliveries are not solely a
packing effect. Author packed paired B better 3, A better 0, tie 6;
independent packed B better 2, A better 0, tie 7. Author packed group count
B better 3, A better 1, tie 5; independent B better 2, A better 0, tie 7.
Both reviewers agree Q09 has improved retrieval completeness and Q10
is retrieved in both arms but complete only in B's actual pack; Q01 is
complete only for the author's B label (both arms incomplete for the
independent reviewer). Q03/Q07 stay complete. Author Q11 loses one group
but neither arm is complete; independent Q11 no complete group.
Q02/Q05/Q06 remain incomplete for both reviewers. Q04/Q08/Q12 are controls:
nonempty retrieval/pack for all three in both arms, NOT assessed as
hallucinations or successful answers. No model generation was invoked.

First (scored) run per arm: 12 search calls, 60 fetch calls, 8,766 (A)
and 9,070 (B) actual packed characters across 12 questions. Four genuine
wire executions thus make 48 searches and 240 ranked fetches for question
rows, excluding separate negative checks. Tool counts are not doubled
across the reviewer labels.

| Build | Search total ms | Fetch total ms |
|---|---:|---:|
| A1 | 742.408 | 3308.521 |
| B1 | 887.714 | 3830.198 |
| B2 | 895.250 | 4061.408 |
| A2 | 782.116 | 3643.775 |

These numbers are observed local SDK request durations, not generation
latency, end-user hosted timing or statistical evidence of a speed effect.

**Limitations:** strictly coordinate coverage only; small AI-authored
same-document question-family holdout, two AI source judgments not human
experts; 37 sentence-eligible paragraphs selected by independently
intersected geometry criteria, not a representative entire literature
corpus. Nearby semantically sufficient text may not match exact offsets.
Positive results do not demonstrate superior generation, broad RAG
quality, E-CARGO-specific algorithmic novelty, or SOTA. No new external
transfer approval or production change.

Reproduce:
```sh
python evaluation/mcp_partition_metrics/wire_adapter.py \
  --inputs evaluation/mcp_partition_metrics/verified-inputs.json \
  --wire evaluation/mcp_partition_wire/formal/captures.json \
  --wire-sha256 378755201992615492766b08175b7f46300643ff33d2f8f8c0bcd03396f1c09b \
  --timing evaluation/mcp_partition_wire/formal/timing.json \
  --timing-sha256 183885e04f09ebf87131b2ae57a51c01300e557297555491fa62aba930f11d06 \
  --output /private/new-v2-scoring-dir
```

Full per-question outcomes, pair directions, costs, original interval
coverage details and deterministic budget witness counts are in formal-results.
