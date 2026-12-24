# L1: reviewed local source catalog, fixed per candidate deployment

The old H1b operator (target format 1, pinned E2 publisher test metadata and
synthetic fixtures) remains supported. Target format **2** allows the trusted
local operator to review additional source documents in a separate data-only
catalog: adding a new reviewed source to a **new candidate deployment** does
not require editing the Python loader. This prototype pins one catalog SHA
when the dedicated database is provisioned. In-place catalog rotation,
withdrawal-by-editing-JSON, return of revoked grants, and real production trust
are deliberately unsupported. Explicit revocation/retirement of already
imported evidence uses the existing H1b operator and never relies on JSON edits.
Ordinary MCP hosts have only search and fetch. No crawler, public endpoint,
model generation, private database copying or automated copyright decision.

## Authority boundary and workflow

The trusted preprovisioner manually reviews source rights, exact page spans and
recipients, then puts the raw-byte SHA256 of that independently reviewed
catalog in target format 2 as `review_catalog_sha`. The existing DB
singleton stores the derived policy SHA:
`sha256(canonical_json(["operator-policy-v2", sorted(allowed_principals), review_catalog_sha]))`.
The marker plus target binding protects the catalog from replacement/legacy
profile downgrade. The active digest cannot be changed by the CLI. A caller
who invents a catalog and computes its own SHA, or changes target format/hash,
has not altered the separately preprovisioned policy. This is a candidate
integrity boundary under a trusted administrator, **not a signature,
independent reviewer identity verification, or protection against a malicious
DB owner**. The operator may revoke an existing grant; prior successful operation
replay is historical no-op. Catalog-wide withdrawal/rotation needs a future
transactional reviewed policy change and explicit revocation of affected
previously imported items. Until then, stop using a catalog whose approval
becomes invalid, withdraw affected items and provision a fresh candidate with
new approval if needed. No assertion of dynamic rights revocation from external
publisher changes.

Use the H1b private operator credential and target, and the explicitly reviewed
catalog, with a separate requested grant manifest. Exact raw catalog SHA must
be supplied independently (do not just compute a SHA from an unreviewed
upload). The CLI checks actual DB marker/roles before reading the PDF/catalog,
then validates again in the dry-run or locked apply. There is no download or
untrusted live URL lookup. On-disk approved artifacts must be private,
operator-owned regular files (final symlink denied), plain filenames within
the explicit source folder. The catalog contains metadata only.

```bash
# Private directory and credential; example paths are not public.
PYTHONPATH=backend python -m app.evidence.operator_cli dry-run \
  --target private-target-v2.json --manifest requested-grants.json --plan private-plan.json \
  --review-catalog reviewed.json --review-catalog-sha "$REVIEWED_SHA" --pdf-dir /private/sources
# Review exact plan; same inputs and approved plan SHA required within 300 sec.
PYTHONPATH=backend python -m app.evidence.operator_cli apply \
  --target private-target-v2.json --manifest requested-grants.json --plan private-plan.json \
  --review-catalog reviewed.json --review-catalog-sha "$REVIEWED_SHA" --pdf-dir /private/sources \
  --plan-sha "$APPROVED_PLAN_SHA"
```

Catalog format 1: `catalog_id` UUID, positive revision, deployment UUID,
reviewed_at UTC, reviewer label, purpose `reviewed-excerpt-external-transfer`
and source list. Each source requires approval_id, source_type
(`cc-by-pdf` or `synthetic-text`), canonical source_identity and DOI
(lowercase normalized DOI, no DOI for synthetic), title, attributed authors,
year, publisher URL, explicitly reviewed citation_base PDF URL, exact
license_url, human-review rights_basis, license_evidence, artifact plain
filename, artifact_sha PDF byte SHA, page_count, fixed normalization,
external_transfer=true, explicit recipients, exact excerpt list. Every excerpt
must carry excerpt_id, physical page/start/end, exact text_sha, scope
(`reviewed-authorial-prose` or synthetic prose), external_transfer=true,
and its own explicit recipients (subset of source recipients). Profile currently
requires human-reviewed authorial prose **CC BY 4.0** and known exact edition or
operator-authored synthetic **CC0**. The operator actually checks publisher
evidence, exclusions and review status before provisioning; program checks
declared scope and exact bytes, not whether a website legally licenses content.
No publisher URL/domain, DOI, publicly downloadable PDF or license string on its
own establishes rights. Unknown licenses or unsupported formats remain denied.
New real source identity derived deterministically from DOI; existing two
H1b test DOI aliases are excluded to prevent alias-based reintroduction.
Source and chunk locators plus H1b immutable IDs/tombstones remain authoritative.

Requested-grant manifest format 1, as before, but each addition is
`{"kind":"reviewed","catalog_sha":"...","approval_id":"...","excerpt_id":"...",
"edition":"<artifact SHA>","excerpt_sha":"<exact slice SHA>","principals":["..."]}`.
All grants intersect target allowed principals, source reviewed recipients and
excerpt reviewed recipients. Unknown span, inline synthetic body on format 2,
unreviewed source/recipient or unexpected catalog fields are rejected.
Only approved exact excerpt bytes are stored. Source artifact, adjacent
context, review details, private path, credentials and whole paper are not
stored/exported. Plan/event include approval catalog ID/revision/digest,
source/section approval IDs and authority hash without source passage. No vector
import or ranking changes in this milestone.

## Reproduce isolated test

Requires candidate dependencies including pypdf 6.21.4, pinned SDK, PostgreSQL
and pgvector binary installation. The harness creates a fresh temporary loopback
cluster and separate privileged operator / read-only serving roles. It neither
accepts arbitrary DB DSN nor touches a pre-existing database. It automatically
creates/deletes a private catalog and fake fixtures with ephemeral principals.
The new source is a previously licensed and independently reviewed E3 publisher
edition: Liu, Zhu & Chen 2022, DOI 10.3390/math10101675,
[official publisher](https://www.mdpi.com/2227-7390/10/10/1675), 33 physical
pages, CC BY 4.0, PDF SHA
`aa97a57e7f6bd7002dace816e49303ed0a7b436fc73f06f593dc4fe14384625a`.
Publisher PDF locator and reviewed offsets from the exact E3 frozen manifest.
Obtain the specific publisher edition independently; a different version is
not interchangeable. No PDF is distributed in this repository.

```bash
mkdir -p evaluation/mcp_approval_catalog/.local-run
PYTHONPATH=backend python evaluation/mcp_approval_catalog/run.py \
  --pg-bin /absolute/local/pg/bin \
  --scratch "$(pwd)/evaluation/mcp_approval_catalog/.local-run" \
  --out "$(pwd)/evaluation/mcp_approval_catalog/.local-run/results.json" \
  --pdf /private/approved/privacy.pdf \
  --metadata "$(pwd)/evaluation/mcp_multisource_retrieval/frozen/corpus-metadata.jsonl"
```

Only the metadata-only test receipt is saved for repository sharing. The SDK
tests use the official local TCP client and harness fixture principal identity,
not a public OAuth host. They exercise exact scoped search/fetch, cross-principal
hidden/unknown equivalence, no management tools, plus external review profile
negative controls and permissions mutation. No model calls. Test confirms the
new approved source without adding its DOI/version to the loader. The allowlist
catalog is an approval snapshot, not live external rights surveillance.

## Actual final receipt

`verified-receipt.json`: PG 16.16 / pgvector 0.8.7, 32 named checks,
26 real CLI calls, 12 actual local SDK search/fetch tool calls, zero LLM
calls. Three independent licensed-slice additions of this one exact paper, one
synthetic excerpt, no adjacent hidden text. In particular the catalog and
source artifact both changed after planning in separate negative tests; neither
could write. Final counts (papers/chunks/releases/grants/vectors/events/tombs/
generation): 2/4/4/4/0/3/1/3. Catalog replacement/downgrade refused. The original
H1b external pinned-profile end-to-end re-run also passed 44 named checks,
42 CLI calls and 13 SDK tool calls; see `h1b-regression-receipt.json`.
Both disposable clusters stopped/deleted. No claim of production deployment,
independent licensing authorization beyond the previously verified test sources,
or overall RAG quality.

A separate new native cluster independently reproduced [the 32 checks and exact receipt](independent-replay.json), including 26 local operator CLI invocations and 12 SDK search/fetch calls. No rights are inferred from the DOI, publisher host or HTTP accessibility.
