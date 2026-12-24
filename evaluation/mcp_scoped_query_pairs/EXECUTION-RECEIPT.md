# R1 raw execution, no quality scoring

Both independent benchmark-only native PG + protected official MCP SDK runs
completed. The first and replay files are byte-identical:
`cdf9a85a09e617b2546b9141f109d0d2295739126cbbfa0fcb2bdf0fb3f041a8`.
See [first](ranking-first.json), [replay](ranking-replay.json), and
[exact replay comparison](replay-comparison.json). No qrels, score,
generated answer or external host used by execution. The separate annotator's
frozen-label receipt SHA was recorded as
`98663843a0e5c882b745cc20a482ccf59cbb2fa8d8117150befe2c97a7ba941e`
without opening its content.

Before real rank execution, the synthetic control receipt and parent handoff
recorded exact candidate code:
- `scoped_adapter.py`: `4975f38bd1c2662b50110383dea5757b29f9478a8d3474689388de3a11b58a1a`
- `run.py`: `b213eab0006386062563e2e21bef646a1337dcb331cd7cd8bdc420d16ed0ca0c`

The actual baseline invokes normal SafeEvidenceService search. The research
candidate uses the same K1 raw-query identifier resolution and authorized
SQL selection; only after successful selection of one allowed source does
the local ranking string remove its actual identifier span/label/wrapper.
The rank stage retains the same explicit-source fallback, BM25/dense/hybrid
parameters, result cap and packing. Pure-ID queries, unresolved scope and
negated-source ambiguity do not run as unscoped normalized searches.
Generic direct syntax checks preserved numbers, unrelated URL text and
negation. No default behavior was changed.

Observed execution invariants:

| Metric | Count |
| --- | ---: |
| Frozen question families | 16 |
| Wrapped query/condition/method rows per real run | 192 |
| Exact verified question fetches per real run | 960 |
| Raw versus stripped authorized single-source scope equal | 96/96 |
| Actual candidate stripping applied | 96/96 |
| Raw query SHA matches original | 96/96 |
| Candidate ranking SHA matches independent frozen core (post-run check only) | 96/96 |
| Separate real-source functional controls | 60/60 |
| Separate synthetic controls | 48/48 |
| Real control fetches per run | 180 |
| Approved excerpt vector indexes per run | 315 |
| Query encoder calls per run including controls | 152 |
| Two real runs total search / exact fetch calls (with controls) | 504 / 2,280 |
| Generation / external AI hosts | 0 / 0 |
| MCP regression | 113 tests and 5 subtests passed |

The post-run hash equality check used the family ledger solely to confirm
the actual stripped strings equal the independently frozen cores; the
adapter had no pre-written core lookup. Exact receipt content and all
192 query rows, 60 control rows and 96 scope pairs reproduced byte-for-byte.
Unchanged results are reproducibility evidence, not proof of retrieval
quality. Both fresh private clusters and listeners stopped. Actual
ChatGPT/Claude rendering or external transfer authorization was not tested.

Reproduce from isolated environment with the exact P1 already locally verified
315-passages fixture and pinned model installation:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend python evaluation/mcp_scoped_query_pairs/run.py \
  --real --pg-bin /fixture/pg/bin --scratch /fixture/scratch \
  --model-dir /approved/local/model \
  --encoder-site-packages /approved/local/site-packages \
  --out evaluation/mcp_scoped_query_pairs/ranking-first.json
```

The evaluator uses the independently frozen labels, not this execution agent.
This read-only rank test is separate from product deployment and does not
establish a general method preference or answer-quality claim.
