# Remote pilot operator package MRRemote1 (December 30; native Linux)

This is the **new isolated remote-pilot source package**, from the
previously native-qualified source
`c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f`. It packages the exact
finite two-ID remote runtime, not a new server implementation, public
endpoint, issuer, model, source corpus or production release. It does
not replace the installed website, previous local authority wheel,
fictional STDIO kit, or the default SQL source profile.

## Frozen artifacts

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| ecargo_evidence_server-1.0.0+git.c1ad0f9de026-py3-none-any.whl | 66,873 | bfd0d4fc361a9f7284e00e1caa2c86b61f388aa193d508cc3bb55c5fe4e3ea78 |
| ecargo-remote-operator-kit-v1-c1ad0f9de026.zip | 77,147 | 11d9932145f4405ab491a55244cf71fc6f98b85f9e6cbf3037b7305cea835aaf |

Wheel SOURCE_MANIFEST.json SHA-256:
`552b065fa6a0355576ae191cdccaaa20356118aee6778df5168cb05b5516ffe3`.
The explicit nineteen-source-file closure extends the existing managed
wheel builder with one frozen profile and one remote runtime module;
three existing import relocations remain recorded. Both independent
standard PEP517 builds used pinned setuptools 80.9.0/wheel 0.45.1 and
were byte-identical. The previous historical `09e46d7` managed-admission
wheel was separately rebuilt with the extended builder and still
matched its original 62,929-byte SHA
`1b5492c197ac860b687cab496a591ffd25b0f977e10aa0375d35e5cc82990457`.
No current runtime source file was changed.

Kit MANIFEST.json SHA-256:
`2908deb9b30ea129a371240356ca248ff3cc017300b2130f2f1cdf7540ab4aa0`.
Two source-derived ZIP assemblies match byte-for-byte. The archive
contains ten allowlisted members plus its manifest: exact wheel,
Linux runtime-only hash lock and public package-index metadata,
build receipt, operator guide, inert fictional config and empty
reader map example, separate illustrative reader map, blank secret
environment template, and verifier. No actual private file, certificate,
credential, source excerpt, model, launcher for an automatic service,
database, log, or third-party binary archive is included. The operator
acquires runtime dependencies independently.

- [Build receipt](mr-remote1-wheel-build-receipt.json)
- [Kit receipt](mr-remote1-kit-receipt.json)
- [Operator guide](remote_kit/README.md)
- [Linux hash lock](remote-linux-py312-requirements.txt)
- [Exact public wheel inventory](remote-linux-py312-wheel-inventory.json)

## Rebuild and standalone setup

Use an explicitly reviewed working checkout and pinned build
interpreter, new empty output directories and no network at build time:

```sh
umask 022
python packaging/mcp_server/build.py --repo . --out /private/new-remote-wheel \
  --build-python /private/pinned-build-venv/bin/python --mr-remote1
python scripts/build_remote_pilot_kit.py \
  --wheel /private/new-remote-wheel/ecargo_evidence_server-1.0.0+git.c1ad0f9de026-py3-none-any.whl \
  --out /private/ecargo-remote-operator-kit-v1-c1ad0f9de026.zip
```

Verify the ZIP digest independently before extracting to a new directory.
The kit verifier requires the independent manifest digest, enforces
exact extracted filenames, sizes, contents, non-symlinks and absence of
extra files. The wrong manifest, tampered config, tampered wheel,
unexpected file and symlink controls all failed closed; exact restored
members passed. See the [verification receipt](../../evaluation/mcp_remote_runtime/kit-independence-observed.json).

Both independent new Linux x86_64 CPython 3.12.16 virtual environments
started with only pip 26.3. Hash-enforced offline install from the 32
exact public runtime wheels and the source wheel passed, including
clean pip check. The final environment uses the freshly extracted
archive's own wheel and lock; 33 installed distributions matched exactly
to the expected version map, excluding bootstrap pip.
The separately verified prior public-release PyPI metadata matched
filenames, hashes and sizes. No Qwen, torch, ONNX, tokenizer, NumPy,
OpenAI SDK, local PDF parser or website application is installed. The
optional legacy dense extra remains named in metadata but was not
selected or qualified. This is not a legal/vulnerability or general
third-party binary redistribution certification.

## Actual installed native qualification

The exact [final installed receipt](../../evaluation/mcp_remote_runtime/installed-remote-observed.json)
SHA-256 `6767511dc7f86aa24f07d933b91ecab46fcb094f55b931e15d34935a15d46e2d`
is **byte-identical** across both newly installed environments. All 19
runtime source bytes match their wheel manifest in the dedicated venv;
the source package `app` is absent from the installed process. Its
official SDK handshake advertises the exact wheel version.

The test uses actual installed `ecargo-evidence-remote-pilot` console
script, launched via a fixture-only isolated process wrapper solely to
map the canonical reserved fictional issuer:443 to a local dynamic TCP
port. It does not alter app logic, global resolver or TLS verification.
The script thus runs installed wheel code with source imports absent,
a separate native PG16.16/pgvector0.8.7 fixture, actual loopback HTTPS
resource and mock issuer, and actual MCP SDK 2.4.1. The nine direct
installed CLI checks are run as ordinary console processes, not via
the mapping wrapper.

| Final installed result | Observed |
| --- | --- |
| Named assertion checks (same frozen M17 test logic) | 84 passed |
| Actual SDK search/fetch calls | 38 |
| Protected HTML receipts | 20 |
| Raw HTTP controls | 15 |
| Actual TLS issuer HTTP POSTs | 71 (includes installed wire-version/list verification) |
| Actual resource console processes via isolated test dial wrapper | 2, stopped normally |
| Direct remote CLI calls | 9 (5 invalid configuration cases, missing enable, valid config, missing credentials, writable role) |
| Prior two console help checks | 2 |
| Ordinary recipient-authorized vs exact remote visible | 3 vs 2 |
| Wrong pinned issuer CA | Refused before issuer HTTP |
| Same-session withdrawal/version/hash/extra-tail separation | Pass |
| Fixture cleanup | PG, authority, console processes, private fixture and empty execution dir verified |

The same frozen authorization assertions cover exact evidence and
receipt agreement, third-item allowlist refusal despite valid underlying
recipient grant, wrong host/origin/issuer/audience/client/subject/scope/
expiry, wrong issuer CA, changed approved span and version, personal/
recipient/transfer revocation, invalid reader map and current token
withdrawal. This is actual installed protocol/authorization behavior,
not real host or model quality. The second run is a confirmation, not
another 84 unique tests.

## Actual installed legacy regression

The extracted and freshly installed remote wheel also ran the preserved
`ecargo-evidence-managed-local` console in independent native PG16.16/
pgvector0.8.7 and actual TLS authority fixture. The existing 17-check
lifecycle passed: 20 actual SDK calls, 10 HTML receipt requests, eight
raw controls, 45 authenticated issuer TLS posts and two actual installed
CLI starts. Both legacy consoles report their help successfully; the
managed-local installed server version was verified on the wire.
All processes, temporary fixtures and isolated cluster stopped.
[Legacy installed receipt](../../evaluation/mcp_remote_runtime/installed-legacy-observed.json)
SHA-256 `f9b8856b0df73e3cd1b77e9ac5bf0b00b743e1f1eee353cd8f679439ab4a5659`.
The [aggregate package qualification](../../evaluation/mcp_remote_runtime/package-qualification-observed.json)
records both distinct profiles without adding their overlapping checks.

## Next action remains externally gated

The kit is suitable for an isolated, manual fictional two-excerpt
operator pilot on reviewed Linux, not a self-configuring deployment.
The operator must verify the actual eligible receiving host and exact
OAuth callback/client registration, issuer discovery/token
introspection compatibility, isolated dedicated DB/recipient/source
permissions, approved gateway DNS/TLS origin routing and credential
management before an actual public pilot. Follow the included manual
config review, foreground start, canonical metadata/anonymous challenge,
authenticated evidence call, withdrawal and stop procedure.
No real host/account, issuer login, DNS/Cloudflare changes, public
listener, real papers or model calls occurred in this milestone. The
existing site and previous reviewed artifacts remain unchanged.
