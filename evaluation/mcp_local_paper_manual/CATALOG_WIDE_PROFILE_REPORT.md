# Candidate-only reviewed 32-source single SQL catalog

This is a separate, explicit opt-in experiment for a finite 26-source
objective. It is **not** the existing default, installed deployment, public
MCP host or model. No automatic catalog, real evidence approval or grants.

## Exact policy and compatibility

The existing target formats1/2, catalog format1 and their existing hashes,
cap20 and plans/receipts are unchanged. Only a separately provisioned
candidate can use:

* catalog format2 with exact extra field
  "review_profile":"reviewed-catalog-32-v1"; source cap is hard32,
  no separate caller-provided numeric limit accepted;
* target format3 with the same exact extra field, independently pinned
  catalog SHA and same existing loopback and dedicated-role constraints;
* preprovisioned marker policy SHA over canonical
  ["operator-policy-v3", sorted(allowed_principals), review_catalog_sha,
  "reviewed-catalog-32-v1", 32];
* explicit --candidate-reviewed-32 at **every** operator dry-run/apply,
  and old/new catalog rotation dry-run/apply. Exact target raw-byte
  fingerprint, reviewed catalog digest, live marker and permission checks
  still precede source reads. The opt-in flag on a legacy target is also
  rejected, not used to change its policy. Existing target reader/parser
  default rejects format3; other interfaces (e.g. portable pack/recipient
  setup) are not implicitly enabled for this separate candidate.

Plans, operator event receipts and source authority hashes of this candidate
also carry the fixed profile/cap. Apply recomputes exact plan; recomputing
a tampered plan's digest does not turn it into authorization. Rotation
requires same profile lineage: a legacy target cannot switch into the
candidate through rotation, and candidate cannot switch to legacy.
Existing explicit recipient grant, exact source/page/range/hash, duplicate
source/artifact, metadata (512 KiB), max300 excerpts per source, total2,000,
max300 actions, tombstone, snapshot/lease and revoke semantics unchanged.
SQL read path remains identical scoped SQLRepository default500,
existing explicit max2,000. No unconstrained search or hidden policy widening.

## Actual scope and test procedure

Native PostgreSQL 16.16/pgvector 0.8.7 already installed in isolated
cloud sandbox. Separate private candidate cluster only, existing trusted
harness and candidate operator/read-only DB roles, no existing DSN.
Generate 26 distinct fictional synthetic-text source records/one exact
excerpt each; one authorized recipient for all and second authorized for
only source19 and 25. Predeclared 20+6 separate requested imports. Actual
operator and official SDK, same single SQL target and scoped ranker.

    PYTHONPATH=backend:PATH_TO_AUDITED_CORE_TARGET python -B evaluation/mcp_local_paper_manual/run_catalog_wide_profile_pg.py --pg-bin PRIVATE_NATIVE_PG_BIN --scratch PRIVATE_SCRATCH --out NEW_RECEIPT.json

The test helper imported from prior M13/M14 uses same pinned SQL+MCP+core
runtime. No package changes to global system, no Windows Docker.
Initial test run hit a test-only variable shadowing at rotation; corrected.
First complete pass 35 named checks/17 real CLI/114 actual SDK; final
tightened repeat 37 named checks/19 real CLI/114 SDK, including separately
dry-run parallel six-source plan invalidated by the successful first apply.
Legacy exact M14 real SQL test rerun without candidate flag: 23 checks,
12 actual CLI/139 SDK, matching prior final receipt counts. All three
completed isolated clusters stopped; development failure also exited via
private cluster cleanup. Zero model calls and no real sources.

Default catalog accepts20, denies21/26; candidate metadata accepts32,
denies33, rejects missing/wrong profile. Explicit app opt-in, default
target marker mismatch, legacy target plus candidate flag, self-digested
tampered plan cap and changed source after dry-run, wrong batch plan,
stale unused plan rejected without writes. First 20 then separate 6
approved releases accessible in one SQL service. Every source ID exact
search/fetch matches text, edition, locator; second recipient sees
only explicit source19/25, wrong and unknown IDs denied. Explicit
revoke of source20 seen next live SDK call; same-profile rotation narrows
second recipient on source19, retains all 26 sources, preserves the prior
revoke, does not auto-grant, denies old markers, cross-profile downgrade
and stale plan. Final table counts
papers/chunks/releases/grants/vectors/events/tombs/generation = 26/26/26/26/0/4/3/4.

Actual 26-source catalog metadata 24,483 bytes and tiny total source text
1,066 bytes. For final successful run observed parent maxRSS 117,516 KiB
and largest child maxRSS 117,388 KiB (Linux process resource accounting,
not total DB memory, not Windows). Actual measured operator stages
0.90–1.40 s; tiny synthetic text and subprocess startup, no production
latency claim. No evidence that the 512 KiB metadata limit accommodates
1,687 real excerpt approvals, nor test of OCR, large publisher PDFs, or
large retrieval throughput.

An operator must independently approve each new real source and exact
rights/physical locator/recipient before catalog creation. Earlier legacy
1,687 chunks are not approved excerpt releases. Even if all 1,687 become
individually reviewed excerpts, at least six per-change ≤300 operator
plans would be required plus all other bounds. Real user-host endpoint,
actual account eligibility, privacy/security and external source rights
remain independent gates.

## Operator invocation (candidate only)

After a trusted administrator has prepared the isolated candidate target
and independently approved reviewed catalog digest/marker, use the same
normal operator CLI with explicit profile flag. The current tool still
does not provision a database or edit an existing one.

    PYTHONPATH=backend python -m app.evidence.operator_cli dry-run --candidate-reviewed-32 --target PRIVATE_TARGET3 --manifest PRIVATE_REQUEST --plan PRIVATE_PLAN --review-catalog PRIVATE_CATALOG2 --review-catalog-sha INDEPENDENT_REVIEWED_SHA --pdf-dir PRIVATE_SOURCES

Review the exact plan and only then repeat with apply and the exact plan SHA.
The separate approval rotation CLI requires the same explicit profile flag
and old/new format3 targets and format2 catalogs in the same lineage. Existing
normal catalog rotation and plan semantics are unchanged. No automated rights
claim or paid API use.
