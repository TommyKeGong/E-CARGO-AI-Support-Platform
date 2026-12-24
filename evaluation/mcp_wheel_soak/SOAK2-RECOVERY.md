# SOAK2 separate retry: independent infrastructure interruption

This was separately authorized after SOAK1's infrastructure interruption.
Never combine their samples into one elapsed interval or claim a completed
multi-hour qualification. No third soak was attempted.

The operator wheel frozen at version `1.0.0+git.73cf201762f6` (54,110B)
was independently rebuilt in a new private directory. An initial rebuild
with owner-only file modes differed in archive bytes and was **not used**.
A single reviewed packaging-mode-only correction within the private parent
directory produced the exact previously qualified wheel SHA
`fa31ab5730b0edecae16a1c1e3b818652d426b10b1eee8c9b225b80f24ca3f15`.
The independent native PostgreSQL 16.16/pgvector0.8.7 official-source
rebuild was verified against the authorized upstream hashes. Different
explicit private native build flags are documented in the operator records;
the native binaries are not represented as the old SOAK1 build.
Before starting formal sampling, a **separate short lifecycle rehearsal**
passed six samples / 34 calls, including the specified reader withdrawal
and token rotation. Its candidate and cluster stopped normally. Do not
count that rehearsal as formal time.

Formal SOAK2 started 11:00:40.740Z on 2026-12-24, with service ready
11:00:44.469Z. The first actual scheduled sample completed all **5/5**
health/tool calls (two fictional subjects, SDK 2026-07-28). Server process
first RSS/HWM 111396 KiB; observed mixed call p50 18.044ms, p95 82.134ms
(n=5). Zero observed unexpected service errors in that one sample. A durable
external copy of the original atomic raw file was immediately made:
2697 bytes, SHA256
`47f36f776b81dc31a8b3b6a0acac5a8d7d6611d7550efad24e8033f11f4efeba`.

At about 11:02Z, the executor transport again disconnected and recovery
timed out. Read-only recovery at 11:06:26Z, after the second planned sample,
found the original atomic raw file unchanged. No final or stop flags existed;
the reattached namespace did not show the previous service or PG processes,
and the read-only PG status reported no currently visible server. Temporary
data remained. This does not prove the original namespace completed graceful
cleanup. Exactly **one** formal sample and **five** formal calls are confirmed,
with **zero confirmed inter-sample duration**. Formal withdrawal and rotation
were not reached. No claim of a product failure, long run, uptime percentage,
continued interval or normal cleanup follows from this executor interruption.

Original raw sample, independent 4015-byte reconstructed summary (SHA
`9f8c0ebecec007978b69b22984e9730311a23ba06c46c2393387a1f8af7c1c59`)
and 23631-byte audit archive (SHA
`39091dfe6dbe17ce837b934fbef2dc5bba0d8ca3609252f1a9f9122f127c12ed`)
were privately archived separately. Their original operator receipts and
paths are intentionally not redistributed in public Git. This is a public-safe
metadata report only. Both formal experiments used fictional loopback records
and prior installed wheel versions, not real commercial AI, production or
later source changes. The subsequent MRRuntime1 short source integration
is a distinct feature test, not a third soak.
