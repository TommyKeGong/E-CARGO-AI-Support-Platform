# MRRuntime1: explicit managed-issuer recipient HTTPS loopback launch

This is an independent **source** candidate, not the existing website, not a
commercial host, not an OAuth issuer, not a public URL or a new release of
the old installed wheel. It uses the previously separate components together:
official SDK protected HTTP, RFC7662 introspection via actual verified local
TLS, fresh operator subject/client mapping, and actual PostgreSQL recipient
authorization. The existing JWT-registry CLI and local stdio are unchanged.
See [operator configuration](../../docs/mcp-managed-local-runtime.md).

## Actual isolated short verification

Configuration: seven unittest methods passed. Explicit enable is required;
the candidate refuses missing and unexpected fields (including a principal-only
profile, arbitrary bind, old website DB name, model/rank mode, embedded secret,
external issuer, insecure scheme, mismatched or shared issuer ports), traversal,
symlinks, nonregular files, writable directory or private-key permissions,
duplicate JSON and conflicting/unknown-reader mappings. A valid empty map
removes access. The config-only CLI ran without a DB, secret, listener or model.
Old DSN environment is not used. Explicit TLS trust cannot disable hostname
or CA verification. These tests are generated fixture inputs, not checks of
the user's real configuration.

**Actual native integration:** New, separate local PostgreSQL 16.16/pgvector
0.8.7 cluster on loopback, fixture-native role and DB names, exact source
candidate CLI. Reused only a relocated copy of approved static PG installation
software, not the previous SOAK2 cluster, scratch, keys or receipt. Its postgres
and vector library SHA256 and relocated `pg_config` paths were checked; SQL
verified PostgreSQL16.16 and extension0.8.7. Official upstream build provenance
is the approved release SHA
`9d5cd8633043b75740d5d59749c6b7365e6aeb53c47098b1a5e80bb18f87881a`
and pgvector0.8.7 commit `f37c13f68b57d2c3472b2214fbcff699d6d34876`,
private build options `--without-readline --without-icu --with-openssl`.
No original fixture data was inspected or used.

The actual **source CLI** first refused the fixture reader with UPDATE
privilege on papers. After restoring the independent reader to read-only,
it was launched twice (wrong pinned test issuer CA, then correct CA), not
a long soak and not a retry of either prior soak. Both ran the actual
loopback TLS endpoint. The independent mock authority is a real HTTPS
server with a fixture POST endpoint, not MockTransport. Ephemeral certificates,
opaque fictional access tokens and resource verifier credentials are generated
only in the test's new private directory/memory. No issuer credential or
source text survives in the result. A wrong pinned issuer CA yielded 401
with no received HTTP POST at the authority; the correct CA enabled genuine
authenticated POSTs. Anonymous access was 401 and the RFC9728 public metadata
advertised the exact local resource and issuer. The later source descriptor
advertises the actually enforced OAuth read scope.

[observed.json](observed.json) SHA
`62751d0c90de92b61932b59f65e0b1bdca73c129f3e76f50e3fbbbc81ececdc4`
is the actual exit-zero metadata:

- 45 real authenticated Basic introspection HTTPS POSTs, all authenticated;
- 20 actual SDK search/fetch calls and 10 private authenticated HTML receipt
  requests; 8 raw control/discovery/health requests in the normal profile,
  plus the separate wrong-CA request and rejected startup;
- 17 named checks, including exact excerpt and edition, separate client/reader
  denial, another receiving client retaining permission, same initialized SDK
  personal-grant removal and recipient-binding removal, fresh reader-map
  withdrawal, inactive/wrong-audience/wrong-scope authority responses, malformed
  map readiness503 and recovery;
- both source CLI processes and mock authority stopped without forced
  termination; native private cluster stopped, scratch empty and generated
  fixture directory removed. No external host/LLM/public listener.

Authentication is tested with locally supplied fictional access tokens, not
real authorization-code consent, commercial host login, real issuer response
compatibility, account eligibility, live source rights or public deployment.
The test uses current source, not the older 73cf201 installed operator wheel.
It is not load benchmarking, independent expert QA or long-run reliability.

## Reproduce in a separately approved disposable environment

Requires POSIX Python3.12 and the exact [observed dependency freeze](dependency-freeze-linux-py312.txt);
no production environment variables, model packages, Docker or existing DB.
Install binary dependencies in a new isolated venv from the official source
after review. The cloud check used an already approved official installation
software copy with exact hashes recorded in the runner and relocated path
checks. Provide an empty owner-controlled scratch, a new output filename and
that approved native software only:

```sh
PYTHONPATH=backend python -B evaluation/mcp_managed_runtime/test_config.py
PYTHONPATH=backend python -B evaluation/mcp_managed_runtime/run.py --pg-bin /private/verified-postgresql/bin --scratch /private/new-empty-scratch --out /private/new-managed-result.json
```

The runner does not accept a preexisting DSN, key, corpus, or live endpoint.
The new capability does not establish a valid real provider profile. Do not
substitute a public host, actual tenant credentials, original data directory,
or commercial MCP connector.

## PostgreSQL 16.15 / pgvector 0.8.7 source recheck

The bookworm profile verifies the PostgreSQL server and vector module hashes
and checks the running SQL server and extension versions. This is the version
pair documented for the project's local stack. Confirm the pilot's deployment
image before using this as its database version gate.

Two fresh managed-local runs produced the same
[bookworm receipt](bookworm-observed.json).

From the repository root in PowerShell:

```powershell
$src = (Get-Location).Path
docker build -f evaluation/mcp_managed_runtime/Dockerfile.recheck -t ecargo-mcp-handoff-test:20261224 evaluation/mcp_managed_runtime
docker run --rm --network none --mount "type=bind,source=$src,target=/repo,readonly" ecargo-mcp-handoff-test:20261224 sh -ec 'scratch=$(mktemp -d); python evaluation/mcp_managed_runtime/run.py --postgres-profile pgvector-bookworm --pg-bin /usr/lib/postgresql/16/bin --scratch "$scratch" --out /tmp/managed-recheck.json; cat /tmp/managed-recheck.json; rmdir "$scratch"'
```

Build-time network access retrieves dependencies. Test containers have
loopback only, no published ports or external database mount. Each invocation
starts a new isolated PostgreSQL cluster inside the container. This command
exercises the managed-local source entrypoint with fictional evidence and
simulated introspection. The remote two-ID allowlist, actual IdP, public
gateway and hosted clients require their own verification.

## Independent installed-entrypoint verification

The new [e407699 operator wheel](../../packaging/mcp_server/MRRuntime1.md) was independently installed in a clean pinned Linux venv and exercised through the new actual console (not a source package import) from an empty cwd. All 17 named controls and actual TLS/PG/SDK counts matched, with exact installed version/source manifest. Logs and [wheel-observed.json](wheel-observed.json) are separate from the original source CLI receipt. The launcher/cwd and expected software version hooks in the test runner are solely for selecting the independently installed console during that probe; the actual managed runtime is not changed. This is a distinct short entrypoint qualification, not a SOAK3 or real host.
