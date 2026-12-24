# E-CARGO Evidence local MCP kit v2

Source-only, local **stdio** MCP server for a rights-reviewed exact excerpt pack.
It provides read-only `search` and `fetch`; no AI generation, remote listener,
SQL, PDFs, ML backend, credentials, external retrieval, or corpus access. The sample
is invented and not academic literature.

## Install and check (no administrator access)

Requirements: CPython 3.12 and a user-writable folder; do not run as administrator.
No existing project backend environment is necessary. Choose the platform’s normal
Python install. Verify the archive SHA-256 against the operator-provided receipt
before extraction, then extract into a new folder.

**Windows PowerShell** (example from extracted kit root):
```powershell
Get-FileHash -Algorithm SHA256 C:\path\ecargo-mcp-local-kit-v2-<commit>.zip
py -3.12 -B verify.py
py -3.12 -m venv ..\local-mcp-venv
..\local-mcp-venv\Scripts\python.exe -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: -r requirements.txt -c constraints-py312.txt
..\local-mcp-venv\Scripts\python.exe -m pip check
..\local-mcp-venv\Scripts\python.exe -B smoke.py
```

**macOS / Linux** (example from extracted kit root):
```sh
shasum -a 256 /path/ecargo-mcp-local-kit-v2-<commit>.zip
python3.12 -B verify.py
python3.12 -m venv ../local-mcp-venv
../local-mcp-venv/bin/python -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: -r requirements.txt -c constraints-py312.txt
../local-mcp-venv/bin/python -m pip check
../local-mcp-venv/bin/python -B smoke.py
```

On Linux `sha256sum` can substitute for `shasum -a 256`. Replace example paths
and the archive filename with real absolute paths. Keep the virtualenv outside
the extracted kit so verification sees only the exact allowlist. Pip installation
uses the official PyPI dependency index; for offline tests supply a separate
matching-platform wheel folder using `--no-index --find-links /path/wheels`
instead of `--index-url`. The package contains no wheels and no compiled binaries.
Platform wheel availability and execution are separately verified; check the
operator test receipt for actual platforms tested. Windows/macOS instructions are
not a claim they were executed.

For a fully fresh, portable smoke in a temporary directory, from kit root:
```sh
python3.12 -B ci_smoke.py --wheel-dir /path/matching-platform-wheels
# Alternatively, explicitly permit PyPI access:
python3.12 -B ci_smoke.py --online
```
On Windows use `py -3.12 -B ci_smoke.py --wheel-dir C:\path\wheels` (or
`--online`). No installation outside a disposable isolated virtualenv. The smoke
checks actual official SDK stdio search/fetch, scope refusal, fresh revocation,
and raw stdout JSON-RPC framing. Output is aggregate counts/hashes only.

## Configure a standard stdio-capable MCP host

The actual launcher is:
```sh
PYTHONPATH=/absolute/path/to/extracted-kit/backend /absolute/path/to/local-mcp-venv/bin/python -B -m app.evidence.stdio_pack --pack /absolute/path/to/extracted-kit/sample/synthetic.json --principal local-demo
```

Standalone stdio waits for JSON-RPC; it is not a terminal chat program. Do not
expect web login or a port. For a host accepting the common MCP server config
structure, adapt this example using actual **absolute** paths. Exact host support,
configuration naming, and Windows executable path depend on that host.

```json
{
  "mcpServers": {
    "ecargo-evidence-local": {
      "command": "/absolute/path/to/local-mcp-venv/bin/python",
      "args": [
        "-B", "-m", "app.evidence.stdio_pack",
        "--pack", "/absolute/path/to/extracted-kit/sample/synthetic.json",
        "--principal", "local-demo"
      ],
      "env": {
        "PYTHONPATH": "/absolute/path/to/extracted-kit/backend",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1"
      }
    }
  }
}
```

On Windows, use `C:/.../local-mcp-venv/Scripts/python.exe` and absolute
`C:/.../extracted-kit/...` paths, or double each backslash inside JSON. Do not
inherit database connection variables. The service explicitly refuses such
configuration. Empty mode (omit both `--pack` and `--principal`) serves empty search
results and denies fetch; an incorrect principal or malformed/unavailable pack
does not authorize any excerpt. The pack path is an owner-selected local file;
never grant remote or other users access to a pack merely by giving them this kit.

The supplied excerpt format binds exact source edition, locator, page, title,
metadata, source/item transfer approval and content hash to a single configured
principal. Owner must validate transfer rights independently. Do not replace the
sample by copying a full paper, private corpus or DB; the runtime validates
integrity and scope but cannot determine rights from text. Use an approved
excerpt pack only. Once a host legitimately receives a passage, it may retain it;
revocation prevents subsequent reads but cannot retract already returned text.

See LICENSING.md. No release, publishing or network service is configured.

Version 2 also verifies literal-first DOI selection with sentence punctuation and explicit multi-source guidance. Version 1 remains reproducible using its own original source snapshot.
