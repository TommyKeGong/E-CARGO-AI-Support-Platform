# Managed-local operator snapshot 09e46d7 (Linux POSIX, with bounded admission)

This is a **new installed local operator candidate**, not an update in place to the e407699 managed wheel, not the cross-platform 73cf201 fictional stdio user trial, and not a remote public MCP endpoint. The local authority, explicit private operator configuration, independent database/reader role and current exact recipient permissions are still required; no real provider or commercial client has been qualified. The original website remains unchanged. No package registry release.

## Exact reproducible build

`--mr-admission1` fixes the already source-tested 09e46d787781fd713616ff5308bc1e2f6920fdb5 snapshot. Compared with the previous managed source+wheel, only `managed_runtime.py` changes in the same 18-source closure (fixed eight-slot admission, 503 Retry-After, no authorization reuse). Prior `--mr-runtime1`, `--vstamp1` and other profiles remain untouched. New verified artifact:

`ecargo_evidence_server-1.0.0+git.09e46d787781-py3-none-any.whl`, **62,929 bytes**, SHA-256 `1b5492c197ac860b687cab496a591ffd25b0f977e10aa0375d35e5cc82990457`.

Two independent pinned setuptools80.9.0/wheel0.45.1 builds matched exactly; separate rebuild of old e407699 wheel matched its original 62,276 bytes and SHA `81bc2b2013c65e3a91a589cc938666d692ac25be73d666b665022ab3ae095dd2`. No source bodies/model/secret or native binaries included. Build metadata [wheel-build-receipt.json](../../evaluation/mcp_managed_admission/wheel-build-receipt.json).

```sh
umask 022
python packaging/mcp_server/build.py --repo . --out /private/new-empty-output \
  --build-python /private/pinned-build-venv/bin/python --mr-admission1
```

## Installation and local operator use

Use **a new Linux POSIX Python 3.12 venv**, never replace a currently running application environment. Verify wheel SHA before installing. Install pinned platform wheels from your reviewed offline wheelhouse (no network), or from official PyPI with explicit authorization:

```sh
python3.12 -m venv /private/new-managed-admission-venv
/private/new-managed-admission-venv/bin/python -m pip --isolated install \
  --index-url https://pypi.org/simple --only-binary=:all: \
  -c evaluation/mcp_managed_runtime/dependency-freeze-linux-py312.txt \
  /private/new-empty-output/ecargo_evidence_server-1.0.0+git.09e46d787781-py3-none-any.whl
/private/new-managed-admission-venv/bin/python -m pip check
```

After explicit operator approval, prepare the separate private configuration and exact source/access grants described in the [managed-local runtime contract](../../docs/mcp-managed-local-runtime.md). Run config review first (no listener, issuer request or DB connection):

```sh
/private/new-managed-admission-venv/bin/ecargo-evidence-managed-local \
  --enable-managed-local --config /private/config.json --validate-config-only
```

Only after independent source, recipient, identity-service and role preflight, run that same command without `--validate-config-only`. It binds the reviewed local TLS 127.0.0.1 resource. Neither a raw token, fixture auth server, gateway header, private source nor a public URL comes with the package. Actual external hosting should not be configured using this local-only command. To roll back a private operator test, stop that independent service and preserve the previous validated environment; do not edit the live website config. Do not use a shared signing key or permanent model key to enable a host.

## Actual installed acceptance (Linux, synthetic data only)

Full [installed qualification protocol](../../evaluation/mcp_managed_admission/INSTALL-PROTOCOL.md) passed installed-source manifest and software version `1.0.0+git.09e46d787781` in a newly created venv with official pinned binary dependencies and clean pip check. Exact source-manifest 18 members SHA `8f66231dc3ac5dd133537336df2d8d4fd54408952c591e198e1cfb88c22d368f`, no source imports or model dependencies. Empty cwd, actual new console processes and two independent local HTTPS/real native PG16.16+pgvector0.8.7 fictional authorization fixtures (one full lifecycle and one burst comparison), no existing DB, no long soak.

The [installed dependency snapshot](../../evaluation/mcp_managed_admission/wheel-installed-freeze.txt) is explicitly sanitized: the single local file-reference row was replaced with the identical installed distribution version and wheel digest; no dependency version changed. Its public SHA is `1bb749e1044afe12c7ff46ffbe54b07cb4487cde7a4cd5d200e38c9904f66352`. The original pip freeze remains in private audit storage (original SHA `2a4348a72ff6eedb4b8399caa209ca80ebdb9c1aa05a54310783f7e2cc67683f`). No runtime was rerun or receipt rewritten merely to redact that environment-local path.

Full 17-boundary installed trial: two candidate CLI launches, 45 real authenticated local introspection POSTs, 20 official SDK tool calls, 10 protected HTML receipt reads and eight normal raw controls. Wrong issuer CA correctly denied without calling authority; database reader with excessive write permissions refused startup. Actual wire reports installed version. Normal shutdown and temporary directory removal verified.

The separate installed burst trial used the exact fixed 0.40-second slow synthetic authority and 12 approved / 16 alternating request counts from the prior frozen source study. Actual authority peak = 8 in both cases (prior source baseline 12/16). First burst 8×200 + 4×503; second burst 4×200 + 4×401 + 8×503; all twelve temporary overloads retried **once, serially**, exactly matched each ordinary baseline 200/401 and descriptor fingerprint. Anonymous health/resource metadata readiness, normal exact search/fetch and fresh reader revocation vs other still-approved reader passed. The direct historical ASGI lifecycle unit, changing only the source import to the installed package, passed saturation, cancellation, exception, slot replacement, and drain recovery. Initial-burst wall times old source baseline vs new installed are 564.405/684.371 ms and 524.535/500.359 ms; this is not an end-to-end speed/load or SLA improvement (serial retry time additional but not separately timed). No cached access check, actual AI host or production load was tested. All independently created resources stopped and empty scratch/cwd verified.

Receipts: [installed qualification](../../evaluation/mcp_managed_admission/installed-qualification.json) SHA `a79891ce6a2dcbfc2ab2247f254bfa55816cbe9af8ac5255357721a0c8effb3c`; [installed admission](../../evaluation/mcp_managed_admission/installed-admission.json) SHA `9754b25cb22e3279591c6b78a77276f5f994c70ae11a89b61f81c01df6959aac`; [historical source comparison](../../evaluation/mcp_managed_admission/installed-admission-vs-source.json) SHA `45caf2386ecb8f81918df0c966bd3fc0b7576aec0c155f8ab1db2ef5ba5519ef`; [installed direct ASGI unit](../../evaluation/mcp_managed_admission/installed-asgi-unit.json) SHA `76f74607ec220cd28998a3217561ab88d6a462479d485b79d6ee37446f3b6c97`. Source/protocol and fixture harness paths are fixed in `evaluation/mcp_managed_admission/installed_probe.py`. No real provider, public HTTPS address, commercial host, external source transfer or Windows operator service qualification follows from this local acceptance; the independent Windows 73cf201 user trial remains the first path for an individual.
