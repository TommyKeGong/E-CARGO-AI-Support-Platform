# CCD1: print a fictional-fixture local stdio client configuration

This standalone read-only helper prints JSON to stdout. It does not read,
edit or merge any existing AI/host configuration, inspect a user's home
directory or secrets, download packages, start a commercial host or open
any external URL. It accepts no custom wheel, source or corpus paths.
The only permitted fixture is the exact invented `synthetic.json` included
in the reviewed local wheel d2b119bb1884, principal `local-demo`.
No real E-CARGO article or production data are used.

Install only the previously provided and reviewed wheel into a dedicated
Python 3.12 virtual environment, with the corresponding reviewed local
dependency wheels and constraints. Compare its SHA256 to
`f2565fad05b74f86754dea55845992d6f56f3f11d7c3b4ceb00dce46600b6a36` before
installing; the helper does not install anything. It requires the selected
venv's isolated interpreter (`-I`), picks the regular installed module
within that venv, and checks all exact wheel package/metadata member
content hashes plus regular pip installation and RECORD consistency.
It rejects missing/different/extra modules, source-only copies and invalid
fixture content. The byte hashes check the reviewed **file content**, not
an author signature, package provenance attestation or protection from a
compromised interpreter, local environment or modifications made afterward.

Run using the same Python that has the wheel installed:

Unix:
```sh
/path/to/reviewed-venv/bin/python -I -B scripts/print_mcp_local_config.py
/path/to/reviewed-venv/bin/python -I -B scripts/print_mcp_local_config.py --format core
```

Windows PowerShell (replace venv path with your dedicated installed venv):
```powershell
& '.\.venv\Scripts\python.exe' -I -B '.\scripts\print_mcp_local_config.py'
& '.\.venv\Scripts\python.exe' -I -B '.\scripts\print_mcp_local_config.py' --format core
```

Default prints a common JSON fragment shaped like
`{"mcpServers":{"ecargo-evidence-local":{"command":"…","args":["…"]}}}`;
core prints only `{"command":"…","args":["…"]}`. Both use the absolute
selected venv interpreter and exact absolute installed fixture path, with
Python's JSON escaping for Windows separators, spaces and Unicode. These
are **illustrative JSON fragments**, not a universally accepted client
schema: the actual desktop/CLI product's supported stdio configuration
and location may differ. Use only the settings the host officially
documents; do not blindly overwrite its existing configuration. The script
does not launch or configure any host. Keep the wheel/venv available at
the emitted paths, and regenerate after moving them. The stdio child runs
with `-I -B -m ecargo_evidence_local.stdio_pack` (official SDK receives
argument array directly, not a shell command).

The two emitted paths may contain your local Windows/Unix username;
do not publish the generated config or share it unnecessarily. No other
environment data is emitted. A host's own behavior (including any external
processing) is outside this test. Fixture-only config has no permission
for actual E-CARGO research text or a remote service.

## Acceptance

Linux actual independent d2b119bb1884 installed wheel/official SDK 2.4.1:
run from the repository root with the dedicated venv:
```sh
/path/to/reviewed-venv/bin/python -I -B evaluation/mcp_local_client_config/test_config.py \
  --out /private/new-ccd1-receipt.json
```
Both emitted JSON shapes agree. SDK spawns the exact generated argv in a
new temporary working directory, lists tools, searches and fetches one
fictional item and closes the session. A separate process launched with
that exact argv exits zero on empty stdin. Four disposable package-copy
negative checks reject source-only impostor, tampered fixture, extra module
and deleted RECORD. Unknown corpus CLI path is rejected without echo.
The Linux test includes a synthetic Windows path roundtrip. A separate native Windows operator subsequently reported that the original d2b119bb1884 venv passed the real generated argv, both JSON shapes, four installation denials, a search/fetch and EOF. The actual Windows receipt was retained on the operator computer; the committed JSON here remains the Linux run, not a substitute Windows log.

For independent Windows acceptance use the actual matching venv and
new local receipt path (not an AI configuration file):
```powershell
& '.\.venv\Scripts\python.exe' -I -B '.\evaluation\mcp_local_client_config\test_config.py' --out '.\ccd1-windows-receipt.json'
```
Expected exact synthetic fixture/hash, two formats, SDK search/fetch and
EOF exit, four rejection cases. No commercial AI account, API key, Docker
or model needed for this test. A real host/account connection remains
separate and unverified.
