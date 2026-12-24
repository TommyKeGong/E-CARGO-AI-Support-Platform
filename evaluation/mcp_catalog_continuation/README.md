# L2b — reviewed same-edition continuation with exact withdrawal protection

L2 catalog rotation initially inherited the H1b rule that retiring the last
live release of an edition permanently retires the entire edition. L2b is a
narrow candidate-only correction to that rule; this supersedes the historical
L2 README limitation **only in explicitly proved rotation**, preserving ordinary
H1b retirement/replace-version behavior. No new MCP tool, automatic grant,
external inference, production trust or service change.

## Policy

When a rotation retires all current live items of some source+exact edition,
retain the default permanent whole-edition tombstone if the new reviewed
catalog no longer approves that exact edition (or version changed), and never
remove existing version tombstones. If the separately approved new catalog
still includes the same canonical source identity and exact artifact digest,
permit continuity only after proving every reviewed proposed span of that
edition independent of its retired history. The operator is trusted to have
reviewed legal rights; the program checks pinned approval/identity/scope and
exact data, not law or semantic similarity.

1. Reconcile all retired item/location/grant tombstones against committed
   addition receipts, including items retired before the current rotation.
   Current retirement's exact stored excerpt digest and location must match
   prior audit. Missing, ambiguous or inconsistent audited provenance fails.
2. For each continued source/edition, reconstruct each proposed reviewed span
   from its exact artifact and pinned extraction profile, validate digest,
   then use one-indexed physical page and normalized codepoint intervals to
   reject intersection with any retired span (including larger or renamed
   overlaps). A nonoverlapping span may not repeat **complete exact withdrawn
   normalized prose**, including inside a broader span at a different position.
   The same protection applies to future reviewed imports for retired items or
   a previously revoked recipient. Content equality is based on exact
   normalized SHA; not fuzzy, semantic or paraphrase similarity.
3. Group prior digest checks by audited interval length and compare exact
   codepoint windows, limited to the same canonical source+exact edition.
   Maximum span length 3600 codepoints, up to 512 old comparison records per
   candidate, at most 32 distinct prior lengths, maximum 512
   continuation old-span/new-span pairs. A dry-run/apply operation carries a
   shared budget of at most 100,000 candidate-window hashes and 24,000,000
   codepoints of hashed window material (UTF-8 bytes may be up to four times
   that for Unicode). This bound applies per stage, independently recomputed in
   apply; extra history, unsupported locator or budget exceedance refuses,
   rather than silently skipping checks. No full-corpus text scanning. Audits
   themselves use metadata only, with a hard 10,000-row ceiling. If policy needs
   broader review, use explicit manual process rather than weakening this gate.
4. Only after exact proof omit the auto-generated whole-edition tombstone.
   Keep existing item/location/caller tombstones and persist new item/location
   tombstones from ordinary retirement, explicit old caller/item tombstones,
   scope-specific content-digest tombstones and previous catalog digest.
   Plan/receipt capture proof locators and digests. Extra tombstones, withdrawals,
   vector purge and new catalog marker/generation are in a single transaction.
   New reviewed spans are **not** imported or granted by rotation. Require a
   later explicit normal L1 add, and revalidate exact reviewed approval, current
   marker and all tombstones. Ordinary H1b version retirement remains final.
5. Complete withdrawn text embedded in a broader **disjoint** interval is
   detected using old audited length+SHA without storing revoked prose. Partial
   old text copied to a different, provably disjoint position, altered Unicode/
   whitespace that changes the pinned normalized string, and semantic paraphrases
   are not guaranteed to be recognized. The test's source has exact normalized
   synthetic repeats. This is not generalized duplicate detection or a guarantee
   against human rephrasing. An already released response cannot be recalled.

## Run the private real PG/official local SDK fixture

See L1/L2 operator docs for manifest, target, and command formats. No change to
external operator CLI syntax. From repo root, approved local E3 privacy-paper
edition (Liu, Zhu & Chen 2022, DOI 10.3390/math10101675, 33 physical pages,
CC BY 4.0 SHA
`aa97a57e7f6bd7002dace816e49303ed0a7b436fc73f06f593dc4fe14384625a`),
known exact reviewed offsets from repository frozen E3 metadata, candidate
dependencies and installed PostgreSQL/pgvector binaries:

```bash
mkdir -p evaluation/mcp_catalog_continuation/.local-run
PYTHONPATH=backend python evaluation/mcp_catalog_continuation/run.py \
  --pg-bin /absolute/local/pg/bin \
  --scratch "$(pwd)/evaluation/mcp_catalog_continuation/.local-run" \
  --out "$(pwd)/evaluation/mcp_catalog_continuation/.local-run/results.json" \
  --pdf /private/approved/privacy.pdf \
  --metadata "$(pwd)/evaluation/mcp_multisource_retrieval/frozen/corpus-metadata.jsonl"
```

Fixture initially adds a real CC BY span and two synthetic reviewed passages.
One synthetic span retired historically while another remains active; second
recipient then explicitly revoked from shared span. The same normalized prose
also appears at independent locations in the synthetic source. Denials test
historical retired text at a different location, embedded old complete text in
a wider disjoint interval, broader overlap, rename of old location, shared
recipient reacquiring disjoint duplicate, and missing audit provenance. Two
pure CPU budget-control checks separately show too many distinct lengths and
too-small scan budget fail closed. A deliberate SQL constraint at last marker
update tests full rollback of old grants, test vectors and all newly proposed
continuation tombstones. No actual embedding model is used; test vectors are
manual values for purge semantics only.

Valid rotation retires both last live spans without whole-edition tombstones
because newly reviewed same-edition spans are physically disjoint, byte/hash
verified and independent; retains original and additional withdrawal markers.
Two live official SDK sessions observe old allowed/hidden, postrotation empty,
then independently imported new exact real and synthetic content after explicit
grant. Real paper then fully removed from reviewed catalog, permanently
tombstones its edition; later independently approved same edition cannot be
imported. Subsequent attempted same-text different-position add fails even
if catalog structurally lists it. Final DB has only the explicitly approved
new synthetic excerpt. SDK uses private fixture principal, not real public OAuth.
No provider calls, PDFs, raw passages, credentials or private reviewer identity
in the shareable receipt. Disposable cluster stops/deletes on completion.

## Recorded results

Final bounded receipt `verified-receipt.json`: 33 named checks (including
two pure scan-budget controls), 25 actual CLI invocations, 23 actual local SDK
fetch calls, PG 16.16 / pgvector 0.8.7, zero generation calls. Final temporary
database papers/chunks/releases/grants/vectors/events/tombstones/generation:
1/1/1/1/0/7/19/7. The earlier 31-check intermediate receipt is preserved
separately as `pre-bounded-historical-receipt.json`, not final acceptance.

Final real independent reruns of all three previous milestones remain
byte-identical to the original recorded receipts: L2 44 checks/21 CLI/37 SDK,
L1 32 checks/26 CLI/12 SDK, H1b 44 checks/42 CLI/13 SDK. Historical files
unaltered. All four isolated clusters exited/deleted. No public-host deployment,
production permission, new rights review outside this approved fixture, or
end-to-end RAG quality conclusion.
