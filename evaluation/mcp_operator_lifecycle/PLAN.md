# H1b — offline candidate-only corpus operator (proposed; not implemented)

The candidate MCP endpoint continues to expose **only** search and fetch. This is
a separate local operator process for an explicitly preprovisioned, disposable
candidate PostgreSQL database. Never run against the Research Copilot/Personal
RAG database, never bulk-copy an existing corpus, never expose a management tool
or HTTP route, and never contact a model service. The source PDFs remain outside
the service and source control. This plan does not authorize production changes.

## 1. Target and privilege boundary

Preprovision a separate database/role pair and an operator-owned
`mcp_operator_state` singleton (format version, random deployment UUID, monotonic
generation, approved policy-root SHA256); append-only `mcp_operator_events` (operation
UUID, prior/new generation, manifest SHA, plan SHA, action, metadata-only diff
and outcome, timestamps). Provision core tables and triggers before any command.
Require explicit --target with candidate deployment UUID, db name, and exact
loopback endpoint, and an independently preprovisioned marker match. Require
explicit operator identity/role and a separately privileged read-only serving
role, reject wildcard grants and shared/production/default databases. Use a
fixed trusted schema/search_path, no fallback DSN or env-derived project
connection; credentials supplied locally, never logged. Verify actual
current_database/current_user, endpoint, marker and table shape/fingerprints,
required trigger existence/enabled bindings, privilege separation and that the
server role cannot write or create. A marker alone is not authority to provision
an arbitrary DB: no operator-side CREATE DATABASE, schema migration or marker
creation. Any mismatch, missing marker or unexpected contents is a hard failure.
Only trusted local roles can mutate core rows; operator transaction locks below
make accidental direct edits detectable, not protect against malicious DB owner.

## 2. Strict operator input; evidence provenance

Use two distinct manifest classes, strict versioned JSON with no duplicate
keys, unknown keys, arbitrary path traversal, nonregular files, unbounded lists,
or unrecognized principals. Owner-controlled local input (verify regular file
and permissions; hashes over the exact bytes actually consumed). Explicit
operation UUID, expected generation, expected policy SHA and source-head state,
action and exact item/grant diff. No implicit 'sync all grants', no implicit
permission inferred from ingest. One trusted approval manifest per operation;
an approval hash by itself is not a signature or authority. Explicit operator
confirmation of rights and principal; in production a separately authenticated
policy issuer would be needed. Mark selection as authorial prose and review
status; unsupported license/third-party material/unverified version, scope or
author is deny, not 'best effort'. Reject unexpected source/excerpt/rights
changes even if another field hashes correctly.

- Synthetic fixture: explicitly synthetic and locally authored, no real source
  identity/DOI, deterministic text and local synthetic provenance; operator
  attests right to transfer and explicit test principal. No fabricated license
  assertion for real documents.
- Real candidate: only two previously verified CC BY 4.0 publisher editions
  from E2 frozen manifest, not a replacement download: AGRA DOI
  10.3390/app162010298, 35 physical pages, SHA256
  758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14;
  training DOI 10.3390/buildings13020482, 16 pages, SHA256
  c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3.
  Publisher canonical pages
  https://www.mdpi.com/2076-3417/16/20/10298 and
  https://www.mdpi.com/2075-5309/13/2/482. Exact publisher source/version, title,
  authors, attribution, license URL, scope of permitted onward transfer and any
  adaptation disclosure are independently asserted from the pinned approval
  metadata. No other paper automatically eligible. No internet access during
  import. Verify actual PDF bytes+page count, then exact deterministic extraction
  version (pypdf 6.21.4, existing frozen normalizer), normalized physical-page
  1-index + start/end range and text SHA. Reconstruct from source bytes; do not
  accept arbitrary caller-supplied passage text. Exclude figures/tables/references,
  reproduced third-party elements and uncertain passages. Require each exact
  span and principal to be explicitly listed. Preserve publisher provenance and
  disclose normalization; do not confuse normalized page offsets with DB offsets.
  License scope allows approved excerpt transfer to that principal's model client,
  not automatic onward rights for other users or other paragraphs. No PDFs,
  full-page text, neighboring context, document embeddings or raw user messages
  persisted. Temporary normalized pages in memory only. No formula tasks.

Persist only approved excerpt in `paper_chunks.chunk_text`; deterministic chunk
identity from document hash, physical page and normalized char bounds/text SHA;
stable deterministic per-document chunk_index with unique constraint (append
new ordinal under lock; don't renumber existing rows). `papers.content_hash`
is original PDF SHA; source_filename is sanitized public name, never machine
path. No section rows containing full paper; no legacy vectors. The release
references exact document/chunk with start_char=0, char_count=len(excerpt), in
Unicode codepoints; source page range/digest is in the locator and metadata-only
immutable approval receipt. Construct the existing Evidence object and compute
its ev1_ ID; verify it decodes identically across the actual SQL bridge. Existing
SQL does not check papers.rights_status as authorization; it requires live
external_transfer true AND exact per-principal grant AND correct doc hash, chunk,
range. Treat approved rights_status as informational and enforce explicit release
and grant predicates; verify no stray grants.

The existing papers DOI and content_hash columns are each unique. For this MVP,
keep one active edition per DOI, and use distinct immutable document IDs per
hash; do not mutate a paper hash or chunk bytes in place. During explicit
replace-version, revoke old releases/grants and remove old excerpt rows/paper
(after FK checks) within the same transaction before inserting replacement rows.
Record old version/IDs and hashes as tombstones in the event history even after
text deletion; reject active source duplicates. New edition requires fully
independent verified metadata and approved spans; no automatic transfer of old
grants. No parallel editions feature or schema rewrite. Use release DOI for
source queries exactly as normalized by current bridge.

## 3. Dry-run, apply and rollback

`operator dry-run --target T --manifest M --out P` uses only read-only DB access,
no provider/model calls or writes. Verify targets and rights, recompute expected
IDs, snapshot current sorted metadata (including actual stored excerpt hashes,
all release fields, exact grants, vector profile/hash/identity and existing
source/status and event head; no text or vectors in report). Include current
generation and target UUID/database/role, source heads and tombstones, approved
policy SHA, canonical manifest and raw manifest SHA, source file SHAs, exact
principal+item actions and preconditions in canonical versioned JSON plan.
Include created/expires (e.g. 10 minutes UTC), operation UUID, deterministic diff
hash, explicit destructive/replacement counts. Return plan SHA for explicit
operator apply --plan-sha, not a remote authorization token. Plan integrity checks
are over canonical payload (exclude self-hash); retain full private plan locally,
no public source excerpts or secrets. Dry-run never creates tables, grants,
vectors, processes, or runtime config.

`operator apply ... --plan P --plan-sha APPROVED --manifest M` reads exact
bounded input bytes again, checks SHA, target identity, expiry and approved
policy, then uses one `engine.begin()` transaction with exclusive advisory
operator lock, locks singleton/event head and tables in fixed order (writers
serialized, serving SELECT allowed), checks generation + actual snapshot and
all per-action preconditions again. Do not trust only a previously read state
or a user-supplied plan; independently recompute manifest parse, rights/IDs and
diff from the locked state and require equality. If any unexpected mutation,
role/target/schema/trigger mismatch, stale expiry/version/policy, or conflicting
operation UUID, rollback. Count/size limits; no raw text in output/logs/exceptions.
Either apply all approved changes plus event head/audit row and advance generation
once, or none. Validate postcondition via decoded permitted SQL for every changed
grant/release and expected absence of revoked/retired IDs prior to commit. No
serving outage assumption; in-flight reads before the commit cannot be recalled.
Commit is visibility point for subsequent new requests. Manifest+plan+receipt
and source SHA retained locally; failure rollback leaves core tables and prior
ledger generation untouched; write failed status only to local operator log (no
DB false success). Recovery is a new planned operation, not a direct DB restore
which silently regrants old data.

A standalone `index_approved_excerpt(engine,...)` opens its own transaction,
acquires FOR SHARE-equivalent locks on permitted joins, and performs the local
encode+upsert inside it. **Never invoke it from the outer import transaction**:
it would see uncommitted grants as absent or block, and commits independently.
MVP import/revoke atomic in lexical mode, no encoder at all. For optional dense
activation, first phase may leave newly granted excerpts with no vector (not a
silent complete hybrid deployment; status pending and lexical readiness only).
Preferred future minimal refactor is an internal helper accepting existing
Connection (same _check_lifecycle, _bound_select, decoded, profile and upsert),
with public engine wrapper unchanged; encode only approved excerpt bytes using
pinned local encoder, validate dimensions/hash, then store and commit in the
same outer transaction if all-or-nothing vector import is required. If using
separate post-import indexing, plan a distinct audited operator stage, lock/recheck
current grant/receipt/edition and compare generated text SHA before writing. No
model invocation on denied items. Never copy legacy chunk_embeddings. Test
vector rollback/invalidation before enabling dense. Existing UPDATE/DELETE
triggers on releases/grants purge matching excerpt vectors (TRUNCATE triggers
purge all); DELETE the grant and explicitly retire release as necessary, don't
rely on changing the paper or chunk alone. Validate trigger body/fingerprint and
function binding (the current _check_lifecycle checks name/function/enabled state,
not body). Avoid UPDATE of unchanged rows: the trigger would unnecessarily clear
valid embeddings. Source unlink/GC only after grant/release removal and no remaining
references; vectors should be absent by trigger within that same transaction.

## 4. Idempotency, changes and tombstones

Use explicit actions `add_excerpt`, `grant`, `revoke`, `retire_excerpt`,
`replace_version` (and later explicit `regrant` if policy allows). No upsert that
replaces approval metadata, deletes all then reimports desired manifest, or
'repair' missing grants implicitly. For exactly same successful operation UUID +
manifest SHA + approved plan digest, return historical successful receipt and
current generation/status, no DML; note it does not imply currently active
permissions. Expired old plan may be inspected for previous receipt without
reapplying. Reuse UUID with differing parameters fails. A new identical manifest
with old expected generation or source/ACL state fails stale instead of reviving
a grant; even if current state coincidentally identical, generation/event head
differs. A fresh operation asserting an already-present exact grant may be a
recorded no-op only after current-state checks; never touch release rows/vectors.

Revoke records (principal,item_id,revocation generation) as durable tombstone,
deletes only the grant, and purges derived vector. Other authorized principals
remain if licensed. Retire records permanent item tombstone and removes all grants,
release, derived vectors and unneeded text, so old item IDs cannot be reused by
later add; version replacement retires all old source IDs with source-head revision.
Old-version or revoked known ID must behave indistinguishably from unknown in
search/fetch/protected receipt for affected caller. Revoked grant may only return
after new explicit reviewed regrant referencing latest tombstone and fresh policy
authorization, never from initial import; for MVP reject regrants entirely.
Retired IDs/versions cannot be resurrected even via regrant. Generation increases
on successful state-changing transaction. Operations need expected prior existence/
absence of specific rows and explicit new grants (no wildcard). Adding a new
allowed slice does not change an existing valid ID. Never claim cryptographic
deletion from backups or recall previous external responses; only current
candidate service visibility and local operational deletion.

## 5. Acceptance matrix (isolated candidate; not performed here)

1. Dry-run target mismatch/production-like db, unsupported role, missing marker,
   mutated marker/schema/trigger, stale generation/policy, input file tampering,
   duplicate keys, unknown license/principal, rights scope unknown, unknown
   edition/PDF hash/offset/out-of-range and wrong passage SHA reject; no DB writes
   or code/provider loads. Positive synthetic fixture, then small exact subset
   of the two approved licensed PDFs. Source SHA/reconstruction recorded.
2. Apply preauthorized manifest, expected counts, deterministic release IDs;
   partial failure injection after first row rolls back all rows including ledger
   and vectors; replay same UUID no DML; conflicting UUID/digest fails.
3. Real read-only MCP SDK client search and fetch, exact DOI, wrong principal,
   guessed item ID, unknown source, no-hit; protected receipt authorized and
   unauthed/revoked status. Ensure no private/unapproved neighboring text exists
   in candidate DB or tool output, even at ranking stage. Serving role can't
   execute operator/write core tables or alter marker/triggers; no operator tools.
4. Concurrent dry-runs against same generation, first committed apply invalidates
   second, stale snapshot/direct row tampering invalidates plan; concurrent
   operator lock or conflict never partial. Revoke one principal; other grant
   unaffected, vector purge trigger where enabled. Replay old successful import
   returns historical receipt only, cannot regrant. New manifest with stale
   original state rejects; even a new action against tombstoned grant rejects.
5. Incremental authorized new excerpt keeps existing IDs and vectors untouched;
   explicit edition replacement removes prior grants/release/old chunks and
   vectors, leaves permanent tombstones; old ev1_ search/fetch/receipt inaccessible.
   Simulated insertion failure after old deletion rolls back old visibility and
   new state. If exact second real edition unavailable, use clearly synthetic
   immutable version replacement only; never substitute metadata/fictionalize
   license of an actual publisher PDF.
6. All counts/hashes and receipt traces metadata-only. Record actual SQL transaction,
   client HTTP status and SDK tool calls; zero generation/network model calls.
   Existing isolated regression tests and current Web API remain unchanged.
   Model vector smoke separated from lexical core; no production capacity or
   overall retrieval quality claim. Preserve test evidence privately and never
   publish source PDFs, passages, keys or principal identity mappings.
