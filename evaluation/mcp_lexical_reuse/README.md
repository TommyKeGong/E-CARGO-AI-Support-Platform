# PFR2 – request-local immutable identity reuse, **not recommended**

Frozen PFR2 protocol and PFR1 gate remain unchanged. A = pinned Git backend
snapshot ef7134a42359e182289e5d6077d393ec21fd562d; B = separate private temporary
copy with candidate.patch (no product source changes). A and B ran actual
protected local candidate CLI against same H1 synthetic native PostgreSQL
fixture, read-only reader and official SDK, twice in paired order AB/BA per
size (eight distinct fresh processes total). Fixed loopback origin per size
keeps exact receipt URLs comparable; PYTHONHASHSEED=0. After mandatory health
and SDK init, two broad/one exact DOI/one fetch prewarm calls. Per arm per
block 20 broad, 20 DOI, 20 fetch and 5x4 concurrent broad calls; pooled n=40
per measure/arm/size. Each result matches exact oracle and digest of complete
serialized SDK CallToolResult including text and structured content; no result
bodies or row IDs are retained. This is parsed SDK-serialized byte equivalence,
not physical HTTP header/frame bytes. Same closed tool schema. Negative
checks on each arm: anonymous denial, ungranted/missing fetch identical denial,
unknown DOI, grant revoked after valid search/fetch and next search/fetch
denied, stale document version, other/empty principal. Restores only disposable
synthetic fixture. Candidate object integrity separately checked:
frozen field mutation blocked, dataclasses.replace resets private identity,
corrupt content/record identity fails fresh decode, generic decode remains
uncached, MemoryRepository cannot authorize an old instance after removal.
No extra service errors. Cluster and workers stopped.

PFR1 measured legacy principal-only SQLRepository; PFR2 is deliberately the
same path, NOT U1 or a future host deployment. The candidate private frozen
field is populated only by SQLRepository's fresh decode for non-item_id
queries, never generic decoded() by default or exact fetch; U1
RecipientSQLRepository uses generic decoded(), unchanged and not benefited.
The fresh decode always computes the identity from validated immutable metadata
and body then compares to the stored release ID. No permission is conferred by
this value. No global/cross-request cache or persisted index; retained old
objects cannot authorize later fetch (fresh SQL), and require the existing
frozen-object contract. The default 500 cap unchanged; 1687 uses explicit cap
2000 in both arms.

## Actual pooled values (ms, n=40 per cell)

| Size / operation | A p50 / p95 | B p50 / p95 | B vs A p50 / p95 |
|--|--:|--:|--:|
| 500 broad | 35.058 / 50.840 | 34.716 / 48.339 | -0.98% / -4.92% |
| 500 DOI | 10.463 / 13.428 | 12.469 / 18.082 | +19.17% / +34.66% |
| 500 fetch | 10.284 / 25.560 | 10.654 / 19.441 | +3.60% / -23.94% |
| 500 concurrent | 97.974 / 276.657 | 86.238 / 208.318 | -11.98% / -24.70% |
| 1687 broad | 109.083 / 200.791 | 84.620 / 172.085 | -22.43% / -14.30% |
| 1687 DOI | 20.597 / 33.705 | 17.386 / 36.282 | -15.59% / +7.65% |
| 1687 fetch | 11.088 / 39.683 | 13.052 / 53.325 | +17.71% / +34.38% |
| 1687 concurrent | 346.258 / 498.484 | 332.003 / 514.399 | -4.12% / +3.19% |

Peak candidate-process VmHWM across workers: 500 A/B 112092/112296 KiB
(+0.18%), 1687 A/B 123648/122900 KiB (-0.61%). Does not include PG or client.
All 640 measured calls (2 sizes x 2 arms x 2 blocks x 4 operation groups
x 20), plus prewarm and untimed negative controls. No model calls or external
hosts. No quality or real corpus conclusions.

The fixed broad p50 improvement >=10% at both scales fails 500. The fixed
p95 regression <=5% fails DOI500, DOI1687, fetch1687. Therefore **overall FAIL
and no integration recommendation**, even though larger broad retrieval shows
22.43% observed improvement and exact invariant tests pass. Short-query tails
are noisy: fetch code path is not optimized, and these differences are not
proof of a causal regression. The frozen gate remains failed regardless.
Block medians in observed.json reveal variation (1687 A1/A2 broad p50 86.1/
131.7ms, B1/B2 71.1/102.8ms); both paired comparisons favor B but not enough
to rescue secondary gates or small cohort. No posthoc tuning, reranking,
repeated gate shopping, or runtime changes. First broad after health/SDK
initialization is recorded separately, not disk cold. The H1 corpus is
invented short repetitive fixtures, not the existing 1687 chunks.

## Reproduce

    PYTHONPATH=backend PYTHONHASHSEED=0 ../.venv/bin/python -B evaluation/mcp_lexical_reuse/run.py --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_lexical_reuse/observed.json --diff evaluation/mcp_lexical_reuse/candidate.patch

Runner verifies protocol SHA, archives only committed backend into temporary
A/B trees, records source archive and private candidate diffs, tears down
and removes the temporary copies. Candidate.patch is evaluation artifact only,
not applied to checked-out backend. Rerun only in approved isolated capacity
fixture period; no production data or system settings.
