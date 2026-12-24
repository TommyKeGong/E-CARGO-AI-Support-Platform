# Reproduce the released local trial without publishing a package

The recommended 73cf201 local trial is a small **fictional** evidence example.
Its eight archive entries are seven listed payloads and the corresponding
SHA256SUMS.txt. It includes no user corpus, scholarly passage, account
credential, AI host configuration or runtime dependency wheels. Python 3.12
and Git suffice to assemble it if the exact previously built local project
wheel is available. Verification needs only Python's standard library.

**Already have the ZIP?** From a checkout containing the verifier:

```sh
python -I -B scripts/reproduce_mcp_local_trial.py verify ECARGO-MCP-Local-Trial-73cf201.zip
```

This reads and checks the original archive bytes and the seven separately
pinned payloads. Nothing is extracted, installed or executed.

**Starting with source?** Obtain a clone that includes the reviewed wheel
commit `73cf201762f61ac0df4193b637dc128cb47ecd4e` and onboarding commit
`a94f7ba9f10c500204b247bc8404302c0980579e`. A source download containing no
Git history is not enough to reconstruct earlier blobs. Build the standard
local wheel following [the wheel build requirements](mcp-local-wheel.md) in
a separate empty build directory, using that exact wheel commit and the
pinned Python 3.12 build dependencies. The wheel must hash to
`4be939da5157ddf68cecbff8b7b05e9f143c059c3c35cfb40226e9b75e689773`.
Use the wheel builder from that same commit in its own checkout if it has
since changed. Do not substitute the different operator/server wheel.

Then, from the current feature checkout, with a fresh output filename:

```sh
python -I -B scripts/reproduce_mcp_local_trial.py build \
  --wheel /absolute/output/ecargo_evidence_local-1.0.0+git.73cf201762f6-py3-none-any.whl \
  --out /new/path/ECARGO-MCP-Local-Trial-73cf201.zip
```

The assembler reads **six** exact historical Git blobs (guide, constraints,
three command-line helpers and an acceptance script), validates each content
digest, and adds the separately checked local wheel and generated manifest.
Working-tree content, untracked files, credentials, literature, database,
network and AI services are not used. The output is written only after the
complete in-memory archive matches the original. Existing output files are
never overwritten. Fixed entry order, DOS metadata, permission bits and
DEFLATE settings reproduce the historical ZIP. A different compression
library may produce different bytes: fail rather than silently claim an exact
rebuild; verifying the existing identical ZIP does not require recompression.

Expected: **32,219 bytes**, SHA-256
`193dbae865a2919779bde85c2647aaf1f31bd30514f49692ae3fdfdfe15d2ebf`.
Two independent, previously built exact wheel outputs produced this same digest
and matched the independently saved original on Linux. This packaging check is
distinct from the [actual installed Windows and Linux SDK tests](../evaluation/mcp_local_client_config_v2/README.md).
It does not publish to PyPI, GitHub Releases or a public MCP service. The digest
is a reproducibility check, not a publisher signature.
