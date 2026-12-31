# Optional, bounded invite-origin queue

The previous immediate Admission profile remains the default. The new
single-origin queue is intended for explicitly approved trial use and future
low-resource hosting, without increasing the active HTTP handler cap. It
allows up to ten in-flight authenticated requests total, two active at once,
three seconds bounded active-slot wait, and HTTP503 Retry-After:1 beyond
capacity. It also bounds body read to 32768 bytes, 256 chunks and three seconds
while preserving buffered ASGI body exactly once. A disconnected waiting
client is not sent into the SDK; cancellation and exception release bounded
slots. Check identity/expiry/revocation again after waiting.

Install the qualified new runtime and keep the same existing reviewed
configuration and dedicated state DB. The optional serve flag is:
```
python -B -m app.evidence.invited_cf_access --config PRIVATE/config.json --enable-invited-origin serve --enable-bounded-invited-queue
```
Rollback to previous immediate behavior: stop only the dedicated origin and
restart with the same command **without** the final queue flag. No file/DB
rollback or grant recreation; counters/replay persist. Do not reconfigure
shared Windows services or change external ingress/authentication as part of
this exercise. Actual new behavior needs separately authorized deployment.

Important: queue protection is per process. Do not blindly add Uvicorn
workers/replicas and multiply active cap; SQLite single-origin authorization
and budgets are designed for a dedicated single deployment. A future
multi-node AWS plan needs centralized authorization/budget and capacity
coordination, not multiple SQLite copies. Single local loopback HTTPS via
authorized private ingress is sufficient for the pilot; no local generation
or GPU, Docker, paid AI API key or paid AWS provisioning in this qualification.

The raw 503 has no debit if it occurs before entering the evidence service.
A tool HTTP200 with a subsequent SDK tools/list503 is not a failed search;
blind retry can incur a second legitimate attempt. No automatic ambiguous
retry or repeated fetch; the existing budget/replay enforcement stands.
The queue reduces otherwise incidental schema-request 503 but cannot
guarantee exactly-once end-client delivery after a network failure.
