# J4: Installable local-only MCP wheel

A standard PEP 517 setuptools build, separate from the J2 source-only ZIP and the
existing backend. Package namespace `ecargo_evidence_local`, console entry point
`ecargo-evidence-local`, Python 3.12 only. Uses the existing rights-scoped memory
repository, lexical retrieval, stdio adapter and identifier resolver, unchanged
except for relocating exact committed source bytes under the package namespace.
No top-level `app` namespace, SQL, ONNX, PDF, user corpus, real evidence, credentials,
database or dependency binaries. The tiny sample is invented only.

## Build and audit (owner, no publishing)

Create a clean Python 3.12 build venv and install pinned standard build tools from
authorized matching official wheels (or explicitly authorize official PyPI):
```sh
python3.12 -m venv /absolute/build-venv
/absolute/build-venv/bin/python -m pip install --no-index --find-links /approved/build-wheel-directory setuptools==80.9.0 wheel==0.45.1
mkdir /absolute/output
python3.12 -B scripts/build_mcp_local_wheel.py \
  --commit <reviewed-full-commit-sha> \
  --build-python /absolute/build-venv/bin/python \
  --output-dir /absolute/output
```

The builder checks its own bytes against the explicit reviewed Git snapshot,
copies only regular allowlisted Git blobs, records exact byte hashes in a package
source manifest and generates version `1.0.0+git.<12hex>`. It invokes pip's standard
PEP 517 frontend with setuptools backend in the pinned build venv, no network or
dependency resolution, fixed source date epoch. It audits exact runtime copies,
dist-info, console entrypoint, dependencies, pure Python `py3-none-any` tag and
wheel RECORD integrity. The wheel never reads or packages the working-tree
payload, Git config/history/identity, source directories or untracked material.
No project license assertion is created. See the packaged notice.

## Install into isolated environment (owner/operator)

Verify the wheel SHA-256 against the independent owner-provided receipt before
install. Create an ordinary venv in a user-writable directory (no admin needed):
```sh
python3.12 -m venv /absolute/local-mcp-venv
/absolute/local-mcp-venv/bin/python -m pip install --no-index \
  --find-links /approved/runtime-wheel-directory \
  --constraint /path/to/constraints-py312.txt \
  /path/to/ecargo_evidence_local-1.0.0+git.COMMIT-py3-none-any.whl
/absolute/local-mcp-venv/bin/python -m pip check
```
The constraints file from J2 pins the SDK transitive versions; dependencies are
not bundled in the project wheel. With explicit approval, use official PyPI and
`--only-binary=:all:` instead of a local wheel directory. No source builds are
needed. Windows PowerShell equivalent:
```powershell
py -3.12 -m venv C:\path\local-mcp-venv
C:\path\local-mcp-venv\Scripts\python.exe -m pip install --no-index --find-links C:\approved\wheels --constraint C:\path\constraints-py312.txt C:\path\ecargo_evidence_local-1.0.0+git.COMMIT-py3-none-any.whl
C:\path\local-mcp-venv\Scripts\python.exe -m pip check
```
Use actual paths and filename. A universal wheel tag is not proof all OSes were
executed; platform-specific dependencies need appropriate wheels. No PyPI project
registration, release upload, Git remote or network server is needed.

## Desktop host configuration

Example standard MCP host configuration (adapt to the host's documented config):
```json
{
  "mcpServers": {
    "ecargo-evidence-local": {
      "command": "/absolute/local-mcp-venv/bin/ecargo-evidence-local",
      "args": [
        "--pack", "/absolute/approved/pack.json",
        "--principal", "owner-selected-principal"
      ]
    }
  }
}
```
Windows console command path is `C:/absolute/local-mcp-venv/Scripts/ecargo-evidence-local.exe`.
No PYTHONPATH, source checkout or module invocation required. Use a rights-reviewed
operator-selected absolute pack path; the server refuses DB configuration and
does not expose a network listener. Omit both arguments for empty mode. To find
the included fictional sample path for a local demo only:
```sh
/absolute/local-mcp-venv/bin/python -c "from importlib.resources import files; print(files('ecargo_evidence_local').joinpath('synthetic.json'))"
```
Use that absolute path and principal `local-demo`. No real evidence pack should
be distributed in the wheel. Local retrieval authorization cannot revoke
material an authorized client has already received.

## Acceptance

Run the independent SDK smoke from a clean temp working directory and no source
PYTHONPATH. It tests actual installed console entrypoint discovery, lexical/DOI
search, exact content hash fetch, unknown ID/DOI, revocation in same session,
other authorized item retained, incorrect principal, oversized input, empty
mode, raw stdout JSON-RPC framing and normal EOF. Optionally compare the older
verified J2 source kit against common queries/fetches; the J2 comparator alone
uses its historical PYTHONPATH launch. Results report aggregate counts/hashes,
not payload. Actual Linux/Windows/Mac execution belongs in separate receipts.


## Observed clean installation
At reviewed commit `a1ab8419c7e01830669e91cd74e4294fce7a26e3`, the
`py3-none-any` wheel was byte-identical across two builds (16,998 bytes;
SHA-256 `007e300460466141661b9d05b511815650febe3739b9c5e92303a6863e8cb428`).
Two independent clean Linux offline installs each completed 14 official wheel
SDK calls, two raw JSON-RPC messages, and a separate five-call identifier
probe. For comparison, seven shared calls produced exactly the same evidence
results as the appropriate v1/v2 portable source kit. The installed server ran
from an empty outside-repository directory with no PYTHONPATH. See [metadata-only
receipt](../evaluation/mcp_local_wheel/observed-linux.json). These were fictional
fixtures, not a commercial AI host. No package was uploaded to a public package
index. The source kit has a separate platform acceptance record.


A separate [native Windows receipt](../evaluation/mcp_local_wheel/observed-windows.json)
confirms the same wheel, 14 actual SDK calls, two raw protocol messages and
seven shared-contract comparisons with the v2 source kit. The Windows run used
a fresh Python 3.12.14 virtualenv and official dependency binaries, without
Docker or a model. Not a production host test.
