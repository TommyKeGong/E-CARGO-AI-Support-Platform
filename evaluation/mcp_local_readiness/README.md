# Optional local protected MCP readiness check

No probe runs by default:
```sh
python scripts/check_mcp_local_readiness.py
```

For an **already-running HTTP MCP candidate on this same machine**, explicitly supply its actual port and its configured public issuer URL (not a key, token, password, session or private client configuration):
```sh
python scripts/check_mcp_local_readiness.py --port 8765 --issuer https://issuer.example.invalid
```
Replace both illustrative values with the operator's actual local settings. Do not use this command to check a public deployment, HTTPS proxy or stdio transport.

Checks only these three anonymous HTTP GETs on 127.0.0.1 at the one supplied port: health (strict JSON status ready), protected-resource discovery (canonical resource and exact expected issuer match), and /mcp (Bearer challenge referencing that same local metadata URL and HTTP 401). This uses the Python standard library; no proxy environment interpretation, redirects, credentials, client configuration, database/model import, issuer connection or public routing. Short timeout and bounded JSON body. Response bodies and raw headers are never printed. No "login succeeded", authorized search or data rights claims are made. Exit 0 means the local anonymous readiness signals matched; 1 means not verified; 2 means unconfigured/invalid. A ready signal is self-reported by the service, not an identity attestation or proof of remote availability.

Test with standard Python:
```sh
python evaluation/mcp_local_readiness/test_readiness.py
```
The optional actual MCP SDK smoke, using the project's installed backend/test environment:
```sh
PYTHONPATH=backend MCP_READINESS_SDK_FIXTURE=1 python evaluation/mcp_local_readiness/test_readiness.py
```
Windows PowerShell:
```powershell
$env:PYTHONPATH="backend"; $env:MCP_READINESS_SDK_FIXTURE="1"; python evaluation/mcp_local_readiness/test_readiness.py
```
The latter checks actual protected SDK discovery and anonymous challenge on a dedicated ephemeral TCP port, with a synthetic health route and empty in-memory evidence repository; no real database preflight or authorized tool call is exercised. All test inputs are fictional; no external host contacted. No public deployment or real commercial host tested.
