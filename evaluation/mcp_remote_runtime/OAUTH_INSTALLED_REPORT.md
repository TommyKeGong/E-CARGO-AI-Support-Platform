# Installed remote MCP and official OAuth client end-to-end (December 30)

## The newly closed integration gap

The previous F3 OAuth test used an in-memory evidence repository and
JWT verifier. M17/M18 qualified actual native SQL, installed remote
resource server and direct token introspection, not an actual OAuth
client authorization flow. This milestone connects these two already
reviewed components, without altering the product resource runtime,
the pinned MRRemote1 wheel or the prior F3 source.

- Exact MRRemote1 wheel from source
  `c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f`, SHA-256
  `bfd0d4fc361a9f7284e00e1caa2c86b61f388aa193d508cc3bb55c5fe4e3ea78`.
  Fresh Linux CPython 3.12.16 virtual environment initially contained only
  pip 26.3; the previously audited hash lock and offline wheel install
  and pip dependency check passed. The installed manifest's 19 source
  files matched exact bytes and official SDK wire version.
- Actual installed console process, native PostgreSQL 16.16 and
  pgvector 0.8.7, exactly two allowlisted invented excerpts, with an
  additional independently recipient-authorized third item refused by
  the remote profile. No existing DSN or real source was used.
- Mock issuer on a separate private TLS listener uses the previous
  F3 official SDK authorization/token/revocation routes, exact
  registered public client, explicit test-only consent, signed access
  tokens and refresh rotation. The new fixture adds canonical-path
  RFC8414 metadata, RFC9207 issuer callback identification, exact
  RFC8707 token resource binding and RFC7662 introspection serving the
  existing protected resource. This is **not** a general IdP or
  production authorization server.
- A separate installed official MCP Python SDK 2.4.1 OAuth client
  process, without source imports, uses its own genuine loopback
  callback listener and S256 code challenge. Its explicitly synthetic
  user-agent follows only the reserved fictional endpoint, with consent
  as an explicit POST. Both canonical resource and issuer TLS
  hostnames are checked against fixture private CAs. Scoped process-local
  dial mappings only redirect the two reserved canonical DNS hosts to
  fixture-owned loopback ports; no DNS/host-file/trust changes or TLS
  bypass. No actual user browser/account, model or commercial host.

## Final observed results

[Final aggregate receipt](installed-oauth-observed.json), SHA-256
`0caf3d14167c92d5e15ae1afadcba21b77c168f47654c9eeaa23cba3b5b3f749`.
The final enhanced run and independent native-fixture repeat produced
byte-identical receipts. Counts are from one final run, not summed.

| Actual final observation | Result |
| --- | --- |
| Independent official client named checks | 19 passed |
| Additional actual introspection claim controls | 3 × 401 (wrong issuer, wrong audience, no required read scope) |
| SDK tool calls | 8: search + two exact fetches + refused third, before and after refresh |
| Protected receipt calls | 6: two exact + one refused third, before and after refresh |
| Actual token endpoint HTTP requests | 6 (wrong resource, wrong PKCE, successful code exchange, replay, refresh, revoked refresh) |
| Authorization code exchange / refresh rotation / revocation | 1 / 1 / 1 |
| Explicit simulated consent approvals / denial | 3 / 1 (two approvals later rejected at client callback, only one successful exchange; one additional GET without consent) |
| Actual introspection POSTs over TLS | 24 |
| Client canonical TLS connection mappings | 10 issuer / 14 resource |
| Exact installed console processes | 1, stopped normally |

The independent SDK actually discovers protected resource and path-aware
issuer metadata, receives the canonical OAuth 401 challenge, exchanges
its own S256 code and verifies callback issuer identification. Anonymous
tools, unregistered redirect, wrong requested audience/resource,
ungranted scope, missing consent, explicit denial, changed callback
path and issuer, wrong PKCE verifier, wrong token resource and replay
all refused as predeclared. There was precisely one valid code exchange;
the pending code survived the deliberately invalid attempts until the
correct SDK request. The successful token returned exact authorized
text, edition, locator, physical-page and canonical receipt URL, while
the independently ordinary-recipient-authorized third item was not
accessible. SDK refresh rotated both tokens; old access refused.
The SDK revocation then removed its stored tokens, the old access and
receipt request were denied, old refresh refused and a later token
request required authorization again.

Two development runs first passed the core lifecycle, then the final
enhanced repeat added exact authorization-code replay denial and scanned
fixture resource secret, Basic credentials, callback state/challenge and
verifier data against captured logs. No fixture credentials found in
captured logs; no token, code, private key, source, or actual environment
values are in the retained receipt. The client process, installed
console, mock issuer and private cluster all stopped and private
fixture/empty working directory cleanup passed. External services, real
issuers/accounts/models and public listeners: zero.

## Reproduce from the exact installed artifact

Use the separately verified [M18 manual installation kit](../../packaging/mcp_server/MRRemotePilotWheel1.md)
and exact runtime hash lock; use a dedicated new Linux venv and verified
native PG binaries, with a separate existing audit venv for the synthetic
fixture driver. No global configuration or existing DSN is accepted.

```sh
PYTHONPATH=backend:evaluation/mcp_managed_runtime python -B \
  evaluation/mcp_remote_runtime/oauth_installed_lifecycle.py \
  --venv /private/new-runtime-venv \
  --wheel /private/extracted/ecargo_evidence_server-1.0.0+git.c1ad0f9de026-py3-none-any.whl \
  --pg-bin /private/verified-pg/bin --scratch /private/new-empty-scratch \
  --out /private/new-oauth-observed.json
```

The SDK client probe runs via isolated Python in the dedicated installed
environment and has no source imports. The fixture test parent uses
source only to provision the disposable database and mock authority.
The packaged server code and artifact bytes are unchanged. The
[predeclared plan](OAUTH_INSTALLED_PLAN.md) lists boundaries; scoped
Ruff and format checks on both new test scripts passed.

## Actual user connection is still the separate gate

This result proves the existing protected pilot can be consumed through
a standard registered public-client OAuth authorization code/PKCE
flow, not that a specific ChatGPT or Claude account has this capability,
supports this exact client registration style, or will trust a
not-yet-created gateway/issuer. DCR and CIMD were not exercised.
The [concise actual-connection checklist](../../docs/mcp-actual-connection-checklist.zh.md)
identifies the remaining real host/account, issuer and domain choices.
Then use the prior [public discovery diagnostic](../../docs/mcp-remote-operator-readiness.md)
only on the explicitly approved protected fictional remote test and
qualify that actual host. No reason to repeat equivalent mock OAuth
tests or loosen authorization before obtaining those real choices.
