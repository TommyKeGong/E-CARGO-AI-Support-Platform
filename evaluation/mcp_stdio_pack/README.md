# Actual local stdio process smoke

The supplied sample is deliberately fictional and only tests the local
mechanism. It contains **no paper** or valid public citation link.
The runtime imports only standard-library code and the existing MCP SDK
adapter/service; it does not need model weights, a database, API keys, HTTP
listener or any installed research data.

Use Python 3.12 with the pinned SDK from `backend/requirements-mcp-local.txt`.
From repository/kit root, in the isolated venv:

```sh
PYTHONPATH=backend python evaluation/mcp_stdio_pack/run.py --receipt /absolute/result.json
```

In PowerShell:

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
.\.venv\Scripts\python.exe .\evaluation\mcp_stdio_pack\run.py --receipt .\stdio-smoke.json
```

The smoke starts real SDK stdio subprocesses using the sample and temporary
operator packs. It exercises modern and legacy protocol lifecycles, empty
default, authorized/no-hit/unknown fetch, same-session withdrawal, content
change with stale ID refusal, explicit new edition/ID reapproval, malformed/
missing/wrong principal pack recovery, approved other item continuity, EOF
and refusal of an invented database environment value. It never configures
or contacts a commercial host. Linux run measured 20 synthetic tool calls.
Windows-path invocation is provided for the forthcoming independent Windows
test; Windows itself has not been verified here.

For the separately authorized existing publisher fixture, optionally add
`--licensed-folder /absolute/path/to/the/frozen-E2-folder`. The folder must
already contain the exact `corpus.jsonl`, `agra.pdf` and `training.pdf` from
the pinned E2 run. The script checks the exact corpus and publisher artifact
SHA-256s, uses two specifically approved E2 record IDs, and confirms fetched
passage hash, immutable ID and citation metadata. It does not download or
redistribute the PDFs, copy the entire corpus to an exported pack, or send
licenced content to an external model. Temporary two-item pack is removed.
Only sanitized metadata and digests are in the receipt. This optional licensed
fixture is intentionally not included in the portable synthetic kit.

See [local operator schema and host configuration](../../docs/mcp-local-stdio.md).

A second Linux run used the clean CPython 3.12 lexical-only interpreter, independently repeated all 25 script tool calls, and matched the [publisher and synthetic receipt](independent-replay.json) byte for byte. This is a deterministic protocol and filtering check, not a claim of human-rated answer quality.
