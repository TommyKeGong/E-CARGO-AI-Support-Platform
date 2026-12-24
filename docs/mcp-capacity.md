# H1a: Scoped lexical capacity feasibility (evaluation only)

**Decision: do not change the runtime default or promote SQL3000.** The existing configurable 2,000-item cap is the simpler operator-controlled choice if a rights-cleared principal actually needs it, but must not be turned on globally from this fixture. SQL3000 proves one bounded capacity approach is possible, not scalable production retrieval or a quality improvement. It has a worse measured latency tail and does not guarantee identical floating-point rankings on arbitrary input. All data here are invented, not the 1,687 chunks of the owner's actual corpus.

## Method (frozen before timed replay)

Native PostgreSQL 16.16, pgvector 0.8.7 in a newly generated SCRAM-authenticated loopback-only PostgreSQL instance. No vectors/generation used; BM25 only. The real official MCP SDK and TCP Streamable HTTP adapter served one fixed test principal from a separate worker process per condition/size. The endpoint used a non-superuser non-creator DB role with SELECT on the five necessary tables, not the fixture owner. This is app-level scope enforcement, not DB row-level security. No actual service, corpus, endpoint, credentials, model, or deploy was touched. The PG role can read DB tables at the SQL level; unrestricted SQL cannot be exposed as a tool.

One synthetic 2,001-entry dataset supplies three nested principal grants of exactly 500, 1,687, and 2,001 valid approved items. Four synthetic extra denied rows physically interleave with them (other principal, withdrawn release, stale document version, private unapproved release). Approved partial excerpts have hidden prefixes and suffixes outside their licensed windows. All identities/slices are constructed via actual Evidence and verified by the existing decoder; no blanket source release. Unicode intentionally includes Straße, café, and Chinese. DOI and ISBN fields are populated.

Ten frozen distinct queries: six broad incl no-hit, four explicit DOI/ISBN incl unknown scope. One warm-up pass, then five measured passes per size/approach. Client latency is wall-clock through SDK HTTP; results have 50 samples per cell (30 broad, 20 identifier-scoped). p50 is median, p95 nearest rank, successful and failed calls separate. Worker peak Linux RSS (KiB, process lifetime) includes SDK/worker runtime but not PostgreSQL, client/oracle, owner index build, or operating system. One process per cell means this is not a replicated RSS study. Fixed sequence, shared disposable PG warmed by preceding conditions, no concurrent load, no claim about hidden-content timing. Oracle is exhaustive existing Python lexical ranking over approved synthetic Evidence only; exact comparison is returned listing order/metadata (top five), not score bit-for-bit.

| Authorized items | Condition | Success / 50 | Errors / 50 | Exact / 50 | Success p50 / p95 ms | Broad success p50 / p95 ms | Scoped success p50 / p95 ms | Worker peak KiB |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
|500|cap500|50|0|50|80.2 / 125.1|87.5 / 127.3|56.4 / 64.7|117032|
|500|cap2000|50|0|50|82.8 / 102.5|89.6 / 102.5|57.5 / 76.6|118568|
|500|SQL3000|50|0|50|79.3 / 191.4|87.3 / 200.7|66.8 / 85.3|118568|
|1687|cap500|20|30|20|58.0 / 76.2|—|58.0 / 76.2|118568|
|1687|cap2000|50|0|50|125.7 / 212.4|146.2 / 252.0|61.7 / 74.1|118568|
|1687|SQL3000|50|0|50|75.8 / 335.9|125.9 / 367.9|58.8 / 91.1|118568|
|2001|cap500|20|30|20|53.9 / 69.6|—|53.9 / 69.6|118568|
|2001|cap2000|20|30|20|51.0 / 61.7|—|51.0 / 61.7|131804|
|2001|SQL3000|50|0|50|68.9 / 412.7|141.5 / 420.7|52.6 / 72.8|118568|

All 360 successful calls among 450 timed calls returned exact oracle listings; all 90 errors were expected existing broad-scope capacity refusals, no observed timeouts. Refusal p50/p95 (30 calls each): cap500 at 1687 23.8/61.9ms, cap500 at 2001 19.7/64.1ms, cap2000 at 2001 38.7/84.9ms. No unsuccessful call counted as correct. Existing cap500 and cap2000 still honor narrow source lookup when the scoped row count is below the cap. At 1687 SQL candidate has lower median but worse p95, broad and mixed; peak worker RSS same. At 2001 SQL candidate returns complete scoped rankings while both cap baselines refuse broad search; their faster successful-call statistics are **not comparable** because only identifier-scoped queries succeeded. No demonstrated memory or tail-latency advantage over raising the cap to 2000. One 2001 cap2000 peak is higher during refusal, not a general memory claim.

## Candidate algorithm and authorization

Owner-only synthetic projection uses the existing Python Evidence decoder (including content-derived identifier and URL/provenance validation) and exact existing Unicode casefold/regex tokenizer across title, approved slice, DOI, ISBN, producing term counts and document length. It stores only already granted/approved records, not whole partly hidden chunks, and no full-corpus document frequencies. At search, existing permitted_select first restricts current principal, exact release ID/transfer approval, current document hash, document/chunk membership and licensed window. The candidate materializes bounded visible rows (max 3001 to detect overflow), joins the corresponding owner-validated projection on item ID **and exact JSONB current returned record**, then materializes eligible rows before document lengths/df and tf ranking. If any visible row lacks a matching projection, the entire scoped search fails closed; invalid rows potentially reduce availability versus the current implementation's silent decode omission. Current prescribed version/hash/window are enforced through source join, not independent hash/offset fields in projection; identical licensed bytes/metadata under a newly approved manifest can reuse the projection without changing term statistics. Owner-controlled projection writer is a trust boundary; runtime role cannot write it.

This is BM25-style SQL arithmetic with k1=1.2/b=.75, not PostgreSQL ts_rank nor ANN. Python generates query terms, PG calculates scoped tf/df/average length and SQL float scores; exact Python tokenizer avoids generic SQL text-search/Unicode semantics drift, but PostgreSQL ln rather than Python math.log1p, floating summation and hash-order differences can break close ties. The fixed PYTHONHASHSEED makes the single test reproducible. No bit-exact claim for arbitrary Unicode/metadata or near-tie rankings. Results are bounded to five IDs then each winner is freshly re-authorized and decoded using the current repository before listing; fetch always uses the original exact-ID fresh-snapshot path. Explicit DOI/ISBN and candidate-only exact ev1_ ID scope have no unknown-source fallback. An upper-bound refusal remains deliberate, not partial statistics. No authorization guarantee after a concurrent mutation post-response, no production index rebuild or race stress test, and no arbitrary SQL-access isolation claim.

120/120 repeated guard checks passed across nine cells (all standard guards 12 per cell, candidate 4 extra): fresh fetch, exact allowed excerpt despite hidden neighbors, ungranted/withdrawn/stale/private IDs denied, unknown DOI/ID, whitespace/overlong, no-hit or appropriate capacity refusal, revocation search/fetch, changed slice invalidated, explicit ID scope. Separate frozen non-timed official MCP wire test 9/9: top-five clamp; changing denied text did not change returned ranking; forged ID fetch/search refused; 3,001 valid approved rows refused broad search but still allowed scoped search and exact fetch; empty-grants search/fetch. Unit test validates Unicode tokenization and rejects changed text, malformed URL and forged identifier. No hidden excerpt material is persisted in receipt JSON. No hidden-content timing test or side-channel safety claim.

## Reproduction

From isolated repo root with previously installed native PG, pgvector, and the project's isolated virtualenv:

```sh
sha256sum -c evaluation/mcp_capacity/frozen.sha256
sha256sum -c evaluation/mcp_capacity/boundary-frozen.sha256
PYTHONHASHSEED=0 PYTHONPATH=backend ../.venv/bin/python -m pytest -q -p no:cacheprovider evaluation/mcp_capacity/test_projection.py
PYTHONHASHSEED=0 PYTHONPATH=backend ../.venv/bin/python evaluation/mcp_capacity/run.py \
  --pg-bin "$(realpath ../pg/bin)" --scratch "$(realpath evaluation/mcp_capacity)" \
  --output evaluation/mcp_capacity/results-replay.json
PYTHONHASHSEED=0 PYTHONPATH=backend ../.venv/bin/python evaluation/mcp_capacity/boundary.py \
  --pg-bin "$(realpath ../pg/bin)" --scratch "$(realpath evaluation/mcp_capacity)" \
  --output evaluation/mcp_capacity/boundary-replay.json
```

Receipt files: evaluation/mcp_capacity/results.json (per-call synthetic query labels, status, milliseconds, equality flags; no content), boundary.json, quick.json (pre-timing smoke only). No production schema change, default increase, commit, push, or user corpus access.
