# Local managed issuer / recipient-bound HTTPS candidate

Status: **source CLI, tested privately on Linux**, distinct from the older
operator wheel and default JWT-registry runtime. It combines existing
recipient SQL and managed token-introspection contracts, using an independently
provisioned local authority and private reader database. Both servers
are required to be on the same machine with different explicit HTTPS
127.0.0.1 TCP ports. No external/public canonical identity is enabled by
this command. No new identity provider, login flow, Cloudflare change,
source ingestion, generative model, or user permission is created.

See [actual integration and negative checks](../evaluation/mcp_managed_runtime/README.md)
and [remote pilot requirements](mcp-remote-pilot-audit.zh.md) for the separate
real-host deployment gate.

The additional [e407699 managed operator wheel and console entrypoint](../packaging/mcp_server/MRRuntime1.md) are now independently installed/tested on Linux from an empty cwd. Use that separate wheel's POSIX operator instructions when working without a source checkout; the old cross-platform beginner trial still has its separate supported scope.

The later [managed-only bounded admission source candidate](../evaluation/mcp_managed_admission/README.md) limits concurrently held local requests before token introspection, with 503/Retry-After on temporary saturation. The actual fixed-delay 12/16-request synthetic comparison bounded authority peaks to eight; eventual outcomes matched after explicit serial retries. A separately built [09e46d7 installed operator snapshot](../packaging/mcp_server/MRAdmissionWheel1.md) has now independently reproduced the actual installed 17-boundary lifecycle and fixed burst gate; it does not overwrite the earlier e407699 wheel or the separate 73cf201 local-user trial. No production latency/load claim or external canonical endpoint follows.

## A deliberately narrow opt-in contract

- Default disabled. The CLI needs both an explicit
  `--enable-managed-local` flag and the exact profile/recipient mode below.
  Only POSIX owner-private operator directories and local files are accepted.
  Windows main application, old HTTP runtime and stdio remain separate.
- Exactly one HTTPS canonical loopback resource on the explicit /mcp port;
  a separately pinned HTTPS 127.0.0.1 issuer and same-origin introspection
  endpoint on a different port. Neither alternate hostnames nor public DNS,
  browser redirects, forwarded headers, wildcard clients, or principal-only
  fallback are accepted. The loopback authority certificate must actually
  validate for 127.0.0.1 against the operator-supplied CA. We never disable
  CA validation or IP/hostname checks.
- Exact trusted receiving clients plus a separately registered resource-server
  client ID. The authority must return the verified active access-token
  semantics required by [RFC7662 candidate contract](../evaluation/mcp_managed_issuer/README.md):
  issuer, exact single resource audience, subject, client ID, expiry, scope
  `evidence:read`, and bearer type. An access-token hint does not prove
  token type. A real issuer must be separately checked to ensure ID tokens,
  refresh tokens and unintended clients are rejected.
- Current per-subject, per-registered-client reader mapping must exist, and
  the recipient-bound SQL grant must independently authorize the precise
  versioned excerpt to that receiving client. Read mapping afresh on every
  verification; no positive bearer or access-result cache. Unknown/malformed
  mapping denies rather than assuming a principal or shared host role.
- Only an explicitly named separate PG database and read-only role;
  `mcp_managed_pilot_<suffix>` and `mcp_managed_reader_<suffix>`.
  Do not point this at the live E-CARGO database. New environment variable
  names deliberately do not reuse the old application's database or identity
  settings. Standard PostgreSQL role/lifecycle preflight, explicit
  recipient store, read-only transactions and bounded timeouts.
- BM25 only (bounded 500 candidates), no model or encoder, no read/write
  configuration tools exposed to the MCP client. Default website mode,
  ingestion, local trial and old wheel stay unchanged. The authenticated HTML
  receipt uses the same resolver and fresh SQL as MCP search/fetch.

## Example configuration schema (invented values, no usable token or key)

Create a new operator-owned POSIX directory with mode 0700 and prepare
separate operator-reviewed files inside it. Use a dedicated account and
protect the complete directory hierarchy. All the auxiliary files below
are relative simple filenames within this directory; no group/world writes,
symlinks, absolute paths, duplicate config fields, or extra configuration
fields. TLS private key must have no group/world permissions and be an
explicit PEM chain key (no interactive password prompting). The
hypothetical example is not a deployable tenant or public address.

```json
{
  "profile": "managed-issuer-local-https-v1",
  "recipient_profile": "recipient-bound-v1",
  "retrieval_mode": "bm25",
  "resource": "https://127.0.0.1:8766/mcp",
  "issuer": "https://127.0.0.1:8767/issuer",
  "introspection_endpoint": "https://127.0.0.1:8767/issuer/introspect",
  "introspection_client_id": "fictional-resource-verifier",
  "clients": ["fictional-receiving-client"],
  "reader_map": "readers.json",
  "issuer_ca": "issuer-ca.pem",
  "server_certificate": "server.pem",
  "server_private_key": "server-key.pem",
  "db_role": "mcp_managed_reader_fixture",
  "db_name": "mcp_managed_pilot_fixture"
}
```

Reader map is an **operator reviewed mapping**, not an authorization grant by
itself and not submitted by a user:

```json
{
  "bindings": [
    {"subject": "fictional-reader", "client_id": "fictional-receiving-client",
     "principal": "fictional-person"}
  ]
}
```

A subject may use multiple separately approved clients under the same person;
conflicting subject/person identities, duplicate rows and unregistered client
identities are refused. Atomically replace the map file with the newly reviewed
data; an empty array is valid deny-all. A malformed or unreadable replacement
must deny new verification. SQL recipient binding/transfer permission and
same-edition exact excerpt are additional requirements; mapping alone never
grants a document.

The operator separately provisions the new database, lifecycle/recipient tables
and SELECT-only nonowner reader role. Supply a private `ECARGO_MCP_MANAGED_DATABASE_URL`
for only this exact local database/user and
`ECARGO_MCP_MANAGED_INTROSPECTION_SECRET` for the resource-verifier Basic
credential through the service account's protected process environment.
The JSON does not accept any secret, DSN, token, signing key or gateway
configuration; the server TLS key is a filename in that protected directory.
No example credentials are generated or used by the production-like entrypoint.
Never paste real credentials into Git, shell history, user chat, or a tool
argument.

With the repository's isolated lexical SQL dependencies and no encoder:

```sh
PYTHONPATH=backend python -m app.evidence.managed_runtime \
  --enable-managed-local --config /private/candidate.json --validate-config-only
```

The config-only command checks these files, reader map and TLS configuration,
without a DB connection, introspection request, secret or listener.
It returns only `local_configuration_reviewed_not_started`. This is **not
authorization, DB readiness or actual login**.

Once the approved local authority and new private reader database are in place
and the protected process environment supplied:

```sh
PYTHONPATH=backend python -m app.evidence.managed_runtime \
  --enable-managed-local --config /private/candidate.json
```

The CLI refuses incomplete configuration before serving; errors are generic.
Its only listener is the explicitly configured 127.0.0.1 HTTPS resource port
and proxy headers are off. Token validation is handled by the existing
protected transport and real pinned authority lookup. `/healthz` reports
read-side database/map preflight, **not** a tokenless issuer health call,
user identity, source availability, answer accuracy or real host reachability.
`/.well-known/oauth-protected-resource/mcp` advertises the canonical local
resource and authority. Search/fetch and exact passage receipt require
current token and reader/recipient/edition grants. Shutdown the independent
process to roll back; withdraw the associated local mappings and operator
grants. Revocation prevents new access, not recall of text already received.

This is still an operator-only local source launcher, not an invitation to
configure a real external network. Remote HTTPS origin/private listener
integration, actual OAuth provider/authorization-code flow and trusted
receiving-client identity, actual commercial host eligibility, data transfer
approval and in-use tests are separate gates. Do not expose this local
test issuer or circumvent its TLS/permission checks to make a browser
connect. The installed 73cf201 wheel is intentionally not updated by this
source candidate.
