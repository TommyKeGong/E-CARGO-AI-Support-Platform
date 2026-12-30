# 26-source scoped SQL catalog audit (two separate services, not federation)

## Decision

A disjoint 20+6 append to one current L1 reviewed catalog is **not supported**.
L2 rotation is an explicit replacement of the active catalog policy, not a
second simultaneously active catalog. Every retained live release must be
covered by the new catalog. Because the existing L1 parser caps 20 source
records per catalog, rotating to six disjoint reviewed sources requires
retiring all twenty current source excerpts. That is unsuitable as a
cumulative onboarding strategy. Do not perform this rotation just to work
around the capacity check, and do not concatenate or average independently
ranked search results as if they were one search.

## Actual fixed diagnostic

The preregistration was committed before testing. Native PG 16.16 /
pgvector 0.8.7 used only in a fresh private cluster, two candidate databases
and owner/read-only roles; no existing DSN. Actual source text generated
and independently scoped in test code only. 20 source records / 20 excerpts
in A, six source records / six excerpts in B; each has an explicit grant
for fictional principal one, and two additional grants (one in each target)
for fictional principal two. No host/API/model call.

First run passed 22 checks; second fresh independent run passed 23 checks
after tightening the actual rotation-plan computed-retirement check and
unknown ID format. Each run 12 real operator CLI, 139 actual official SDK
calls, 24 CLI / 278 SDK total. Both temporary clusters shut down.
Test cases:

* The unmodified L1 parser rejects an independently constructed 26-source
  catalog before source read; a metadata-only cross-batch checker refuses
  repeated canonical source, competing version or identical artifact hash.
* Actual A SQL operator dry-run leaves zero rights; explicit apply creates
  20 releases and 21 exact grants, repeat historical apply is no-op.
* Disjoint B6 rotation into existing A: missing retirement list refused
  with unchanged A state; correct dry-run computed exactly 20 retire IDs.
  This correct plan was not applied. Wrong approved plan SHA refused with
  no writes. No extra approved content becomes visible through rotation.
* Independent B dry-run leaves B empty and A intact. Post-plan mutation of
  B's synthetic source makes apply fail without altering either DB; restore
  exact original bytes and separately approved apply creates 6 releases and
  7 explicit grants. Historical replay unchanged.
* For every one of 26 sources, actual SDK retrieves exact scoped evidence
  text, locator, and edition from the correct separate SQL service. The other
  target does not retrieve it, and restricted recipient two sees only its
  independently authorized two sources. Cross-target and unknown IDs denied.
* Explicit B revoke dry-run does not mutate, apply revokes only source20
  grant for one. Same live SDK denies old fetch/search while B source25
  and A sources remain available, including the principal two controls.

Final table counts (papers/chunks/releases/grants/vectors/events/tombs/generation):
A 20/20/20/21/0/1/0/1; B 6/6/6/6/0/2/1/2. Separate local SDK sessions
only; no public server, no common search across all 26, and no real
scholarly rights or retrieval accuracy conclusions. Receipt records aggregate
checks and counts; fictional source catalogue bodies and credentials are
not persisted or published.

The helper catalog_batch_check.inspect_batch_set accepts already validated
independent ApprovalCatalog objects with their distinct deployment IDs, and
returns metadata-only counts and explicit no-unified-search status. It
does not generate an approval or a SQL target, read source artifact text,
or perform cross-catalog retrieval.

Run with pinned candidate SQL/MCP env and existing native binaries:

    PYTHONPATH=backend python -B evaluation/mcp_local_paper_manual/run_catalog_batch_pg.py --pg-bin ABSOLUTE_NATIVE_PG_BIN --scratch ABSOLUTE_PRIVATE_SCRATCH --out NEW_RECEIPT.json

The harness imports the shared test-only private-cluster helper through M13.
Provide the same pinned SQL/MCP dependencies and audited local core wheel;
the actual run used the separate core target on PYTHONPATH as in M13.

## What this establishes for a 26-document, 1,687-chunk legacy corpus

L1's 20-source guard is a static validation/review bound, **not** a
measured memory limit; it is independent of the 512 KiB catalog metadata,
per-source 300 excerpts, 2,000 total excerpts, 300 actions per operator
manifest and SQL BM25 500 default / 2,000 explicit operator cap. Local-only
manifest limits are separate. Prior H1 real capacity tests cover 2,002
synthetic entries and 95 authenticated SDK calls including overflow;
they do not prove licensed source release or catalog capacity. Legacy
chunks are not necessarily approved, exact physical excerpts. Even assuming
1,687 individually approved excerpt releases, at least ceil(1687/300)=6
explicit additions must be separately planned/applied and each reviewed
catalog must fit the metadata cap. No extra source rights can be inferred
from the old index. Two separate targets can serve independently reviewed
subsets, but cannot offer globally comparable BM25 or a single corpus.

## Architecture options for next decision

| Option | Change | Strength | Main technical risk |
| --- | --- | --- | --- |
| Independent multi-catalog active authority in **one** SQL deployment | New catalog registry, per-release catalog/authority association and per-catalog transactional policy lineage | Separate teams or source batches can have independent review/revocation while a shared SQL ranker ranks global ACL-scoped evidence | Major schema/policy/operator changes: global canonical source/version dedup, provenance audit/tombstones across catalogs, overlapping recipient grants, precise rotation/revocation semantics, reader snapshots and rollback. Needs new threat-model and tests; not the two-target workaround. |
| Explicit higher operator-reviewed **single**-catalog source profile | Keep current trusted catalog/target lifecycle and global ACL-scoped SQL ranker; separate bounded profile, e.g. up to 32 sources *only* if approved and independently load-tested, profile/cap bound into deployment policy (not hidden config) | Smaller scope for 26 known documents; existing per-item rights, artifact/locator verification, atomic apply, version tombstones and global ranking stay intact | Metadata size, physical source parsing, many reviewed excerpts, operator plan lease/resource limits; require same permissions/rotation controls, fixed upper bounds, independent maximum-size/stress/revocation tests and explicit operator consent. Keep default20 and all other existing caps; reject unsupported scope. |

Recommendation: if an explicitly reviewed wider single-catalog profile is
approved, evaluate it first for this finite 26-source product objective.
Measure both metadata byte size and source/excerpt review/import/withdrawal
resources within existing bounds, not just an arbitrary source-count toggle.
Choose independently active multi-catalog authority only if sustained
catalog ownership/rotation scalability is required. Neither is implemented
or automatically authorized by this diagnostic.
