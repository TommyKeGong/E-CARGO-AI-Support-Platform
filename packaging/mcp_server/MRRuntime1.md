# MRRuntime1 managed-local operator wheel (Linux POSIX)

This is an additional **operator installation snapshot**. It is not the
Windows/Linux local stdio user trial, not the earlier 73cf201 operator
wheel, not a public connector, not an OAuth issuer and not a Windows
managed-runtime qualification. No deployment or package registry upload.
The explicit opt-in local HTTPS profile still requires its separate private
POSIX directory, read-only managed database, exact recipient grants, local
authority and operator-held credentials. Read [the configuration contract](../../docs/mcp-managed-local-runtime.md).

## Reproducible build

The new `--mr-runtime1` mode freezes exactly
`e407699ef3db483ab311fa16e3da1ebb7819562d`. It adds only the reviewed
`managed_runtime.py` and `issuer_introspection.py` modules to the already
allowlisted operator reader closure, and uses the separate
`pyproject-managed-local.toml` template. Historical templates and snapshot
flags remain unchanged. No corpus, key file, credentials, test fixture,
license-restricted text, DB state, model weights, operating-system binary
or dependency wheel is packaged. Package namespace remains
`ecargo_evidence_server`; use a *new* independent venv, not the old
operator or beginner-trial environment.

```sh
# Use a private working/output directory, with explicit process-local build
# file mode to reproduce zip permissions; do not change system permissions.
umask 022
python packaging/mcp_server/build.py --repo . --out /private/new-empty-output \
  --build-python /private/pinned-build-venv/bin/python --mr-runtime1
```

Build environment Python3.12 pinned setuptools 80.9.0/wheel0.45.1. The
builder verifies exact Git blobs, authorized three import relocations,
package manifest, allowed members, entry points, and RECORD digests.
Two independent builds produced byte-identical standard wheel:

`ecargo_evidence_server-1.0.0+git.e407699ef3db-py3-none-any.whl`,
**62,276 bytes**, SHA256
`81bc2b2013c65e3a91a589cc938666d692ac25be73d666b665022ab3ae095dd2`.

The historical `--vstamp1` mode was actually rebuilt after changing the
builder: 54,110 bytes and its original exact SHA
`fa31ab5730b0edecae16a1c1e3b818652d426b10b1eee8c9b225b80f24ca3f15`
still match. The existing Windows/Linux 73cf201 **local trial ZIP** is a
different distribution and was not rebuilt or changed. See actual public
metadata [wheel-build-receipt.json](../../evaluation/mcp_managed_runtime/wheel-build-receipt.json).

## Isolated install and operator command

Install the verified wheel from a separately reviewed compatible binary
wheelhouse, or from the official Python package index for its pinned
dependencies after authorization. Never install into the live web environment.
For the actual check, a new Python3.12 venv used official PyPI binary
dependencies constrained by the [source fixture's observed freeze](../../evaluation/mcp_managed_runtime/dependency-freeze-linux-py312.txt);
pip check passed. The artifact itself is not hosted on PyPI:

```sh
python3.12 -m venv /private/new-managed-venv
/private/new-managed-venv/bin/python -m pip --isolated install \
  --index-url https://pypi.org/simple --only-binary=:all: \
  -c evaluation/mcp_managed_runtime/dependency-freeze-linux-py312.txt \
  /private/new-empty-output/ecargo_evidence_server-1.0.0+git.e407699ef3db-py3-none-any.whl
/private/new-managed-venv/bin/python -m pip check
```

This installs two explicit operator entry points. The old
`ecargo-evidence-server` retains the separate loopback JWT-registry
launcher; the new `ecargo-evidence-managed-local` starts only the explicit
managed-introspection/recipient profile. No CLI configures a live host or
automatically starts on installation.

```sh
/private/new-managed-venv/bin/ecargo-evidence-managed-local \
  --enable-managed-local --config /private/config.json --validate-config-only
```

The configuration-only command opens no service, uses no issuer secret/DB
connection and returns a metadata-only status. After operators explicitly
provision, verify and authorize the separate local authority and reader DB,
run the same command without `--validate-config-only`. It binds only the
configured 127.0.0.1 HTTPS resource port. Do not invent credentials or expose
a test authority. No external host can access this loopback profile directly.

## Actual installed qualification

The installed distribution's source-manifest and all **18** reviewed
packaged source digests were verified from an empty working directory, not
from the checkout. No source `PYTHONPATH` or model-related package was
present. Actual official SDK reported the installed software version
`1.0.0+git.e407699ef3db`. The new console ran with the same configuration
review and full independent local HTTPS authority/native recipient PG
short fixture from an unchanged empty cwd (verified on Linux, not Windows).
This was a new **installed-entrypoint** test, not a second source test or
a long soak. The separate source CLI result remains immutable.

All 17 named boundaries, 45 real local authenticated introspection POSTs,
20 actual SDK tools, 10 private HTML receipts, 8 normal raw controls,
wrong issuer CA rejection and unsafe reader startup rejection passed.
Both candidate processes, fictional authority, native PG and temporary
private fixture shut down normally. No original SOAK data, actual
commercial AI or user credentials were used. Exact installed
[wheel-observed.json](../../evaluation/mcp_managed_runtime/wheel-observed.json)
SHA `39116209388746d0901b99d100fa0cc695391b3f1b714c6735c5c2bf6bf52c39`.
The actual installed package version and source manifest SHA
`da81e71fa3be19329db04129440c0f8e238c918b08f6b9e1033cf1909a9dc0c7`
were verified, not inferred from the wheel filename.

No real authorization-code consent, commercial host, public/remote
HTTPS ingress, genuine identity provider or externally released materials
have been tested. It is ready for local controlled engineering trial,
not a new URL to paste into ChatGPT or a production launch.
