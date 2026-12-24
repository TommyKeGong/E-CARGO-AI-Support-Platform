# K1 implementation and observed evidence

**Status: local candidate verified, not deployed.** Started from J1/J2 frozen HEAD
`2a643d90a21445b0e581ef269de04569a0b0cd66`; no edits to the historical J2 package,
I1 results or frozen labels. The [protocol](PROTOCOL.md) and [79 cases](frozen.json)
were frozen before implementation and remain byte-identical, with SHA-256
`6fa46918931b16ce7a66c3f7c269cbbee1942087d4f14a2bc2d2a65caa1b9a15` and
`9388b6acaf87cc93115f58caf7be3cebf84924bfe10131d63a121ae4722d8776`.

## Historical replay on the same frozen fixtures

Running `python -B evaluation/mcp_identifier_resolution/baseline.py` against
the exact committed pre-K1 in-memory service returns **45/79**: 26/47 exact,
17/20 empty, 0/10 actionable multi-source guidance, and 2/2 ordinary controls.
The current direct service and the actual protected PostgreSQL SDK route both
match **79/79**. See [historical per-case categories](baseline-memory.json).
This measures the supplied punctuation/authorization/operation contract only:
the older comparator was tested in memory, not advertised as a live Postgres
run, and these diagnostic cases do not estimate general scholarly QA accuracy.

## Implementation

- `backend/app/evidence/identifiers.py`: bounded pure syntax and literal-first
  choice, no remote bibliographic resolver. Parses bare DOI, resolver URLs, supported
  ISBN shapes and checksums; preserves eligible literal punctuation; distinguishes
  exact URL syntax and percent escapes; treats repeated equivalent literals consistently.
  Same-type occurrences that might be formatting variants resolve against one
  authorized candidate snapshot and must resolve to one canonical identifier.
  Distinct disjoint assertions fail before any repository query; no mixed-type
  equivalence is assumed even if one metadata record contains both identifiers.
- `service.py`, `sql_repository.py`, `stdio_pack.py`: candidate-scope selector
  (max 32 keys) checks caller grant, version, export permission, exact released slice,
  provenance/identity, then takes only the first visible exact candidate per occurrence
  for ranking. SQL uses one parameterized candidate-union SELECT (not one query per
  suffix layer), capped by the existing max-visible limit; existing fetch and lexical/
  dense/hybrid pathways remain within the selected authorized items. No global
  identifier-existence checks, catalogue downloads, fallback to hidden evidence
  or source-specific authorization change. Strictly rejects more than 32 layers
  before repository access. The candidate's existing PostgreSQL statement/lock timeout
  remains 5s/1s; the acceptance runner sets these same timeouts on its separate
  read-only PostgreSQL role.
- `mcp_adapter.py` and `candidate_runtime.py`: dedicated identifier guidance
  exception crosses the candidate's generic error wrapper; SDK returns a standard
  tool error containing one fixed sentence, never a partial first-source result.
  Tool signatures and successful structured-result schemas stay unchanged.
- The new pure stdlib `identifiers.py` is a transitive dependency of stdio. A new
  portable kit must include it in the strict audited source package; historical
  package snapshots must remain immutable. The parent is handling that packaging
  review separately.

## Execute isolated verification

Use the established isolated Linux Python 3.12 environment with official MCP SDK
2.4.1, existing SQL/psycopg integration dependencies and the previously built
PostgreSQL 16.16 installation with pgvector. The harness accepts neither a DSN nor
a production path. It uses a new loopback-only owner cluster and separately
provisioned read-only reader role, with no external host or model request.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend python evaluation/mcp_identifier_resolution/run.py \
  --pg-bin /path/to/private-fixture-pg/bin --scratch /path/to/disposable-scratch \
  --public-fixture /path/to/e2-frozen --out evaluation/mcp_identifier_resolution/observed.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend python -m pytest -q backend/tests_mcp -p no:cacheprovider
```

The E2 directory must be the exact pre-existing verified fixture (both pinned
publisher PDFs, original and reconstructed corpus JSONL). The runner verifies their
hashes and uses only **one screened article excerpt per paper**, without storing
article text in the result receipt, and uses the synthetic labels for all main cases.
It does not re-evaluate E2/E3/I1 retrieval metrics or use an encoder/model. The
test's ranker spy returns no dense results, but verifies which source rows reach the
ranker. It does not claim dense model semantic improvement.

## Observed

| Case | Actual result |
| --- | --- |
| 79 frozen in-memory direct cases | 79/79 |
| Same frozen cases through official SDK + protected actual TCP + read-only PG | 79/79 |
| Single exact/normalized source cases | 47 |
| Empty explicit source cases | 20 |
| Constant multi-source operational guidance cases | 10 |
| Ordinary nonidentifier cases | 2 |
| Maximum reader search SELECTs for frozen case | 1 |
| Maximum candidate count in frozen cases | 4 |
| Supplemental 32 candidate layers | one SELECT, resolved visible base |
| Supplemental 33 candidate layers | generic invalid/unavailable tool error, zero SELECT |
| Supplemental candidate-union over low test capacity | generic unavailable, zero ranker calls; literal returned when cap allows it |
| Unknown, hidden, revoked direct fetch | identical unavailable wire content |
| Current grant withdrawn | next fetch unavailable and next explicit search empty |
| Two pinned public DOI excerpts | four separate search/fetch pairs passed; two DOI comparison gives same guidance |
| Existing successful tool schema | search(query), fetch(id), unchanged |
| Full MCP pytest regression | 113 passed, 5 subtests passed |
| External hosts / model calls | 0 / 0 |

The [sanitized receipt](observed.json) has individual case IDs, pass booleans, outcome
families and SELECT counts, no source bodies, authentication credentials, connection
strings, or raw SQL. Both protected listener and isolated cluster stopped. The standard
MCP tool error content is identical across all 10 guidance cases, including one/two
hidden or nonexistent source combinations. No claim of ChatGPT or Claude rendering
verification: actual official SDK successful responses and tool-level errors were checked;
existing tool-contract tests pass.

## Limitations and guardrails

- Authorization-aware literal priority is intentionally not proof of the globally intended
  DOI. If a punctuation-bearing literal is unavailable to this principal (either absent
  or hidden), an allowed formatting peel may select an authorized base. The two worlds
  must remain indistinguishable; no hidden existence oracle is used.
- One union query can include authorized superseded punctuation variants. A sparse
  literal can exceed existing capacity solely because a peeled variant has many visible
  excerpts. In that case K1 **fails closed with Service unavailable**, rather than raising
  the production capacity, ranking a partial set, returning a wrong variant, or adding
  a second query. The supplemental real SQL test confirms this using a fixture-only
  cap of one, versus cap two when both candidates fit; hidden variants do not consume
  that authorized cap. A future two-stage metadata winner resolver is a possible
  optimization, not implemented or validated here.
- DOI suffix punctuation can be meaningful. An unbroken string containing another
  DOI-like substring after punctuation may itself be one literal DOI; K1 does not
  heuristically split such suffixes. Use explicit whitespace-separated source assertions
  for comparisons. Noncanonical identifiers not included in these documented supported
  forms are not universally parsed. Unsupported URL hosts are never contacted and
  no title-based DOI/ISBN equivalence is inferred.
- No general DOI or ISBN conformance certification, side-channel timing guarantee,
  external resolver validation, corpus migration or production load test. Current
  two-tool/maximum-five-result contract stays intact. No evidence from this functional
  fixture proves semantic retrieval or QA gains.
