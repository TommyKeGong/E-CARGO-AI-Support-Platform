# Candidate bounded invited admission queue

After observing the old immediate-503 burst issue, separate candidate:
unchanged authenticated resource admission constraints, at most two active
HTTP handlers at once; at most eight additional waiting requests; 3s
bounded waiting then HTTP503 Retry-After1. Queue is invite-only opt-in,
default existing immediate cap2 unchanged. It must not exceed active cap,
unbounded wait or queue allocation, duplicate evidence fetch/charges,
or allow revoked/expired identity to get material after waiting. Ordered
async semaphore; total slots released on cancellation/error; freshly
check active invitation and Access-assertion expiry after queue wait before
forwarding to SDK. Existing evidence scope and budgets unchanged.

Compare actual local TLS SDK 1/3/5/10 burst and queued workloads against
the old packaged D runtime with stricter known-tool-503 retry correlation.
Use independent repetitions; do not treat earlier initial broad-503
test-harness error as proof of runtime overcharge. Capture protocol method/
status only (no request arguments or IDs). Candidate gate: two 10-burst
runs complete all ten exact sessions, no budget anomalies, auth denied
after revoke, active peak<=2, and explicit timeout/total-cap/cancellation/
revocation controls. If gate fails keep default unchanged. No actual
Cloudflare, AWS, real invitees or host generation.
