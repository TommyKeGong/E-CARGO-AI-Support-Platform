# L2: explicit administrator rotation of the active reviewed catalog

Extends [L1 fixed-catalog profile](../mcp_approval_catalog/README.md) with an
independent offline administrator CLI. No new runtime/MCP tools. No changes
to Research Copilot, Personal RAG or any active service. The operator may
rotate the approved catalog in the same dedicated candidate database, without
changing Python code for a new reviewed source and without restarting a
serving process. The old L1 normal import/revoke command still requires the
**current** catalog. No public service or external model call demonstrated.

## Authority and exact workflow

A trusted preprovisioned candidate operator independently reviews the new
catalog bytes and rights evidence; the candidate design does not prove
copyright, authenticate reviewer identity, or provide signed independent
approval. Old and new local target files must be format 2 and identical in
deployment identity, database, loopback endpoint, operator and reader roles,
and principal allowlist; only the independent catalog digest may change.
Catalog lineage uses the same catalog UUID and strictly next revision. No
runtime DML privileges change. Old catalog files and new catalog file are
passed separately, each pinned by its SHA; old marker must match before any
catalog/PDF inputs are parsed. The CLI also requires the exact new reviewed
SHA supplied explicitly by the operator.

Private withdrawal manifest (format 1) includes operation UUID,
expected_generation, old_catalog_sha, new_catalog_sha, revoke (exact
principal/item_id objects), retire (exact evidence IDs). If the new catalog
removes a source/excerpt or citation identity, explicitly retire that ID,
its grants, vectors and unneeded text. If it only narrows recipients, explicitly
revoke affected grants. Missing or additional withdrawals are rejected, and
approval expansion never creates a grant. The new reviewed catalog must retain
the exact metadata/byte identity and permitted recipients of every kept live
item. Old catalog metadata proves that the prior active evidence was a
consistent reviewed slice; unavailable withdrawn source text does not need
re-extraction. Retained excerpts must still match new approved artifact bytes.
Approval of new, not-yet-imported slices is a data-only review at this stage;
their exact PDF/hash/page extraction happens when actually imported using
normal L1 command.

```bash
# All files private; use the dedicated operator credential only.
PYTHONPATH=backend python -m app.evidence.approval_rotation_cli dry-run \
  --target current-target.json --new-target next-target.json \
  --old-catalog current-reviewed.json --new-catalog next-reviewed.json \
  --old-source-dir /private/current-sources --new-source-dir /private/next-sources \
  --approved-catalog-sha "$INDEPENDENTLY_REVIEWED_NEXT_SHA" \
  --manifest explicit-withdrawals.json --plan rotation-plan.json
# Inspect exact plan (short 300-second lease) and approve its exact hash.
PYTHONPATH=backend python -m app.evidence.approval_rotation_cli apply \
  --target current-target.json --new-target next-target.json \
  --old-catalog current-reviewed.json --new-catalog next-reviewed.json \
  --old-source-dir /private/current-sources --new-source-dir /private/next-sources \
  --approved-catalog-sha "$INDEPENDENTLY_REVIEWED_NEXT_SHA" \
  --manifest explicit-withdrawals.json --plan rotation-plan.json \
  --plan-sha "$APPROVED_ROTATION_PLAN_SHA"
```

Dry-run computes exact withdrawal set against active inspected corpus,
requires caller-supplied set to equal it, keeps a repeatable-read snapshot
and emits a new private plan with old/new target, catalog, policy hashes,
operation ID, lineage, generation, snapshot hash and exact diff. Apply rechecks
all of these under the same advisory and table locks as H1b import, performs
withdrawals and vector purge, tombstones old catalog digest, verifies remaining
ACLs are exactly the prior grants minus approved withdrawals and that each
remaining release is covered by the new catalog. The audit and new marker
policy/generation update are part of that **same transaction**. A failure at the
last SQL write rolls back all prior deletes/grants/derived vectors/audit
entries. User must switch subsequent offline operator CLI requests to the
new target file only after confirmed commit. Old target/plan/catalog cannot
reapply; no-op historical replay of old profile after rotation is denied
because old marker no longer matches. Existing H1b grant/ID/location/version
tombstones remain; no regrant of previously revoked IDs. Current H1b
conservatively retires an entire edition when its last imported item is
retired; if all old live slices are retired even though catalog approves
other same-edition slices, later same-edition add remains blocked. A new
approval is not resurrection. No implicit import, no automatic rollback
to old ACLs or source text.

This operation affects subsequent SQL snapshots only; it cannot recall already
delivered evidence or cancel every in-flight request. The test keeps two local
SDK sessions and service processes running across the transition, observes
subsequent queries, and does not claim an absolute timing boundary for
already-started requests. Admin credential is a trusted local candidate
credential, not an end-user MCP authorization token. Reader remains restricted;
normal MCP server still has search/fetch only. No production or public OAuth
connection. No original source/prose in the audit or shareable receipt.

## Reproduce the actual test

From repo root, with approved local E3 publisher PDF and metadata (see L1 docs
for exact DOI/version/hash/rights) and candidate dependencies/installed PG binary:

```bash
mkdir -p evaluation/mcp_catalog_rotation/.local-run
PYTHONPATH=backend python evaluation/mcp_catalog_rotation/run.py \
  --pg-bin /absolute/local/pg/bin \
  --scratch "$(pwd)/evaluation/mcp_catalog_rotation/.local-run" \
  --out "$(pwd)/evaluation/mcp_catalog_rotation/.local-run/rotation.json" \
  --pdf /private/approved/privacy.pdf \
  --metadata "$(pwd)/evaluation/mcp_multisource_retrieval/frozen/corpus-metadata.jsonl"
```

Test uses a previously licensed exact PDF edition (Liu, Zhu & Chen 2022,
DOI 10.3390/math10101675, 33 physical pages, CC BY 4.0), plus a fictional
source. Old review allows two excerpt IDs, one common recipient and one
restricted recipient; new review narrows shared excerpt to one recipient,
removes the other excerpt, and independently reviews a third. Test checks:
missing/extra explicit withdrawals denied; wrong approval SHA, reader
credential, target identity and lineage denied; dry-run writes zero;
forced late marker CHECK constraint error rolls back all withdrawals and vectors;
post-plan catalog and DB snapshot mutation denied; real same SDK sessions
observe old permissions after failed operation and exact new restrictions
only after success; newly approved item not visible until explicitly imported;
wrong principal and unknown indistinguishable; old pending import/rotation
plans fail; catalog tombstone and audit contain no text; current reader sees
only approved text. Three vectors are hand-set synthetic vectors solely to
test purge/retention behavior, not real encoder quality. Receipt stores counts,
checks and public-source-derived evidence IDs, not source passages/keys/private
principals. Private temporary DB stops/deletes on completion. No performance,
production licensing, or RAG answer accuracy claims.

## Recorded actual receipts

`verified-receipt.json`: 44 named checks, 21 CLI calls, 37 SDK search/fetch
calls on PG 16.16 / pgvector 0.8.7. Two SDK sessions remain open across both a
failed and successful rotation. Zero generation calls. Final
papers/chunks/releases/grants/test vectors/events/tombstones/generation:
2/3/3/3/1/3/4/3. L1 and H1b real regression receipts are byte-identical to
their previous verified fixtures: L1 32 checks/26 CLI/12 SDK; H1b 44 checks/
42 CLI/13 SDK. All three private clusters were stopped and removed.
