# MRAdmission1 — bounded managed-authority admission under fixed delay

**Decision: adopt the managed-local source guard under the frozen limited gate.**
This is not a production speed/SLA claim or an authentication shortcut. Both
previously installed wheels (including e407699) and existing JWT/stdio paths
remain unchanged; no new public endpoint/real issuer or model is contacted.

**Later installed qualification:** a separately built [09e46d7 operator wheel](../../packaging/mcp_server/MRAdmissionWheel1.md) now includes this exact source guard and passed both the full local 17-boundary qualification and the original slow-authority test in a fresh Linux environment. Historical source results below, e407699/73cf201 wheels and prior deployment decisions are immutable. This adds no real host or public deployment.

[Protocol](PROTOCOL.md) and [runner](run.py) were committed before the baseline
at f44404deff131d16bd41646bd9d0805574343a32, SHA
`552a8b31423e65d4c13d95201a686891bda5bfccb62082d9f2dc7c8dd5086d8d`
and `7191b60af28d20c5d8a440d8525ca220417b70bd22895b2087dfa2ee8585a10c`.
Unmodified actual source result was separately sealed as commit
1466c93775a28c50c5b20fdf8b6054ea5df518c3 before changing runtime.
[before.json](before.json) SHA
7fa675615645c0ab5b10a770f34202b9a0f1e450a7f32de3ef58b562e3ebd41d;
[candidate.json](candidate.json) SHA
d65b7802185f82376b8ef1c7f9d0bafaf8ca407fe9b6556cc3dc34a4500a1d8b.

## Actual result

A new native private PG/pgvector fixture and real loopback HTTPS synthetic
authority were initialized per arm. Every authority POST has the same
fixed 0.40s delay. Fixed raw protected-SDK JSON-RPC tools/list bursts isolate
pre-tool authorization work. Neither scope nor corpus is changed, no model
is called, and no external inference or production service is used.

| Fixed burst | Before peak introspection POSTs | Candidate peak | Before ordinary statuses | Candidate initial statuses | Temporary serial retries |
|---|---:|---:|---|---|---:|
| 12 approved tokens | 12 | 8 | 12×200 | 8×200 + 4×503 | 4 all 200 |
| 16 alternating approved/unknown tokens | 16 | 8 | 8×200 + 8×401 | 4×200 + 4×401 + 8×503 | 8: 4×200 + 4×401 |

Baseline actually exceeded the predeclared eight-slot admission threshold;
candidate did not. Every admitted ordinary result matched the baseline status
and successful descriptor hash. Every one of 12 temporarily rejected requests
retried exactly once after drain, serially, and received its ordinary correct
status. Initial anonymous metadata/health remained 200 during both list
bursts in both arms. Actual serial search/fetch matched the fictional
source, exact version and text; immediate reader-map withdrawal returned
401, separate reader remained able to list. Both native clusters, source CLI
and synthetic authority shut down; empty fixture directories verified.

Initial-burst wall time before/candidate (ms) 564.405/500.863 (12) and
524.535/493.442 (16). The earlier comparison does **not include** the
extra serial retry time, which was not separately instrumented. In
particular, candidate's faster initial return can be an artifact of earlier
503s. Do not claim improved per-user latency, throughput, real hosted load
or API-cost reduction. We measured an explicit resource bound at this
synthetic delay, with real retry cost, not an optimal limit.

The metadata-only [comparison](comparison.json) was actually recomputed
with the original frozen four file hashes. It passes the predeclared
conjunctive gate. `python -I -B evaluation/mcp_managed_admission/compare.py`
reads existing records only; it does not run a new server.

## Behavior added (managed source only)

The new `ManagedRequestAdmission` ASGI layer is before MCP bearer
verification. Bounded eight in-flight stateless HTTP requests include
protected /mcp and receipt paths, and any other request carrying
Authorization (so these cannot create unbounded separate introspection work).
Anonymous health/metadata are not gated; auth-bearing health/metadata
requests are. When all slots are occupied, return a no-store generic HTTP503
with Retry-After: 1, not a misleading 401/permission challenge or partial
evidence. Never determine requester identity from admission, skip actual
token verification, reuse authorization results, relax recipient access,
or exceed the existing tool/DB limits. Always release a completed,
cancelled or exceptional request. The separate direct ASGI synthetic unit
test held eight slots, checked 503 and no challenge, bypassed anonymous
health/metadata, cancelled one request and confirmed a replacement was
accepted, checked exception and drain recovery. It is not a client UI test.

This default is for the opt-in managed **source** candidate only. Existing
source JWT/stdio and both previously verified operator wheels are not
changed. A future public service still needs independently reviewed gateway
limits, real issuer compatibility, provider limits/availability, client
retry behavior, credentials and data rights, operational monitoring and
load tests. The tool cannot make a commercial host retry, and no such host
was tested. No automatic retry or new model instruction generated.

Reproduction of actual arms requires explicit disposable native-fixture
approval and exact approved copied PG binaries, no existing database:
```
PYTHONPATH=backend python -B evaluation/mcp_managed_admission/run.py --pg-bin /private/verified-pg/bin --scratch /private/new-empty-scratch --out /private/new-result.json --expect candidate
PYTHONPATH=backend python -B evaluation/mcp_managed_admission/test_admission.py
```
For the historical before arm use the frozen f44404d runner/source snapshot
where the managed runtime is unmodified, `--expect before`, separate
scratch/output. Do not overwrite frozen receipts or tune to those results.
