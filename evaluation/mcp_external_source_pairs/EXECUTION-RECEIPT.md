# P2 independent raw execution and replay (unscored)

The separately frozen P2 question-only, independently reviewed 69 sixth-source
scope, historical 315 bank, and independent support-label freeze were confirmed
before real retrieval. The executor did not open the support labels, nominated
reference ranges, oracle statistics or any scoring output. The 384-passage bank
is verified local benchmark-to-self only, not a human-reviewed or live L1
production corpus, third-party transfer authority, or answer-generation test.

The ranking receipts are byte-identical across independently rebuilt private
PostgreSQL clusters and locally re-indexed pinned FP32 384-dimensional encoder:

```
2cd8ab4cd160cb834a94bfbabf8b60dd47354a60437ec9a7bb6f735a4c33cf59  ranking-first.json
2cd8ab4cd160cb834a94bfbabf8b60dd47354a60437ec9a7bb6f735a4c33cf59  ranking-replay.json
```

See [first](ranking-first.json), [replay](ranking-replay.json),
[raw replay comparison](replay-comparison.json), [bank metadata](bank-verified.json),
and [first](timing-first.json) / [replay](timing-replay.json) timing receipts.
The original execution protocol and question-only file remained unchanged.
Independent annotation freeze SHA (not read):
`31d4b8f5e20add4e517e8e93d915b646b4c94879ccf1536a28a25bb82cc32b68`.
Bank receipt SHA:
`075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c`.

## Pre-ranking technical correction (not a result-driven change)

The original runner SHA `7a808db5212ef997f1a3228a7624a05db58dc463e45963708aa6df42ef233683`
reused the P1 fixture importer, whose constant grant principal is intentionally
specific to P1. The P2 authorized-set equality preflight correctly rejected that
principal mismatch before any actual retrieval arm or encoder was invoked.
The [failed timing receipt](timing-preflight-failure.json) retains zero arm
rows, zero search/fetch queries and 10.596332 seconds from runner entry to
preflight failure and cleanup; SHA `a856fc82c963a1a062e8dcf5f56bdda3f15dea9af7a430f3c474354ce6bcd5c6`.

The P2-local import adapter was then corrected to use only each exact approved
entry's explicit P2 fixture principal. The corrected whole bank grant/reader
equality independently passed 384/384 rows before ranking; no source,
question, budget, ranker, annotation or P1 shared helper was changed. The parent
was notified of the correction and the following new code hashes before
any real query:

- Corrected P2 runner:
  `7c2d08cfd2878c6be7a7584042f4dca32c02548caec570e1352da12351022b3f`
- Separate elapsed-only wrapper:
  `0ef893b501e71772fb67580ac7075236b25c669134f199922c24b9ab9492c477`
- Frozen R1 scoped adapter:
  `4975f38bd1c2662b50110383dea5757b29f9478a8d3474689388de3a11b58a1a`

No correction occurred after a real ranked output. The separate synthetic
six-source/hidden-source preflight and its final-revision replay matched
all 27 synthetic row receipts and nine scope pairs; those are functional
controls, not scholarly quality observations.

## Execution and cost records

Each real run contains 8 prompt IDs × 3 fixed methods × 3 arms = 72 searches,
360 exact verified fetches, and 384 exact authorized local excerpt vector
indexes. All tool rows completed normally; every broad arm had all 384
authorized candidate rows, and all 24 N0/N1 pairs verified the same exact
single-source eligible set with actual normalization applied. These are
operational invariants, not search accuracy. The scorer must separately
handle source discovery, source-specific evidence and unsupported controls.

Timing is separate from the deterministic raw receipt. The arm elapsed includes
its private server/SDK session setup and teardown, each request and fetch,
and local packing; no meaningful live-site latency or quality comparison is
claimed from two runs. Whole-run elapsed starts immediately before entry into the frozen runner
and ends after its return and cleanup: exact PDF/bank verification, fresh
cluster/provisioning, indexing, all arms and teardown.

| Method | Arm | Search calls/run | Exact fetches/run | Local query encoder calls/run | First sec | Replay sec |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | B | 8 | 40 | 0 | 4.138 | 3.755 |
| BM25 | N0 | 8 | 40 | 0 | 3.211 | 3.333 |
| BM25 | N1 | 8 | 40 | 0 | 3.285 | 3.240 |
| Dense | B | 8 | 40 | 8 | 5.152 | 5.619 |
| Dense | N0 | 8 | 40 | 8 | 5.507 | 5.224 |
| Dense | N1 | 8 | 40 | 8 | 4.881 | 5.819 |
| Hybrid | B | 8 | 40 | 8 | 4.860 | 5.330 |
| Hybrid | N0 | 8 | 40 | 8 | 5.478 | 5.243 |
| Hybrid | N1 | 8 | 40 | 8 | 4.948 | 4.385 |

Total wall-clock: 75.615763 s first, 81.843636 s replay. Across two runs:
144 searches, 720 verified fetches, 768 passage index calls, 96 actual local
query encoder calls, no generated responses or external AI hosts. Both
private clusters and loopback listeners stopped.

Every raw row's complete order, exact fetch receipt, packed evidence and
corpus IDs, packed characters, authorized scope trace, status, error,
calls and query-encoder count matched 72/72 independently. Timing files
are not expected to be byte-identical. The receipts include exact physical
page, normalized-page digest and source ranges for independent geometric
evaluation; no paper prose, raw question text, raw token, password,
connection string or external AI response is stored.

The executor has not scored the results. Independent adjudication uses the
already frozen annotation and distinguishes differently worded broad source
discovery from controlled N0/N1 evidence retrieval. No production default or
public platform was changed.
