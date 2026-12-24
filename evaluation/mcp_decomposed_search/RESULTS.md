# Can the host help by issuing two searches?

**Decision: do not promote decomposition as the default.** On nine new questions with designated answers, the host-simulated split queries found evidence for more parts of questions when allowed five passages, yet did not fully support any additional answers. Under the stricter three-passage budget a whole-question rewrite did better. No model generated or judged an answer.

The independent query author saw only the [question texts](frozen/questions.jsonl), not the gold passages, source PDFs, search scores or results. One separate annotator identified necessary evidence groups; these judgments are not exhaustive and have not had expert confirmation. The generator-free SQL/SDK runner finished two fresh runs before the scorer opened the labels. Inputs were four fixed CC BY articles (265 reviewed passages); all nine answerable questions were feasible within the primary budget under the designated labels. The other three questions are controls, not part of the score denominator.

| Query strategy | Searches / 12 questions | Fetches | Complete at 3/2400 chars | Evidence groups at 3 | Complete at 5/4000 chars | Groups at 5 |
|---|---:|---:|---:|---:|---:|---:|
| One original | 12 | 55 | 0/9 | 7/21 | 2/9 | 11/21 |
| Original repeated | 24 | 55 | 0/9 | 7/21 | 2/9 | 11/21 |
| Original + whole-question paraphrase | 24 | 55 | 1/9 | 10/21 | 2/9 | 11/21 |
| Two source/need subqueries | 24 | 55 | 0/9 | 9/21 | 2/9 | 13/21 |

At five passages the split strategy covered 14/14 source requirements versus 12/14 for the single original, but still fully supported **0/4 cross-paper questions** (the same result as all comparators). Among the controls, the explicit unknown DOI returned empty; two topical questions yielded material without verified answers. Do not turn a nonempty list into a factual answer. This small matched-budget experiment motivates explicit evidence-gap disclosure or different candidate retrieval on new data, not tuning to these twelve items.

[Protocol and exact rerun commands](README.md) · [Frozen question design](annotation.md) · [First run](results/wire.json) · [Replay](results/wire-replay.json) · [Per-question results](results/aggregate.json). Each run made 304 actual search/fetch calls and four separate permission checks; total 616 local tool calls. Rankings and packs matched across runs. Neither an external host nor a production corpus was involved.
