# P2 retrieval runner pre-pool setup (unscored)

The parent-approved question-only file and original evaluation protocol are frozen:
`query-only.jsonl` SHA-256
`a8f14a08a3a7ebb62c8b809891839e93d2cf36084c896ae7d7c2e7cf9277a857`,
`PROTOCOL.md` SHA-256
`088325718c1bb3d5bcabfc98f193cdda8f9e7a45743e6010f774326dda2e223e`.
No reference answer, nominated passage range, second-review label file,
P1/R1 quality result, or restricted book is an input to retrieval code.
Five historical source pool remains the 315 exact benchmark-to-self passages
already independently fixed; the sixth paper's independently screened,
authorized test-only source artifact and span pool must be frozen separately
before running actual P2. No new human/production approval is implied.

The fixed methods are existing BM25, pinned CPU local exact-excerpt Dense,
and equal-weight RRF Hybrid as in P1/R1. For each of eight prompt pairs,
use the exact `broad_query` with raw/default retrieval (B), exact
`narrow_question` with raw/default retrieval (N0), and the identical
`narrow_question` with R1's frozen post-resolution normalization adapter (N1).
No broad arm source restriction beyond ordinary ACL or any gold-guided
matching. B and N0 differ in wording, so B is descriptive source discovery;
only N0 vs N1 is a controlled normalization pair. Keep one search up to
five unique results, at most five exact authorized fetches, whole-passage
rank-order pack max three excerpts/2,400 Unicode characters. No retries,
tuning or extra calls after outcomes are observed. The original narrow
query alone determines the permitted source; strip only successfully
resolved identifier syntax in the ranking query, preserve semantic words,
and never fall back to unscoped retrieval after an invalid/unavailable
identifier. Production service and defaults remain unchanged.

This is 72 search rows per actual run (8 questions × 3 methods × 3 arms);
the grouped synonyms and controls are not independent new research concepts.
Use separate serial private native PG clusters, a dedicated read-only
benchmark principal, locally signed temporary bearer via official protected
MCP SDK, exact scoped import, independently regenerated pinned vectors
and one independent replay. No external resolver, LLM, paid inference,
public service or real IdP connection. An absent or technically invalid
scope is not an answer/refusal judgment. Preserve raw IDs, source key,
physical page, edition and normalized-page digest/range metadata when
available, exact fetched excerpt SHA-256 and lengths, scope set hash,
method, arm, query SHA-256, per-call counts and ordered packed receipts;
never persist article prose, raw question text, token/credentials,
real source approval claims, qrels or scores in ranks. Independent scorer
handles all geometry, semantic alternative adjudication and source discovery
statistics after the fixed pool and ranks are separately confirmed.

The synthetic-only CLI preflight uses six invented sources (the sixth has
multiple eligible excerpts), an inaccessible seventh fixture row, one known
narrow source and separate absent/other-principal narrowing controls. It
checks one broad authorized scope, exact single-source narrow eligible
set equality, actual stripped-query hash, same query/fetch/pack bounds,
empty unknown/hidden explicit scopes and no broadening. Values are
invented syntax tests only, no actual identifier lookup or books.
No real P2 prompt text or sixth-pool review packets are needed for synthetic
preflight. The real run remains blocked until the independent manifest
and pool hash are provided, all source/page/slice rights checks pass and
the complete experiment code and input hashes are frozen.
