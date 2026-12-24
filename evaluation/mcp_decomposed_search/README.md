# I1: blind two-search decomposition diagnostic (protocol frozen before qrels access)

This is a retrieval/packing test with pre-authored query strategies, not an AI-host
answer evaluation, learned decomposition model or evidence of E-CARGO superiority.
Use the existing owner-approved 265 passage spans from four CC BY 4.0 papers, not
additional passages; check the actual local original PDF hashes, physical page counts,
normalized span offsets and text digests before indexing. No model, vector generation,
private material, external network or production database. All methods use one
disposable loopback-only PostgreSQL/official SDK TCP MCP server and BM25-only service.

* Input: frozen/questions.jsonl (id, question only), strategy/queries.jsonl (id,
  whole_repeat:[q,q], holistic:[q,paraphrase], decomposed:[sub1,sub2]).
* Exactly one search for the independently executed single_original baseline, derived
  from whole_repeat[0]; exactly two search calls per other method/question, up to
  five ranked results each. Validate single_original and whole_repeat rank/packing
  parity before scoring.
  Whole-repeat is intentionally redundant and controls for two calls, while holistic
  tests lexical variation independent of splitting. Reciprocal rank fusion 1/(60+r)
  sums over both lists, using exact rational arithmetic; ties by best attained rank,
  earliest first-seen and finally immutable evidence ID. Fetch at most the first five
  unique fused IDs for each method with no cross-method cache. All fetched evidence
  must exactly equal approved source, edition, locator, page, URL, attribution,
  license and text, and all search listing fields must match.
* Main packing limit: greedy fused-order whole passages within three items/2400
  characters; separately repeat on identical fetched pool with five items/4000
  characters. Never select or rerank using labels, and never partially truncate.
  Character counts are not token counts. Source counts are not relevance counts.
* Record raw ordered lists, fused/fetched/packed IDs, actual RPC counts and timings,
  metadata and SHA256 digests, never passage text, PDFs, vectors or credentials.
  After all rows, separately verify a granted fetch, revoke that one fixture grant,
  show denied and nonexisting IDs are unavailable, regrant and verify restoration.
  These four extra calls are excluded from comparison costs.
* Stage 2 begins only after two independent fresh cluster receipt creations;
  require exact replay parity except timing fields. Validate full Cartesian question/method
  coverage, independent recomputation of RRF and packing, all caps/checks/digests,
  metadata matching, then read qrels groups and compute all-group completion,
  individual group recall, any-group hits and source coverage (union of sources in
  accepted groups), by method and category, plus controls/no-match, duplicate hits
  and actual costs. Source coverage alone is not evidence sufficiency. Nonempty
  searches on controls do not establish false answers because no answer model runs.
* No statistical or novelty claim from a small constructed sample, independently
  frozen single-reviewer nonexhaustive qrels, lexical overlap or heuristic query
  strategies. Restrict conclusions to this known pool and chosen budgets. Real
  host/model latency, quality, provider costs and learned paraphrase/decomposition
  capability are not measured. Local timing includes SDK transport and DB service
  and depends on load; not production latency or absolute performance.
* Invoke from repo using the isolated native binaries with PYTHONPATH=backend.
  No DSN accepted. Example:
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python evaluation/mcp_decomposed_search/run.py --fixture ../e3-frozen --questions evaluation/mcp_decomposed_search/frozen/questions.jsonl --strategies evaluation/mcp_decomposed_search/strategy/queries.jsonl --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_decomposed_search/results/wire.json`
  Then `../.venv/bin/python evaluation/mcp_decomposed_search/aggregate.py --receipt evaluation/mcp_decomposed_search/results/wire.json --questions evaluation/mcp_decomposed_search/frozen/questions.jsonl --strategies evaluation/mcp_decomposed_search/strategy/queries.jsonl --replay evaluation/mcp_decomposed_search/results/wire-replay.json --qrels evaluation/mcp_decomposed_search/frozen/qrels.jsonl --metadata evaluation/mcp_multisource_retrieval/frozen/corpus-metadata.jsonl --out evaluation/mcp_decomposed_search/results/aggregate.json`.
  Output uses exclusive file creation; use a unique filename for replay.
