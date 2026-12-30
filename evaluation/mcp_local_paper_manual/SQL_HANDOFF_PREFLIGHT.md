# Local reviewed evidence to scoped SQL handoff (preflight, not migration)

The local-only reviewed PDF manifest supports at most 32 sources / 500
excerpts. The existing SQL candidate supports independently reviewed L1
catalog at most 20 sources, 300 excerpts per source, 2,000 total and up to
300 actions per operator change; SQL BM25 default 500, configurable
1–2,000. Earlier H1 capacity testing already exercised 95 authenticated
SDK calls and four receipt checks with 2,002 synthetic rows and overflow
refusal. Do not simply raise local caps. The 26-document/1,687-chunk legacy
corpus would require independent source reviews and a deliberate scoped
catalog strategy (including the current 20-source catalog cap) before any
SQL activation. Existing L3 draft/legacy metadata triage, L1 catalog and
H1b operator are the authority chain; this tool supplies a crosswalk and
makes their non-interchangeable IDs explicit.

## Local-only metadata HOLD

Use the existing confirmed local manifest and current grants; no PDF need
be read. The result contains only a selected manifest's metadata, locator,
edition and excerpt hashes, current local grant state, and explicit
HOLD_SEPARATE_SOURCE_AND_RECIPIENT_REVIEW. No text, SQL grant, target
credentials or external permission. Always treat this output as local
private review metadata, not a catalog or authorization.

    python -B sql_handoff_preflight.py local-hold --manifest ABSOLUTE_MANIFEST --grants ABSOLUTE_GRANTS --manifest-confirmation EXACT_LOCAL_CONFIRMATION

## Fixed fictional external-host crosswalk

The separate three-transfer-eligible fixed host fixture can be cross-checked
against an independently prepared L1 synthetic-text catalog, an exact
operator-request file, specified approved catalog and request digests,
deployment UUID, allowed principal set and one explicit recipient. No
catalog is generated or approved by the preflight. The host kit must have
a current explicit grant for every chosen synthetic ID. The selected exact
PDF bytes and physical-page excerpt are revalidated, then the actual
ApprovalCatalog and ReviewedLoader/parse_request check the independently
prepared synthetic text artifact and approved recipient, reviewed catalog
policy digest, exact text/locator/hash and new canonical ID. The tool
rejects local-only, ungranted, revoked, unknown, wrong edition, unrelated
source, changed digest, wrong recipient or mismatched policy. It never
opens the real corpus or uses a CC BY flag as authorization. Actual
preflight takes no DB credentials and has no write behavior.

Illustrative command from evaluation/mcp_local_paper_manual, with backend
directory on PYTHONPATH:

    python -B sql_handoff_preflight.py fictional-preflight --kit ABSOLUTE_FICTIONAL_HOST --manifest-confirmation EXACT_HOST_CONFIRMATION --fictional-host-transfer --catalog PRIVATE_REVIEWED_CATALOG --catalog-sha REVIEWED_SHA --artifact-dir PRIVATE_FICTIONAL_TEXT --deployment EXACT_UUID --principal one --allowed-principal one --allowed-principal two --request PRIVATE_REVIEWED_REQUEST --request-sha REVIEWED_REQUEST_SHA --host-id EXACT_HOST_ID --host-id ANOTHER_HOST_ID

The result maps old PDF evidence ID to new SQL-canonical excerpt ID with
both representation hashes, same normalized text digest and physical
page/offset, **not** an identity alias. SQL L1 synthetic-text uses one
physical text page, no DOI, canonical local synthetic URL and a distinct
artifact SHA; PDF locator matches only because this fixed one-page fixture
is designed that way. Real PDF sources require actual independent L3/L1
licensed review, do not convert them to synthetic-text or invent metadata.
In particular a matching text digest alone cannot map real publication
editions, titles, attribution or rights. The preflight never changes a
local manifest or grants, and its success cannot substitute for the
preprovisioned SQL target, operator dry-run and separately approved
atomic apply. Do not copy IDs or approval decisions across installations.

If a host grant is withdrawn before preflight, it refuses the proposed
handoff. After a successful future DB apply, withdrawing the local host
grant does **not** automatically withdraw independent SQL rights; operator
must run the existing explicit SQL revoke/retire against the new SQL ID,
and verify fetch/no-hit for that recipient. Reconcile active rights before
each deployment release and stop serving on unresolved discrepancy.

## Reproducibility

With the pinned dedicated Python 3.12 environment and backend on
PYTHONPATH, run:

    python -B -m unittest -v test_sql_handoff_preflight

Windows actual 10/10 tests (17.346 seconds). First 9-test development
pass also succeeded. Real subprocess CLI tests use own independently
authored synthetic catalog and exact operator request. Existing L1
catalog/request parser is executed. Two actual local-host and
backend-memory service queries/fetches agree on exact text and locator,
but differ in canonical ID, artifact hash and citations. Wrong-recipient
memory search and old-ID fetch denied, absent query no-hit in both.
These are **not** PostgreSQL/SQL grant, transaction, tombstone, HTTP,
production or cross-user DB tests. The synthetic preflight tests current
local grant withdrawal, not withdrawal of an imported SQL grant.
No actual database or generation was invoked in the Windows test.

Use a fresh isolated native PostgreSQL/pgvector cluster and prior
H1b operator harness to perform the pending actual SQL dry-run/apply
and receipt/withdrawal confirmation. Do not connect to the user's
existing DB or modify the site. Host account/issuer/HTTPS and actual
scholarly source rights remain independent blockers.

## Actual independent cloud PostgreSQL verification

The public branch was separately cloned and the pinned core rebuilt from
exact d2b119bb1884370b2359f0b859f37ff9f139ad2b using the existing pinned
build tools. Linux pure wheel SHA f2565fad05b74f86754dea55845992d6f56f3f11d7c3b4ceb00dce46600b6a36
differs from the previous Windows wheel archive; its runtime blobs and RECORD
were independently verified against the Git snapshot. It was installed in
a new isolated target, not into the existing environment. The actual
PostgreSQL dialect scope query compiled successfully.

The new run_sql_handoff_pg.py uses the existing disposable native cluster
harness, no external DSN, with already installed PostgreSQL 16.16 and pgvector
0.8.7. It exercises the exact fixture preflight, a dedicated format-2
target/operator and restricted read-only role, independent reviewed catalog,
empty DB, actual operator dry-run/apply with wrong-plan denial, two
explicit grants, official MCP SDK in-process search/fetch backed by real SQL,
wrong/unknown/old evidence IDs and unapproved recipient. The local host
transfer grant is withdrawn; preflight refuses while the separate SQL release
remains available, then an explicit SQL revoke plan/apply makes subsequent
same-session search/fetch fail, and the unrelated source stays available.

Actual result: 19 named checks, 5 real operator CLI invocations, 16 actual
SDK calls, no model generation, final papers/chunks/releases/grants/vectors/
events/tombstones/generation = 2/2/2/1/0/2/1/2. New cluster stopped.
See sql-handoff-pg-receipt.json. No existing user database, Qwen/Docker,
real scholarly text, cloud inference, production website or external endpoint.
The two synthetic artifacts are not evidence of actual corpus ranking or
real publisher authorization. There is no automatic bridge between live
host grant withdrawal and SQL release; a separate operator explicitly revokes.
