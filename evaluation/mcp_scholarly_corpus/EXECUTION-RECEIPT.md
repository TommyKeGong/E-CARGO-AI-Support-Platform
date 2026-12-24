# P1 independent retrieval execution (unscored)

The frozen benchmark-to-self run and an independently re-created private
PostgreSQL cluster/encoder replay completed. Both receipts are byte-identical:

```
9e7c380586c95a58d86240523fd2040cfe8bcb7b77c770970dd2a37f895446f2  ranking-first.json
9e7c380586c95a58d86240523fd2040cfe8bcb7b77c770970dd2a37f895446f2  ranking-replay.json
```

See [raw first receipt](ranking-first.json), [raw replay](ranking-replay.json),
[metadata-only exact replay comparison](replay-comparison.json), and
[frozen benchmark inputs and reproduction command](BENCHMARK-INPUTS.md).
Runner code SHA-256 at both runs:
`e0d459b88034fe4c797afe09a09bc39b3df325c106be26f134a5a5a833a6c16c`.

## Execution measurements only

| Method | Frozen questions/run | Actual search calls/run | Exact verified fetches/run | Query encoder calls/run |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 12 | 12 | 55 | 0 |
| Dense | 12 | 12 | 55 | 11 |
| Hybrid | 12 | 12 | 55 | 11 |
| Total | 36 | 36 | 165 | 22 |

Every run independently reverified all 315 selected excerpts against fresh
normalization of the five exact pinned publisher PDFs and verified all 265
historical rows were unchanged. Exactly 315 authorized local excerpt vectors
were indexed per run with the pinned CPU FP32 ONNX encoder. In each execution
33 search receipts were nonempty and three were empty, with no tool or transport
errors. A nonempty search is **not** evidence of correctness and an empty search
is **not** a correct-answer score. All fetched source identities, exact excerpt
SHA-256, edition, physical page and Unicode length matched the imported
benchmark fixture.

Each comparison of the 36 paired rows matched the complete ranked order,
verified fetch receipts, packed evidence order, packed corpus excerpt IDs,
packed character budget, status/errors, search/fetch calls and query-encoder
calls. Across both runs: 72 actual MCP searches, 330 actual verified MCP fetches,
zero generation, zero external AI hosts, and both private clusters stopped.
There was no model answer, scoring label, qrel, or reference-answer access by
this runner. The method order, budgets, query bytes, corpus, and implementation
were held constant from first to replay.

The synthetic L1/H1b receipt is a separate fixture authorization test; the real
315-excerpt evaluation is strictly agent-screened, benchmark-to-self, not an
actual human-reviewed product L1 catalog, and neither validates public AI hosts.
The signed access token is a temporary synthetic bearer presented to an actual
protected MCP resource over loopback. No real IdP/platform or external transfer
authorization was involved.

An independent scorer may consume the first raw rankings and join
`excerpt_id` to its separately held frozen annotation. The execution agent
does not calculate completeness, comparative quality, or method preference.
