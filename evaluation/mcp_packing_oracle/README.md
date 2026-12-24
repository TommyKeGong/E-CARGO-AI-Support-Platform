# T1: Where is the evidence loss? (metadata-only hindsight diagnosis)

This task leaves R1/P1 existing results, qrels, retriever and packing policies
unchanged. Uses already executed, protected official-SDK R1 ranking/fetch
receipts, the pinned approved 315-excerpt metadata, and the original R1 reviewed
OR/AND target labels. These labels are from an AI reviewer (not human/expert
gold) and may not exhaust relevant evidence. No source PDF/text, provider,
encoder, new DB or MCP calls used. The enumerated result is a hindsight
**label oracle under the same actual Top5**, not an executable packaging
algorithm, answer quality measurement, or proof of semantic citation support.
All results are about designated evidence only. See PROTOCOL.md.

## Findings

192 repeated observations (16 semantic families, each two wordings, 2
identifier conditions, 3 methods) are **not 192 independent questions**.

| Full-question exclusive state | Repeated observations |
| --- | ---: |
| Approved source pool has a missing required group | 36 |
| Source pool covers all, but actual Top5 lacks necessary evidence | 72 |
| Top5 union covers all, but no <=3 items / <=2400-character combination | 0 |
| Complete combination exists within actual Top5 and same budget, actual pack misses | 10 |
| Actual pack complete against designated labels | 74 |

The same-budget Top5 hindsight oracle would cover all required groups for
84/192 repeated observations, versus actual 74/192. Only 10 of the 118
mechanically incomplete observations admit complete recovery using those same
five candidates under existing budget (8.5%, descriptive). The 36 pool-limited
rows represent just 3 independent families (one partially available, two
unsupported in approved pool); no package selection can fully answer them.
72 other rows have a retrieval miss; choosing a better package from the
existing five cannot supply the missing designated groups.

All ten full recoveries require evidence outside rank 1–3: seven can select
the single designated rank-4 passage, three the single rank-5 passage. They
are concentrated in three families (R04 five repeated rows, R09 four, R16
one). **No additional excerpt count or larger character cap is needed for
those posterior-optimal packages**; a real selector would have to identify the
correct passages without qrels. The same top5 pool also contains four
recoverable partial group omissions in R08, but its other group is absent
from the approved source pool, so full-question recovery remains impossible.

Group-level counts across the same repeated rows (204 required groups):
82 actual covered, 14 individually recoverable from Top5 under the same
budget, 72 Top5 missing, 36 pool missing, zero individually impossible due
to item/character caps. The joint optimum covers 96 groups, equal to the
designated group union of Top5. Group feasibility is not necessarily joint
in general; synthetic tests explicitly distinguish those cases.

| Method | Identifier condition | Mechanical complete /32 | Top5 oracle complete /32 | Top5 unavailable (pool + retrieval) | Families both wordings complete: actual → oracle |
| --- | --- | ---: | ---: | ---: | ---: |
| BM25 | raw | 10 | 12 | 20 | 5 → 6 |
| BM25 | stripped | 10 | 12 | 20 | 5 → 6 |
| Dense | raw | 13 | 14 | 18 | 6 → 7 |
| Dense | stripped | 12 | 14 | 18 | 6 → 7 |
| Hybrid | raw | 15 | 16 | 16 | 7 → 8 |
| Hybrid | stripped | 14 | 16 | 16 | 7 → 8 |

Independent-family both-wording counts include all 16 families, not just
pool-answerable ones. Full paired condition transitions and one/neither
wording counts are in CSV; raw vs stripped oracle completeness is identical
pairwise for all methods. This diagnoses these particular retrieved candidates
and labels, not an equivalence demonstration for arbitrary prompts.

## Budget upper bounds

Same Top5, hindsight complete question counts, item budget 1 through 5:

| Method | Raw 1/2/3/4/5 | Stripped 1/2/3/4/5 |
| --- | --- | --- |
| BM25 | 12 / 12 / 12 / 12 / 12 | 12 / 12 / 12 / 12 / 12 |
| Dense | 12 / 14 / 14 / 14 / 14 | 12 / 14 / 14 / 14 / 14 |
| Hybrid | 14 / 16 / 16 / 16 / 16 | 14 / 16 / 16 / 16 / 16 |

Dropping the 2400-character ceiling changes none of these complete-question
counts or covered-group totals. One-to-two item optimum helps dense and
hybrid; increasing from two to five never adds a fully covered query.
The maximum actual packed text is 1918 Unicode chars, so there is no observed
mechanical character-cap pressure under the fixed 3-item policy in this
small corpus. Some full five-item sets exceed 2400 (max 3141 characters) but
the target-covering subsets fit. Do not infer model context limits, token
cost, arbitrary RAG corpus constraints, or the performance of an actual
larger/alternative packer. The budget curve optimizes with labels that a
deployed system does not know.

## Reproduction and outputs

Requires only Python standard library and exact original metadata-only
R1 reviewer qrels (in this branch), already-recorded approved metadata,
and both official SDK receipt JSON files. The original qrels are not
copied or rewritten in this directory. From repository root:

```bash
python -m unittest discover -s evaluation/mcp_packing_oracle -p 'test_*.py' -v
python evaluation/mcp_packing_oracle/analyze.py \
  --metadata evaluation/mcp_academic_scope/approved-315-metadata.jsonl \
  --qrels evaluation/mcp_scoped_query_pairs/scoring/qrels.json \
  --first evaluation/mcp_scoped_query_pairs/ranking-first.json \
  --replay evaluation/mcp_scoped_query_pairs/ranking-replay.json \
  --out evaluation/mcp_packing_oracle/results
```

Inputs pinned by SHA; first and replay receipts byte-identical, all 192
derived rows independently reconstructed and compared equal. Receipt checking
uses verified actual IDs, source/version/page/substring SHA and costs.
11 deterministic synthetic unit tests exercise complementary AND, alternative
OR, shared evidence, missing pool vs missing Top5, rank-4/5 recovery, caps
separately/jointly, minimum-cost and canonical-ID tie breaks, and all 32
subsets up to five items. A result file includes only identifiers, length,
rank, boolean targets and counts; no source passages or prompts.

- results/observed.json — raw derived metadata and both budget cases per row,
  including independently feasible group flags vs chosen joint optimum.
- results/per-query.csv — row-level categories, actual/oracle ranks, chars,
  grouped counts.
- results/summary.csv — method/condition breakdown, group counts, family counts.
- results/budget-curve.csv — budgets 1–5, capped/uncapped, labels and costs.
- results/condition-pairs.csv — raw/stripped paired transitions.
- results/decomposition.svg — small metadata-only stacked diagnostic.

Conclusion: within this R1 source-bounded dataset the next diagnostic priority
is evidence pool/retrieval coverage; label oracle shows a smaller packing
selection opportunity. There is no evidence here for a novel packing algorithm
or larger budget improving answers. Independent labels and semantic answer
review remain required for a scientific claim.
