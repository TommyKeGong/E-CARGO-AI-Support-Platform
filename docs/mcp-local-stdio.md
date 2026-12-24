# J1 — Local STDIO evidence pack (single operator / no database)

This intentionally narrow option is a useful **local** alternative to the
protected remote MCP service. A compatible AI host that can spawn a process
starts E-CARGO's read-only STDIO adapter. Its own model consumes the returned
approved excerpts and generates an answer. E-CARGO does not need a user's
OpenAI/Gemini key, remote issuer, PostgreSQL driver, model weights, embedding
runtime or network listener for this option. Model subscription/API costs and
data-processing conditions belong to the user's chosen host.

**Trust boundary:** this is not the remote multi-user service and cannot replace
OAuth or a rights-scoped shared database. The operator chooses one fixed pack
and one matching principal at process start. Anyone allowed to read that local
file can read its contents; this principal is a local binding, not proof of a
real identity. The intended host may transmit tool results to its model
provider. Include only excerpts and source metadata the operator has independently
authorized for that host, never a full private research database, licensed
textbook, private PDF library, user conversation or credential file.

## Local installation and launch

Use a dedicated Python 3.12 environment, install `backend/requirements-mcp-local.txt`
(pin `mcp==2.4.1`, the existing SDK dependency), and use the existing
`backend/app/evidence/{service,mcp_adapter,stdio_pack}.py` with parent package
initializers. No FastAPI web stack, SQLAlchemy, pgvector, encoder or PDF reader
is needed. From repository root:

```sh
PYTHONPATH=backend python -m app.evidence.stdio_pack \
  --pack /absolute/path/to/evaluation/mcp_stdio_pack/sample.json \
  --principal local-demo
```

The process communicates JSON-RPC over stdin/stdout. Normal stdout is the MCP
protocol, not an interactive chat. No HTTP endpoint is started. With both
options absent it starts an empty service. Supplying only one of the two, an
invalid principal, or a relative path is rejected. Operator-approved absolute
file path and matching principal are fixed arguments, not tool inputs.
Never forward the projects' database or other service environment files;
recognized DB connection environment variable names are explicitly refused
without accessing their values. The host must avoid passing credentials to any
child process in the first place. The SDK launcher uses an explicit minimal
environment rather than loading secrets from the project.

## Pack v1 schema

See [sample.json](../evaluation/mcp_stdio_pack/sample.json), a 100% fictional
example with fabricated DOI strings and deliberately non-resolving
example.invalid links. This is **not** E-CARGO academic data or proof of source
licensing.

The entire JSON object has exactly these keys:

- `schema`: `ecargo-stdio-pack-v1`.
- `principal`: an exact local label, matching the command argument; no wildcard.
- `sources`: an array of independently approved source registrations. Exact
  fields: `source` (stable ASCII label), `edition` (lowercase 64-character
  source SHA-256), `title`, `url_base` (HTTPS citation base, no credentials,
  query or fragment), `doi` and `isbn` (normalized value or null),
  `attribution`, `license_url` (HTTPS), `external_transfer` (JSON boolean).
  The source must be unique within the pack.
- `items`: exact fields `id` (existing `ev1_...` evidence ID), `source`
  (registered source label), `edition` (same digest as source), `locator`,
  `page` (positive physical PDF page number), `text`, `text_sha256`,
  `external_transfer` (JSON boolean). The canonical URL is the registered base
  plus `#page=N`. The ID is the existing Evidence hash binding source, edition,
  locator, title, passage, page, DOI/ISBN, attribution/license and canonical URL.
  Every row must have an exact ID matching its contents and metadata.

Bounds: 4 MiB UTF-8 JSON file, at most 128 sources and 500 items, each excerpt
at most 3600 characters, title 240, locator/DOI 256, attribution 512, license 256,
source/subject label 128, HTTPS URL base 2030, page 1–100000. Both source and
item must have explicit true external-transfer flags to appear. Missing,
unknown, duplicated, malformed or inconsistent fields (including text hash,
edition, registered source or Evidence ID) refuse the **entire** snapshot.
An explicitly false source/item flag denies that source/item. Prefer deleting
revoked material from the physical pack, since a false flag does not erase text
from disk. An oversized, missing, invalid, permission-mismatched or wrong
principal pack behaves as an empty snapshot: search returns no evidence and
fetch replies unavailable. This intentionally does not prove a negative
research claim.

Source SHA and license/attribution fields pin the operator's reviewed version
and declarations; the runtime cannot infer redistributability or check that
the source was legally acquired. Evidence IDs/hash checks prevent accidental
misbinding, not adversarial tampering by the trusted operator.

## File and revocation semantics

The fixed path is reread for each search or fetch, using bounded descriptor
reads and before/after file identity/size/time checks. Use atomic replacement of
the complete valid JSON file, placed in a private operator-controlled directory.
On POSIX the final file must be regular, owned by the executing user and not
group/other writable; final symlinks are refused. Restrict the directory and
file to intended local users (for example mode 600). The Windows path checks
are portable regular-file/size/identity checks, not a Windows ACL implementation;
use your OS ACLs and a trusted directory, preferably an already-public
redistributable pack. **Windows real execution and ACL behavior are not yet
claimed verified by this test.**

A withdrawn item/edition or source is unavailable on the next operation in the
same process. A content or metadata change without a new correct evidence ID
fails validation; rebuilding an explicitly approved new version with its own
ID succeeds after replacement. No cache silently restores older material.
Already returned or copied excerpts cannot be recalled from the host, its
conversation, logs or model provider. An in-progress operation using a valid
snapshot can complete; revocation is defined at the next operation.

## Host configuration examples (not installed)

For a host that supports **local STDIO processes** such as documented Codex CLI
or desktop MCP configuration, use the operator's dedicated interpreter,
absolute pack path and package directory. Example TOML (replace placeholders
with actual paths; no credentials in environment):

```toml
[mcp_servers.ecargo_local]
command = "/absolute/local-kit/.venv/bin/python"
args = ["-m", "app.evidence.stdio_pack", "--pack", "/absolute/local-kit/evaluation/mcp_stdio_pack/sample.json", "--principal", "local-demo"]
env = { PYTHONPATH = "/absolute/local-kit/backend" }
```

On Windows use the dedicated interpreter's absolute `.venv\Scripts\python.exe`
path and escaped backslashes if writing a JSON/TOML string. The equivalent
Claude Desktop/Claude Code style local configuration is:

```json
{
  "mcpServers": {
    "ecargo_local": {
      "command": "/absolute/local-kit/.venv/bin/python",
      "args": ["-m", "app.evidence.stdio_pack", "--pack", "/absolute/local-kit/evaluation/mcp_stdio_pack/sample.json", "--principal", "local-demo"],
      "env": {"PYTHONPATH": "/absolute/local-kit/backend"}
    }
  }
}
```

Confirm the target application's version/support and operator permission before
editing any real config. VS Code/Copilot also has a documented local stdio
configuration but its project file format can differ. ChatGPT **web** does not
read local Codex CLI config or spawn this process directly; a separately
approved remote connection or supported tunnel is required. The local mode is
not an Internet-accessible MCP endpoint. No actual commercial host settings
were changed or tested.

References: [Codex/ChatGPT MCP setup](https://learn.chatgpt.com/docs/extend/mcp?surface=cli),
[Claude Code MCP setup](https://code.claude.com/docs/en/mcp),
[Claude remote/local distinction](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp),
[VS Code MCP configuration](https://code.visualstudio.com/docs/agents/reference/mcp-configuration).

## Evidence of implementation (isolated December 24 test)

- Six local validation tests passed.
- Official Python SDK 2.4.1 spawned actual STDIO servers on Linux. Twenty
  synthetic tool calls validated both the modern 2026-07-28 and legacy
  2025-11-25 protocol paths, normal/no-hit and denied results, same-session
  revocation/reapproval of immutable ID, empty default, invalid/missing/wrong
  principal handling, and retention of another approved item.
- Five additional actual STDIO calls used two **previously approved** exact
  E2 excerpts from two CC BY 4.0 publisher editions. Frozen corpus SHA,
  publisher PDF SHA, excerpt SHA, Evidence ID, page and license all matched.
  This is evidence transfer fidelity, not research QA accuracy. The temporary
  pack was removed; only metadata/hash receipt was retained, and no actual
  excerpt pack/PDF is distributed with the sample.
- EOF clean, known DB-configured environment refused before sending protocol,
  no network listener, database access, generation or actual host account.

See [repeatable runner](../evaluation/mcp_stdio_pack/README.md) and
[observed results](../evaluation/mcp_stdio_pack/observed.json).

To try two actual E-CARGO paper excerpts without a network call, follow the [offline licensed-paper preparation workflow](../evaluation/mcp_local_paper_trial/README.md). It reconstructs two specific approved excerpts from separately obtained files and never includes article text in the portable distribution.
