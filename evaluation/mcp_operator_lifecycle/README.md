# H1b final verified lifecycle smoke

See [operator runbook](../../docs/mcp-operator.md) for actual CLI reproduction.
See PLAN.md for initial design (some broader features deliberately deferred).
The recorded final run used a new temporary private PG16.16 + pgvector 0.8.7
cluster, separate operator/reader roles, and official SDK loopback HTTP using
fixture principals (not a public identity provider). Test artifact:
`verified-receipt.json` is metadata-only: 44 named checks, 42 actual CLI
invocations, 13 actual SDK search/fetch tool calls, no LLM calls, no external
inference. Three authorized real slices from two exact previously approved
CC BY4.0 PDFs; all content hashes matched. Additional fictional versions and
two hand-set synthetic vectors tested version replacement and revocation
purge behavior. No real licensed corpus vectors were generated here. Final
counts array is ordered papers, chunks, releases, grants, excerpt vectors,
events, tombstones, generation: 3,4,4,4,0,9,9,9. The disposable cluster stopped.

The pypdf dependency emitted a CFF font-parser availability warning during the
test's independent expected-text extraction. Exact normalized excerpt hashes,
not presumed PDF-wide text quality, determined acceptance. The CLI suppresses
PDF parser logging and returns only safe error types. No source passages or
credentials in this receipt; no claim of quality or complete corpus coverage.

Not covered: public OAuth/remote host production authorization, full-corpus
licensing, dense activation within import, regrant of a revoked current ID,
arbitrary new publisher editions, cryptographic policy approval or recovery
of previously sent evidence. Existing Web/MCP runtime is not changed.

A second, separately initialized candidate database repeated all 44 checks and
produced the [same metadata-only receipt](independent-replay.json), byte for byte.
