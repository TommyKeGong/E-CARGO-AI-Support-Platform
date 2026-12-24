# PFR1: protected lexical retrieval performance profile

No runtime change, deployment, new index, cross-request cache, model, real
request, real corpus or production database. The existing H1 capacity-profile
fixture provides 500 and 1687 authorized synthetic passages per principal,
plus unrelated and neighboring hidden content. The same actual native PG
read-only role and protected actual candidate CLI/official SDK are used.
500 runs with original default limit; 1687 uses existing explicit 2000 limit,
**not** a proposed default change. Each baseline starts a new candidate process;
all cohorts share the same fixture DB/OS and therefore do not represent cold
disk/cache measurements. First broad call follows mandatory health and SDK
initialization. Warm broad serial 12, exact DOI serial 8, fetch serial 8;
concurrent 4 independent SDK sessions x4 waves (16 broad calls).
Unexpected errors are fatal; all successful responses compared to exact
reference results. First request is n=1, not a statistical estimate. p95
nearest rank for small samples is volatile. Anonymous refusal, ungranted
and unknown fetch identical denial, unknown DOI empty, withdrawal prevents
subsequent exact search/fetch. Restore only synthetic fixtures.

## Actual baseline: three separate runs

| Authorized rows | Warm broad p50/p95 (ms), run 1 | run 2 | final run | final 4-concurrent p50/p95 |
|--|--|--|--|--|
| 500 | 32.4/46.5 | 31.7/108.4 | 33.1/36.1 | 123.9/155.6 |
| 1687 | 105.1/245.4 | 90.2/254.8 | 95.0/214.2 | 360.5/504.4 |

Final exact DOI p50 13.1/18.2 ms and fetch p50 11.2/10.7 ms, respectively.
Final peak candidate-process VmHWM 112276/120612 KiB (~110/118 MiB), excludes
Postgres and client; sampled before termination after all measured work, not
a maximum system memory figure. First broad 177.7/143.1 ms, highly variable
between starts; do not conclude inverse cold scaling. Four-session latency
is per-call response time, not total throughput; wave latency is separate.
No unexpected errors/timeouts observed (all tests must complete to publish
receipt). Capacity/profile fixture passage text is short and highly repetitive,
not the actual 1687-chunk user corpus.

## Diagnostic-only instrumented run

Separate candidate worker launches the existing CLI through a temporary
evaluation-only observer. Wrappers delegate the original service, repository,
BM25 and SDK conversion without changing input/result. Only aggregate counts/
times/function labels written in private working directory. Per-call TLS
SQLAlchemy before/after-cursor wall includes driver+server query execution;
it does not separate ACL join time, network, server CPU or row fetch.
The default cProfile wall timer is nested; group self vs inclusive wall is
not additive, and the same operation may be included in decode, lexical,
and ID groups. Coarse thread CPU via thread_time at service and stage
boundaries is instrumented, not the untouched production CPU. Non-service
latency includes auth, transport, SDK validation, queueing and observer
overhead; cannot be assigned purely to any one component. SDK convert_result
only measured, not all HTTP/JSON transport. First attempted custom CPU
cProfile timer produced negative nested times (timer-rejected.json); reject
those instrumentation timings, retain the independent valid uninstrumented
baseline. wall-profile-first.json records subsequent corrected wall profiling;
the final observer also correctly captures builtin sorted call names.

| Warm broad median, n=3 instrumented | 500 | 1687 |
|--|--:|--:|
| Service wall / thread CPU ms | 66.7 / 56.2 | 262.3 / 231.7 |
| SQL cursor execute wall ms (1 execution/call) | 7.5 | 25.2 |
| Fresh scoped visible wall / thread CPU ms | 46.5 / 36.8 | 202.7 / 174.5 |
| Decode inclusive wall ms (500/1687 calls) | 31.1 | 166.4 |
| Validation __post_init__ inclusive wall ms | 24.1 | 109.6 |
| Evidence.id inclusive wall ms / calls | 15.6 / 1505 | 55.9 / 5066 |
| BM25 lexical stage wall / thread CPU ms | 10.8 / 10.5 | 42.7 / 42.7 |
| Tokenization inclusive wall ms / calls | 2.1 / 501 | 8.4 / 1688 |
| All builtin sorted inclusive wall ms / calls | 0.216 / 5 | 0.899 / 5 |
| SDK result conversion wall median across 10 calls | 0.113 | 0.104 |

Medians of nested measurements need not sum exactly. Service thread CPU is
~84%/88% of instrumented service wall; remaining ~16%/12% includes SQL waiting
and scheduling, not a pure I/O measure. Heavy instrumentation substantially
inflates end-to-end latency (final profiled warm p50 ~77/277ms versus untouched
~33/95ms), so use groups to identify operations and counts, not predict exact
production latencies or causal speedups. Repeated ID computation is exact 3N+5:
once during fresh decoded content identity check, once service dictionary,
once BM25 positive-ranked row, plus five list IDs. One-row DOI uses four ID
computations and fetch three. Decode and validation dominate broad retrieval
on this synthetic corpus; sorting and SDK conversion are not the main observed
cost. Do not skip any permission/decode/identity check.

## Independent microbenchmark and decision gate

micro.py uses already-constructed immutable synthetic Evidence objects and
compares computing each ID three times vs computing once and passing that exact
value locally. 12 alternating measurements per mode, identical values.
500: 6.96 vs 2.84ms (~4.12ms difference); 1687: 21.69 vs 7.70ms (~13.99ms).
This excludes real SQL, authorization, BM25, HTTP and most allocation;
not an end-to-end speedup. Rough order-of-magnitude opportunity only: 4/33ms
and 14/95ms (12–15% of final warm median) if all avoidable calls can be safely
eliminated with no additional overhead. This is not a proven additive estimate.

Recommend a separate future **request-local** trial only: reuse verified
immutable identity within the same authorized decoded snapshot, never skip
fresh SQL/ACL/hash verification; no retained cross-request content, IDs or
permissions. Preserve exact search/fetch bytes, ranking/dedup/ties, DOI/ISBN
logic, error semantics, hidden/withdrawn/version and partial-text behavior,
stdio and U1 profiles; compare unchanged baseline with full real SDK fixture
in randomized paired runs. Proposed promotion gate: >=10% warm broad p50
gain at both sizes, no >5% p95 deterioration at 4 concurrency or exact DOI/fetch,
no RSS regression >5%, zero extra errors or authorization drift, repeat across
independent processes and fuller synthetic text lengths. Do not change
default cap, SQL, cache, product deployment here.

Reproduce from isolated repository:

    PYTHONPATH=backend PYTHONHASHSEED=0 ../.venv/bin/python -B evaluation/mcp_lexical_profile/run.py --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_lexical_profile/observed.json
    PYTHONPATH=backend PYTHONHASHSEED=0 ../.venv/bin/python -B evaluation/mcp_lexical_profile/micro.py

Only metadata and timing are retained. Native PostgreSQL cluster and candidate
processes stop; source, credentials, requests and response bodies not logged.
