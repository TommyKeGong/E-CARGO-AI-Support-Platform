# Optional private available-sources resource

This is a **candidate-only opt-in** protocol resource for the protected HTTP
candidate, not a new tool or global bibliography. Default HTTP and local stdio
remain unchanged. The fixed URI is ecargo://available-sources. A configured
candidate advertises one static resource, zero templates, exactly the existing
search/fetch tools. No real commercial host or viewer was connected.

## Operator manifest and decision model
Optional candidate config key available_sources_manifest points to a private
operator-owned JSON file (relative to config or explicit operator path). On POSIX
it must be a regular non-symlink 0600-style file, maximum 65536 bytes; exact
schema, no wildcard principals/clients, up to 64 rows total and 16 per
client/principal. Duplicate identifier approvals within a context reject the
entire malformed manifest. The manifest is independent of excerpt approval and
must be separately operator-reviewed. Its top-level exact keys are resource,
issuer, rows. Each row has exact keys:
- client_id and principal (both explicit, no wildcard)
- anchor_id (one exact immutable ev1 evidence ID)
- edition and excerpt_sha256 (full SHA256)
- title, doi and isbn (exactly one DOI or ISBN, ISBN checksum validated)
- current (boolean), expires_at (integer Unix time), permission
  (literal explicit-bibliographic-list).

The manifest binds the configured issuer and full canonical resource audience.
The SDK resolves the verified token principal and client; a distinct registered
client for the same principal must have its own explicit catalog row. On each
read, the private manifest is re-read from disk and each row evaluated against
the same read authorization and fresh SQL fetch as existing evidence, including
current grant/transfer permission, exact anchor ID, title, edition, DOI or ISBN
and text SHA256. A missing/expired/noncurrent/revoked/mismatched row is omitted,
not replaced by some other visible evidence. Other valid rows remain. Owner
can atomically withdraw a catalog row independently of excerpt grant; either
withdrawal is effective on next resource read. Returned content is only the
approved title, edition digest, DOI or ISBN and current=true flag; no excerpt,
internal IDs, injected operator attributes, URL, private principal, count of
hidden sources or latest-version inference. The flag means explicitly designated
current in this scoped manifest, not a claim about scholarly latest revision.
Empty catalog is not proof of lack of literature. Malformed configuration or
database failure returns a fixed generic unavailable error, never a partial
inventory, and operator readiness returns generic503; valid replacement recovers.

## SDK compatibility / cache
Configured modern protocol 2026-07-28 emits actual raw ttlMs=0/cacheScope=private
for resources/list, resources/templates/list and resources/read. Legacy
2025-11-25 raw responses omit the protocol hints (client model has defaults),
so no legacy protocol cache guarantee. Both actual HTTP response paths
emit Cache-Control: no-store, private and Vary: Authorization when opt-in;
this is defense-in-depth, not a claim about commercial host caching/rendering.
No subscriptions or resource templates. Optional imports are lazy: constructing
default adapter imports no catalog/operator/SQLAlchemy/SQL repository, so source
kit/wheel allowlists need no new runtime module for the default stdio path.
Clean packaging of the next committed snapshot is separately verified by its
maintainer. Prior J4 extracts and frozen N1 receipts remain untouched.

## Reproduce
```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python \
 evaluation/mcp_available_sources/run.py --fixture-dir ../e2-frozen \
 --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_available_sources/new-run.json
```
Actual F1 candidate/native private PG using two pinned previously approved
CC BY prose excerpts; no existing DSN, production grant, model, provider or
outside host. Fixture-only catalog approvals and keys are generated and removed
inside the isolated harness, never persisted or offered to users.

Final-auth receipt: actual default list-empty and read unavailable, OAuth
anonymous/expired/wrong resource/wrong issuer 401 and missing scope403;
legacy and modern SDK two distinct readers, same principal different client,
valid empty reader; visible unlisted second excerpt hidden; same-session DB
grant/manifest/transfer withdrawal reflected with other valid rows preserved;
wrong edition/hash/expired/noncurrent row hidden; seven malformed/overbound/
binding/private mode errors all uniform and readiness503; actual DB permission
failure resource unavailable and readiness503, restore recovers. Raw hint and
HTTP headers verified via SDK transport event hook; no response body text stored.
Both DOI cards exercised with live SQL; ISBN format/checksum checked separately
as local identifier unit logic, not a live ISBN retrieval or proof of book rights.
Default N1 synthetic guidance trace reproduced byte-identical; existing candidate,
protected, wire and stdio-pack regressions: 18 passed. Results scoped solely to
the isolated fixture; not deployed, not a new tool, no host-level capability
or live commercial-UI claim.

Final maintainability pass: the manifest reader now applies the stdio pack's
stable-read convention with before/after descriptor stat and current-path
non-following stat, matching identity, size, timestamps, mode and owner;
strict UTF-8 and size bounds apply. An ordinary deterministic atomic operator
replacement during a read is rejected, and the next complete replacement
reads successfully; malformed UTF-8 is rejected. The final formatted and
lint-clean candidate is verified by final-stable.json, which repeats the
real PG/SDK legacy+modern authorization, revocation, failure/recovery and
raw-wire cache checks. All 18 existing regressions passed after this edit.
This does not recall already-delivered data or establish host cache behavior.
