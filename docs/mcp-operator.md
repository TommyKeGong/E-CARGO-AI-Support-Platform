# Local candidate corpus operator (H1b)

Before there is a release: use the [metadata-only pending review queue](mcp-review-draft.md) to prepare an exact source edition and locations for an operator. A complete draft, even for a CC BY paper, grants nobody access; the release procedure below is separate.

This candidate-only workflow adds and removes approved evidence in an isolated
PostgreSQL database. It is separate from the MCP server, does not add MCP tools,
does not contact LLMs, and must **not** be used against the existing Research
Copilot, Personal RAG or a production database. It is not a general PDF corpus
ingestion service. The only remote-client features remain read-only search and
fetch. For an independently reviewed additional paper without modifying the Python loader, see the [deployment-pinned data-only external approval catalog](../evaluation/mcp_approval_catalog/README.md). It does not permit automatic rights inference or unreviewed catalog swaps.

**Reproducing a PDF excerpt:** pin both the source bytes and the extraction environment. [One fixed-edition diagnostic](../evaluation/mcp_source_reconstruction_profile/README.md) changed normalized output when an optional font parser was present with the same version of pypdf. Use the exact expected page/range digests and the documented verifier's **strict** mode. If verification fails, stop that item or independently review and version a new extraction; do not relax checks or change the computer's global packages.

## Try the disposable smoke

From the repository root with the candidate Python environment (including
SQLAlchemy, psycopg, pgvector, pypdf 6.21.4, the pinned MCP SDK) and an already
installed PostgreSQL/pgvector binary directory:

```bash
mkdir -p evaluation/mcp_operator_lifecycle/.local-run
PYTHONPATH=backend python evaluation/mcp_operator_lifecycle/run.py \
  --pg-bin /absolute/path/to/pg/bin \
  --scratch "$(pwd)/evaluation/mcp_operator_lifecycle/.local-run" \
  --out "$(pwd)/evaluation/mcp_operator_lifecycle/.local-run/synthetic.json"
```

The harness allocates one ephemeral loopback PostgreSQL cluster/database,
creates separate candidate owner and restricted reader roles, loads authored
synthetic data, starts loopback-only official SDK HTTP service tests with
fixture principals, and stops/deletes the disposable cluster. No existing DB
connection string is accepted. To also exercise exact open-access publisher
evidence, add

```bash
  --pdf-dir /absolute/private/folder/with/agra.pdf-and-training.pdf \
  --license-metadata "$(pwd)/evaluation/mcp_licensed_retrieval/frozen/corpus-metadata.jsonl"
```

Use the **specific versions** in the E2 frozen README/manifest: 35-page AGRA
(`758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14`) and
16-page multi-role training (`c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3`).
Publisher URLs: https://www.mdpi.com/2076-3417/16/20/10298 and
https://www.mdpi.com/2075-5309/13/2/482. Both reviewed publisher versions are
CC BY 4.0 with exact slices from the frozen manifest. If an exact edition is
unavailable, omit the licensed test; a different edition cannot be substituted.
The PDFs are never committed. The optional smoke tests three approved excerpts,
not the complete papers, and verifies all stored text-bearing rows equal the
approved excerpt texts.

## How the independent operator works

Preprovisioning is performed by a trusted candidate administrator, outside the
CLI. See the harness's explicit provisioning sequence. The operator requires a
private target JSON file: format 1, deployment UUID, host 127.0.0.1, explicit
port, database named `mcp_candidate_<uuid-without-hyphens>`, dedicated
`mcp_op_<12 hex>` and `mcp_read_<12 hex>` roles, and a finite list of approved
principal IDs; the DB's preprovisioned singleton marker must match that UUID and
principal-policy SHA. It checks actual database/login/endpoint, no broad role
membership, reader default read-only, no reader table/column DML, non-system
schema CREATE, object ownership, database TEMP/CREATE, and required relation
permissions. Operator passwords are local process configuration only
(`MCP_OPERATOR_PASSWORD`), not in target, plan or output. No credentials in Git.
The CLI has no database creation or schema migration mode. Do not reuse credentials
or copy real databases into a candidate.

Example of the two-step **local** workflow:

```bash
PYTHONPATH=backend python -m app.evidence.operator_cli dry-run \
  --target private-target.json --manifest private-change.json --plan private-plan.json
# Review private-plan.json; copy the exact reported plan_sha. Plan lasts 300 seconds.
PYTHONPATH=backend python -m app.evidence.operator_cli apply \
  --target private-target.json --manifest private-change.json --plan private-plan.json \
  --plan-sha "$APPROVED_PLAN_SHA"
```

Manifest fields (strict format 1): operation UUID, expected_generation,
policy_sha, add/revoke/retire/replace lists. The manifest is private, not an
authenticated authorization token; the trusted local operator explicitly approves
the rights and exact principal in it. A synthetic addition requires an explicit
operator-authored synthetic declaration, source name beginning synthetic-,
version/location, body and SHA, and explicit principals. A licensed addition
requires `kind:"licensed"`, frozen_id, edition, excerpt_sha, metadata_sha,
principals and rights declaration
`reviewed-CC-BY-4.0-exact-excerpt-explicit-transfer`; the same --license-metadata
and --pdf-dir must be provided during dry-run and apply. The loader accepts only
the pinned E2 metadata byte SHA and the two exact publisher PDF hashes. It
reconstructs point locations on physical pages from normalized PDF text and
validates each excerpt digest. Only selected excerpt bytes persist; no source
PDF, whole-page text or parent embeddings are stored. The synthetic fixture
edition is a synthetic version identity, not a real PDF SHA.

Apply rechecks target, approval manifest bytes, plan SHA, policy, generation,
snapshot of all dedicated core tables and hashes, trigger definitions,
constraints and proposed change within one transaction; operator writers
serialize by advisory/table locks. Current trigger identity/enabled status is
checked; equality to the dry-run trigger-definition snapshot is **not** an
independent proof of trigger semantics or trust in the database owner. Trust the
preprovisioning administrator and independently validate the installed code,
schema and permissions. Dry-run uses repeatable-read read-only, writes a new
private plan file only, and refuses overwrite. Lease expiry, mutation after
planning, incorrect hash/rights/principal, conflicting IDs or locations fail.
No exception text or evidence body is returned by CLI. Events/tombstones store
metadata and SHA, not text; event rows and private plan files can identify
principals, so do not share them externally. Only aggregate test receipts are
public.

Initial add grants exactly the listed principals. Incremental additions cannot
implicitly update existing excerpts or their grants. Revoking a grant leaves
other principals' rights intact and triggers invalidation of the revoked
principal's stored excerpt-vector. Retiring an excerpt removes all current
grants, release and its unneeded text and preserves durable ID/location
tombstones; explicit replacement requires a fresh, independently approved
source edition, removes old version's releases and stores version tombstones.
Old IDs and locations cannot be silently restored, including replays of
previously approved manifests. History replay of the same committed
operation/manifest/plan SHA is a no-op, **not current authorization**. New
retroactive grants/regrants for an existing excerpt are not implemented in this
conservative MVP. There is one active edition per source. New licensed versions
need an independently reviewed, pinned approval loader extension; the version
replacement smoke is deliberately synthetic.

Lexical import is atomic and calls no model. Existing excerpt-vector purge
triggers are transactional and tested using two manually specified synthetic
vectors, **not real encoder vectors**. No automatic embedding import or
all-or-nothing dense activation in this CLI; any optional subsequent embedding
stage must use the existing independently verified scoped encoding function,
reauthorize exact identity, and report pending vector readiness separately.
No raw paper content, model assets or principal credential mappings in
repository. This smoke does not validate a public OAuth host, all licensed
corpora, performance of answer generation or production operations. It proves
candidate CLI lifecycle and read-only SDK boundary in the dedicated harness;
prior requests already completed by a client cannot be recalled.


A separate [reviewed catalog rotation CLI](../evaluation/mcp_catalog_rotation/README.md)
handles a changed policy without granting newly eligible content automatically.
Live reader sessions see withdrawn results on subsequent calls.
