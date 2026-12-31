# Packaged D no-model local concurrency qualification

2026-12-31. Use the extracted, fresh installed actual no-model D runtime
archive SHA 3cc7794705a34c4af496d4c12d223566226f7b42011403c7a2ff69526170907d
and exact 317 public passages, all independently redistributable. No actual
invitees, real user DB, Windows, Cloudflare, Qwen, AWS resources or money.
All simulated distinct active identities receive the same D scope only
inside ephemeral test DB. Real local TCP + TLS official MCP SDK client.

Existing Admission cap2 and SDK slots4 unchanged, SQLite durable budgets.
Tier 1/3/5/10 clients, two independent subprocesses per tier and each shape:
- burst, cold authentication handshakes/search/fetch concurrently.
- queued, same number of logical clients but at most two active clients
  at once, cooperative host/request scheduler.

Each client: legacy handshake, broad BM25 search over all317, precise
seventh-paper DOI search, one exact returned-body fetch. Compare result
IDs and body to serial expected output. Up to three attempts on known
server admission HTTP503 Retry-After1 only, with 1s+small per-client
stagger; no retry on ambiguous fetch/other errors. No retries simply
because evidence missing. Record first/final tool and handshake success,
HTTP statuses, errors, latency and invocation budget cost. 503 must not
charge an evidence budget. All successful final fetchs exactly once,
deny revoked identity by HTTP401 after batch. A failed capacity attempt
is an observed result, not cause to bypass guard. Compare queue vs burst
without changing cap or granting more access.

Report process high-water RSS of entire Python test (local SDK clients +
server thread + DB; not server-only/OS/cross-Internet peak), per-tier wall
time and warm tool timings. No cloud/AWS performance claim, no assertion
that 10 live OAuth users or their chat models are verified.
