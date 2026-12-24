# CCD2: recommended local fictional-fixture trial

Use the current reviewed **local** wheel
`ecargo_evidence_local-1.0.0+git.73cf201762f6-py3-none-any.whl`
(SHA-256 `4be939da5157ddf68cecbff8b7b05e9f143c059c3c35cfb40226e9b75e689773`).
Install it in a dedicated Python 3.12 venv using the approved platform-specific
offline dependencies. Keep `scripts/print_mcp_local_config.py` and
`scripts/print_mcp_local_config_v2.py` together unchanged.

**One recommended step after installation, from PowerShell:**

```powershell
& '.\.venv\Scripts\python.exe' -I -B '.\scripts\print_mcp_local_config_v2.py'
```

The output is an illustrative JSON stdio fragment using the selected venv and
the exact packaged fictional fixture. Use only the real target application's
officially documented configuration format; this helper does not read, edit,
merge or start any host. It does not accept real articles, private corpora,
an arbitrary package or a remote URL. No AI account or model is needed for
the fixture. The generated paths may expose the local account name; do not
publish them. A software version is not website or production deployment
proof.

CCD2 also detects the earlier reviewed d2b119bb1884 installed distribution for
compatibility only. That old server still declares 0.1.0; both new protocol
handshakes declare 1.0.0+git.73cf201762f6 for the recommended wheel. Exact 13
non-RECORD member pins, installed RECORD, isolated interpreter and unchanged
sample are required; a changed or unknown installation yields no config.
The original CCD1 standalone file and prior frozen receipt are unchanged.

Linux acceptance exercised both real installed wheels using the printed exact
argv in an empty temporary working directory with actual SDK stdio pipes:
initialize 2025-11-25 and discover 2026-07-28, fictional search/fetch,
clean EOF exit0, verified both JSON forms and rejected arbitrary pack
argument plus four malformed installation cases. No host configuration or
network/model calls. See the `observed-*-linux-final.json` receipts.

An independent operator then ran the current 73cf201 CCD2 packaged test
on native Windows, separate from the legacy CCD1 check. The operator
reported the sealed trial ZIP and all seven inner digests matched. In a
dedicated Python 3.12 / official MCP 2.4.1 environment the actual generated
argument vector launched the installed wheel; both the 2025-11-25 initialize
and 2026-07-28 discover handshakes returned
`1.0.0+git.73cf201762f6`, and each completed fictional search and fetch.
The 13 wheel-member pins and distribution RECORD matched, both printed JSON
forms agreed, four unsuitable installations and an arbitrary corpus path
were rejected, and clean EOF returned 0. No real AI client settings were read
and no network/model calls were made by the acceptance test. This paragraph
summarizes the operator's own Windows output; the Linux JSON files remain
Linux observations, not substituted Windows machine logs.
