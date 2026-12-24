# K1 identifier resolution contract — frozen design (no implementation or database run)

The public evidence-tool contract stays exactly `search(query)` and `fetch(id)`. This is a
functional source-resolution change, not a semantic question-answering, rank-quality,
new indexing, or multi-source orchestration experiment. Before implementation, wait for
the separate J1/J2 backend candidates to be fixed and the parent to authorize edits.

## Motivating observations and scope

The existing service uses a single regex match for each identifier type and removes
some punctuation before authorization lookup. Parent observed two synthesis cases:
`What about 10.5555/ficta?` returned empty despite the fixture's unpunctuated identifier;
a comparison naming two different DOIs returned only the first. These are hypotheses
for the new fixture; the reviewer has not run any database or MCP test.

Use an in-memory repository and actual isolated SQL/SDK loopback integration over
owned deterministic synthetic evidence. A later public-paper confirmation may reuse
only already-approved, pinned CC BY 4.0 publisher versions of AGRA
(`10.3390/app162010298`) and training (`10.3390/buildings13020482`) as in E2,
verified by the existing metadata/hash reconstruction. No private corpus, live database,
external resolver lookup, new literature download, model call or paid provider.
Never take a reader identity from tool input. No source data, authorization material or
production config in test receipts.

DOI suffixes may contain printable punctuation, and resolver URLs interpret certain
characters as URL syntax rather than DOI content. An ISBN distinguishes a publication's
particular version/format and may be presented with separators. The authoritative
catalogue is the authorized release snapshot, not a syntax classifier, resolver,
registry download, or a guessed relationship between identifier types.
Reference: [DOI Handbook, numbering and syntax](https://www.doi.org/doi-handbook/DOI_Handbook_Final.pdf),
[DOI resolution documentation](https://www.doi.org/the-identifier/resources/factsheets/doi-resolution-documentation),
[International ISBN Agency: ISBN structure](https://www.isbn-international.org/content/what-isbn/10).

## Acceptance rules

1. **Literal first, within authorization.** Recognize explicit DOI occurrences (bare
   DOI, case-insensitive DOI label, `doi:`, and explicit `doi.org`/`dx.doi.org`
   resolver URL). Preserve suffix punctuation, slash levels, internal parentheses and
   percent characters unless a deliberately recognized wrapper or URI layer accounts
   for them. For a bare DOI preserve its original suffix shape; normalize only existing
   canonical case rules. Query the *authorized export corpus* with exact metadata
   equality for the whole literal before considering any shorter interpretation.
   Never conduct an unscoped existence check; no hidden-row or unavailable-license probe.
   If both the literal and the peeled interpretation are visible, the literal wins.
2. **Bounded, conservative syntactic fallback.** If the literal has zero authorized
   rows, evaluate progressively shorter possibilities obtained from a finite sequence
   of terminal ordinary sentence punctuation (period, comma, semicolon, colon, question
   mark, exclamation mark) and clearly surrounding quote/bracket wrapper closers.
   Check each layer against the same caller's authorized source data before moving
   to the next. Preserve any already meaningful portion of a suffix, particularly a
   paired internal parenthesis/bracket or slash. A terminal excess closing bracket can
   be treated as a formatting wrapper only after its exact literal failed; paired
   interior brackets must never be removed. Do not strip opening/internal punctuation,
   remove suffix segments, normalize Unicode lookalikes or guess another prefix.
   Stop on the first visible exact candidate, not on the candidate with the best
   lexical score. No fallback to unscoped lexical/dense retrieval after an explicit
   identifier fails. Bound peeling by the existing query length (512), cap candidate
   count, and apply no remote network lookups.
3. **Resolver URI layer.** Explicit HTTP(S) resolver URLs are parsed as URLs, never
   visited. Host comparison is exact and case insensitive, not substring matching;
   use only resolver hosts `doi.org`, `dx.doi.org`. Recognize the DOI path, not URL
   query or fragment as DOI suffix. Decode valid percent-encoding once for resolver
   path syntax, not repeated or malformed encoding. Escaped punctuation is
   intentional literal DOI content (for example `%3F`); do not peel the decoded
   escaped character if no authorized exact match. Bare DOI text is not a URI and
   is not percent-decoded. A resolver URL enclosed in ordinary text punctuation may
   be safely unwrapped, while a literal path slash must remain. Do not guess DOI
   identity from arbitrary external URL paths.
4. **ISBN.** Accept explicit `ISBN`, `ISBN-10`, `ISBN-13` with common spaces,
   colon, grouping hyphens; a full standalone 10/13-digit ISBN may be recognized
   only as an unambiguous whole-query form. Case-fold a terminal X only in ISBN-10,
   remove permitted grouping separators, and require proper length/shape and check digit;
   an incorrect label, malformed or absent ISBN returns no explicit-source matches.
   Do not strip internal unknown characters, match a valid prefix of a longer number,
   convert ISBN-10 to ISBN-13 by default, or infer equivalence with DOI from format,
   title, or source name. Unlabeled numbers embedded in ordinary natural language are
   not ISBN assertions.
5. **Repeated versus distinct source assertions.** Identify all occurrences, preserve
   URI boundaries, deduplicate verified same-type canonical literals (case, URI
   representation, ISBN grouping), and do not treat repeat mentions as multiple
   sources. For trailing sentence punctuation, only collapse the occurrence once both
   have the same authorized exact resolved DOI; if no rows are visible for identical
   raw normalized literals, still treat that as a repeated unknown. Two different
   authorized identifier variants (including punctuation-bearing ones) remain distinct.
   Different plausible literals with unresolved ambiguity stay conservative: a request
   naming two distinct sources must never silently become a first-source-only search.
   Do not assume that a DOI and ISBN describe the same entity merely because both
   exist, are adjacent, or share a source label. Until a separately reviewed canonical
   equivalence mechanism exists, require separate requests for mixed identifier types.
6. **Uniform multi-source guidance.** For two or more different explicit identifier
   assertions, return one fixed, actionable tool-level error/message:
   `Use separate search and fetch calls for each explicit source identifier.`
   Do not include excerpts, results, identifiers, source counts, authorization state,
   existence assertions, titles or source identifiers in this error; do not disclose
   which identifier caused the outcome. It is the same for all combinations of known,
   hidden, absent, unauthorized and mixed identifier types. Existing result schema
   and tool signatures stay unchanged; do not add a custom field to `Results`. The
   client can execute individual `search(query)` followed by `fetch(id)`, still
   subject to existing cap, ACL and licensing.
7. **Authorization and noninterference.** Single unknown, unauthorized, withheld,
   revoked and invalid explicit identifiers give the same empty result
   `{"results":[]}`, with no ranker call over unauthorized material and no fallback
   to unrelated evidence. The authorized snapshot is the *only* visibility oracle.
   A hidden literal punctuation variant and an absent literal variant must be
   indistinguishable to a reader who sees the same authorized base variant. If an
   allowed safe peel reaches an authorized base, both snapshots yield that base; if
   no allowed visible variant exists, both are empty. Do not query a global catalogue
   to try to tell these worlds apart. This preserves export boundaries, not a claim
   that inferred punctuation is globally correct. A caller who sees a distinct literal
   edition will obtain that literal instead. A revoked old fetch ID remains unavailable
   even if another visible edition exists. Do not distinguish hidden from nonexistent
   in tool results/logs/messages; general side-channel timing assurance is not claimed.
8. **Budget preservation.** Existing query length limit, max five search items, exact
   ID/edition fetch, current ACL/transfer checks at every search and fetch, and
   lexical/dense/hybrid ranking within the resolved authorized source stay intact.
   Nonidentifier queries use the unchanged lexical/dense path. No broad source
   allowlist, direct data route, schema expansion or model-generation step.

## Frozen synthetic case families

The machine-readable `frozen.json` defines test-only rows, visibility states,
expected results and test queries. All reference IDs are symbolic fixture labels;
the executable test must derive actual content-based evidence IDs from constructed
`Evidence` rows. Every expected selected source is to be tested both through the direct
service and actual SDK search/fetch on disposable SQL, validating its exact canonical
metadata and synthetic text. Do not add special casing for ID strings.

- Compare both real identifier-bearing variants with a base-only snapshot, and a
  hidden-variant versus no-variant snapshot. Assert single-literal result equality
  across the hidden/no-variant worlds; constrain ranker argument rows and SQL
  visibility, not just the final five outputs.
- Compare multi-source guidance across all availability permutations, one/both
  source types, and mixed metadata on the same invented row without verified
  equivalence. Two distinct identifiers must yield the fixed guidance even if only
  one is visible. Repeated exact same-type identifiers must perform one scoped
  search. A syntax ambiguity should not broaden source scope.
- Test ordinary invalid/absent and denied controls with explicit identifiers and
  natural language that otherwise matches a visible passage; verify identical empty
  shape and no unrelated fallback. Test direct fetch before and after grant withdrawal.
- Prove actual loopback SDK tool schemas remain `search(query)` and `fetch(id)`.
  SDK error string and content for multi-source guidance must be identical for the
  availability permutations. Record statuses/booleans and sanitized counts only.
  Use normal syntactic conformance cases; no adversarial request payloads, private
  access, real platform login or external URL fetches.

The cases are frozen before the implementation starts and before checking candidate
results. Later additional diagnostic cases, if necessary, must be marked separately;
do not edit expected cases to make an implementation pass.
