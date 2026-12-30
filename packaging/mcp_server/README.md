# Protected MCP candidate wheel (operator-only, loopback)

Distinct from the existing local STDIO wheel. This package provides the
actual protected candidate console program, `ecargo-evidence-server`, in its
own `ecargo_evidence_server` namespace. It is not a public deployment, IdP,
production web application, database initializer, ingestion CLI or
authorization operator CLI. The source checkout's existing launch commands
and STDIO package remain unchanged.

W1 freezes Git commit `07a4d71bce096bdbacd92e439f0ae219bb5ee0aa`.
The explicit build allowlist includes only the protected runtime closure.
Three exact import relocations are recorded by source/packaged digest: two
runtime imports and the type-only PDF annotation import in section utilities
(not a PDF parser or runtime dependency). The archive contains no PDF,
source corpus, application assets, model weights, key, credential, config,
remote provider client, or absolute checkout path. The wheel is standard
PEP 517/setuptools (80.9.0, wheel 0.45.1) and carries the Git snapshot
fingerprint and hashes. Use Python 3.12:

```sh
python packaging/mcp_server/build.py --repo . --out /private/out \
  --build-python /private/build-venv/bin/python
python3.12 -m venv /private/server-env
/private/server-env/bin/pip install --no-index --find-links /private/reviewed-wheelhouse \
  /private/out/ecargo_evidence_server-1.0.0+git.07a4d71bce09-py3-none-any.whl
/private/server-env/bin/pip check
```

The wheelhouse must contain reviewed compatible third-party artifacts.
No external package retrieval is built into the candidate. Base lexical
install has no ONNX runtime, tokenizer, NumPy, model weights, generation or
Qwen. The `[dense]` extra explicitly selects the existing pinned
onnxruntime 1.24.2, tokenizers 0.22.2, numpy 2.2.6 candidate profile; model
assets must still be separately acquired, verified and supplied by an
authorized operator. Dense wheel install/inference is not qualified by W1.

Provision PostgreSQL/pgvector, its candidate manifest and rights/grants and
dedicated SELECT-only reader login separately using existing operator
review/approval procedures. No runtime migration or database ownership is
needed or allowed. Candidate configuration remains unchanged, including
trusted issuer, exact loopback canonical resource, registered clients,
verified public keys, registry and reader DB role. Keep the configuration
and registry local and protect the reader credential using the existing
`ECARGO_MCP_DATABASE_URL` environment mechanism. To start from any empty
working directory:

```sh
/private/server-env/bin/ecargo-evidence-server --config /private/candidate.json
```

The existing candidate CLI binds only 127.0.0.1, with proxy headers off.
Health is `/healthz`, MCP path `/mcp`. The existing U1 recipient-bound
optional profile is available when operator-provisioned; the legacy
principal-only profile is unchanged. U2 operator actions are not packaged
in this reader-wheel. No host registration or OAuth consent can be inferred
from a successful local fixture. Terminate the process normally on stop.
Withdrawal prevents future requests, not recovery of delivered content.

The [MRRuntime1 independent managed-local profile](MRRuntime1.md) adds a separate explicit managed HTTPS console command and frozen source snapshot. The original W1/M1/VSTAMP historical builds and CLI remain distinct.

The separate [MRRemote1 operator kit](MRRemotePilotWheel1.md) adds exact canonical remote runtime with an audited new wheel and manual installer-free guide, independently installed and qualified on fictional native SQL/TLS. Earlier local artifacts and entrypoints remain intact.

## Qualification

See `evaluation/mcp_server_wheel`. Two pinned build artifacts were identical
and verified by allowlist, archive structure, metadata and RECORD:
`ec2f276270173aa0604bd4f910cd40646f396635c5f9ae7f03747108f621991d`.
Fresh offline Python 3.12 venv installation and actual installed command
launch from an empty directory with source PYTHONPATH absent passed.
Synthetic native PostgreSQL with a dedicated non-owner read-only login,
locally signed ephemeral test issuer tokens, and official MCP SDK 2.4.1
passed health, 401 unauthenticated, exactly search/fetch tool list,
authorized search/fetch, withdrawal on same connection, and termination
in both legacy and U1 opt-in profiles. No real issuer, external host,
production database, real credentials, public listener or model call.
An initial build used unintended system setuptools through a resolved
venv Python symlink; the builder now explicitly preserves the selected
interpreter and checks exact build versions. Runtime bytes were unchanged;
the two final pinned wheels match byte-for-byte. An initial harness used
the wrong SDK list result property; that was corrected without altering
candidate code. Native PG execution is Linux-qualified only; no Windows,
macOS, dense execution, commercial OAuth, remote TLS/proxy or deployment
qualification is claimed.
