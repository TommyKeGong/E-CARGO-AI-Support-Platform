# SOAK1: infrastructure interruption, formal result incomplete

The real formal 300-second-cadence test began at 10:07:45.599722 UTC
on 2026-12-24 and was ready at 10:07:49.495004 UTC. The sixth
formal sample was observed at approximately 10:32:49.57 UTC (05:32:49 ET).
Do not count the earlier fast rehearsal as part of the formal soak.

**Last actually observed:** six successful consecutive formal samples
over 1500.067 seconds; 34 health/tool calls, three expected denials
all successful, zero unexpected errors in those samples. At sample five,
a fictional reader grant was withdrawn and both old and fresh simulated
SDK clients denied it while the other reader retained access. At sample
six, a normal issuance/registry rotation occurred with no observed service
restart. Installed operator reader wheel version `1.0.0+git.73cf201762f6`.
Server process RSS 107796 KiB initially and 96232 KiB at sample six;
peak server HWM 107796 KiB. The collected partial mixed-call latency
summary is p50 32.739ms and p95 157.713ms (n=34), not a production
latency or availability benchmark.

After sample six, the foreground executor transport disconnected and its
recovery attempt timed out at 45 seconds. The same cloud environment ID
was reattached at 10:38:46 UTC. The original temporary repo and raw live
receipt were absent, and the visible reattached namespace had no previous
PostgreSQL or MCP process. This is evidence of the workspace being
reinitialized from the tool's perspective, **not proof that the previous
server or PostgreSQL cluster completed a normal shutdown**. Their actual
cleanup and any subsequent sample results cannot be verified. No
replacement run was launched. The planned finish (10:41:30 local) and
cleanup deadline (10:45 local) are not reported as observations.

[soak1-recovery-truncated.json](soak1-recovery-truncated.json) is a
separately reconstructed summary using values actually reported by the
monitoring worker from the final visible live receipt; it is **not** the
original `observed-live.json` and is not a completed `observed-final.json`.
The raw receipt is unavailable. The failure is recorded separately from
product quality. Neither long-run uptime nor a cause within MCP itself is
established. The test used fictional records and the private isolated
Linux loopback/PG candidate, not production, a real host or a model.
No exposure or changes to the pre-existing Academic Copilot/Kegong
web service were made.
