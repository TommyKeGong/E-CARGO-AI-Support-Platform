# Resource readiness and remaining remote gates (M28)

The exact frozen remote operator wheel from c1ad0f9 was previously installed
and qualified with native PG16.16/pgvector0.8.7, actual loopback TLS and
official MCP SDK OAuth. It was not deployed to a remote website. This
new concurrency/aggregate memory experiment is explicitly NOT_RUN:
the newly attached isolated cloud volume no longer contained the native
PG/vector binaries, exact installed wheel environment or wheelhouse.
We recovered the public remote review source cfe23c9, but stopped before
rebuilding the substantial native stack. No Windows load, production
service, existing browser, model or real paper was used.

## Prior measured evidence (not new M28 results)

| Experiment | Verified observation | Boundary |
|---|---|---|
| F4 legacy ONNX-loaded worker vs lexical-only | Median peak RSS 1244.945 vs 107.375 MiB, readiness 5.618 vs 2.088 s, 3 observations each | Linux process only, not PG/issuer/client total |
| H1a scoped lexical capacity | 450 timed serial search requests, 360 exact successful, 90 expected bounded-cap refusals, no timeouts; worker peak RSS 117032–131804 KiB | Native PG but worker-only memory; no concurrency; synthetic |
| H1a cap2000 with 1687 synthetic authorized rows | 50/50 exact successful, 125.7/212.4 ms p50/p95 | Serial, not the live corpus |
| Earlier bounded protected CLI capacity | Four concurrently scheduled searches 4/4 exact, both original and fresh-install replay; 95 SDK calls per complete prior run | Not independent 1/3/5/10 client sessions; different runtime |
| M12 reviewed local manifest cache | 500 fictional excerpts broad median 318.09→95.65 ms, 60 paired exact responses across sizes | Not remote service; no aggregate memory claim |
| M15 26-source isolated native catalog | Parent peak 117516 KiB, largest child 117388 KiB | Separate maxima, cannot sum as synchronized aggregate |

Source records: evaluation/mcp_candidate_smoke/f4-memory-measurements.json,
evaluation/mcp_capacity/results.json, evaluation/mcp_capacity_profile/
observed.json and clean-install-replay.json, evaluation/mcp_local_paper_manual/
MANIFEST_CACHE_BENCHMARK_REPORT.md and catalog-wide-profile-pg-receipt.json.
No measured value above certifies the exact frozen remote pilot aggregate or
the user's Windows resource budget.

## Predeclare the next resource experiment when exact environment is available

- Exact M18 installed runtime wheel SHA bfd0d4fc361a9f7284e00e1caa2c86b61f388aa193d508cc3bb55c5fe4e3ea78;
  isolated Linux native PostgreSQL16.16 + vector0.8.7; official SDK, real
  loopback TLS and authenticated mock issuer only. Two allowlisted
  synthetic records plus a third explicitly excluded fixture.
- Record cold readiness and 10-second idle memory; per process RSS/PSS
  (MCP service, PostgreSQL process tree, issuer and client process tree)
  at a fixed low sampling frequency. Use synchronized PSS totals where
  supported instead of summing separate RSS maxima/shared pages.
- Four serial concurrency stages: 1, 3, 5, 10 independent official SDK
  clients. Each client does 5 bounded search/fetch pairs against the same
  two allowlisted fictional IDs, one absent query, and attempts the third
  excluded ID; record startup/throughput/p50/p95 and failure counts
  separately by operation. Same pinned auth profile/reader, separately
  initialized sessions, six finite controls before/after: anonymous,
  wrong client/subject, wrong scope, excluded ID, revoked grant,
  retained authorized ID. No testing beyond the small request budget.
- Record CPU and actual host free RAM; stop on unexpected denials,
  authority errors, sustained pressure or timeouts; do not increase
  limits automatically. Predeclared workload is a plan, not a result.
  Tear down isolated processes/cluster, no public service or user data.

## Practical recommendation for the 16 GB Windows computer

The retrieval-only MCP service eliminates local generation/model weights,
so it avoids Qwen's inference pressure, not all RAM use. The verified
small Windows guided fictional trial can be run without Docker or Qwen.
Use that first, one session and existing dedicated venv; do not run
both large project stacks or stress tests together. The user's previous
5 GiB available observation and these Linux process measurements are not
a guarantee of Windows headroom. Native SQL plus container, browser and
other processes need a separately measured budget. Prefer a separate
server or isolated development host for actual concurrent web tests;
do not commit to ten external concurrent users yet.

Read-only site check: a single anonymous HEAD to
https://ecargoragdev.kegong.dev/ returned HTTP 403 (text/plain). No redirect
was followed, no credentials or browser state touched. This cannot prove
the site is down or the authenticated Research Copilot version is broken;
only anonymous access from that environment was observed.

## Decision-ready handoff

The local guided fictional host is ready for operator testing, but real
academic sources need explicit edition/span and recipient transfer rights.
The protected remote endpoint needs a confirmed eligible AI host/account,
real OAuth issuer/client registration and designated protected HTTPS
gateway. Existing website integration is source preview only. These are
real user/operator decisions, distinct from adding more synthetic tests.
No new M28 resource results, production change or security waiver.
