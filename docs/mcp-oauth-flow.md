# F3 — protected MCP OAuth-client interoperability (synthetic, loopback only)

This checkpoint exercises the same `protected_app(EvidenceService(...), VerifiedAccessTokens(...))`
resource server used by the independent candidate. The test changes no production code. It
uses entirely synthetic, owned excerpts in the in-memory repository, not the actual corpus,
pgvector, ONNX encoder, deployed site or external model provider. It adds an **evaluation-only**
authorization server on a second ephemeral IPv4 loopback port. Do not deploy it or substitute it
for a maintained real identity provider.

## Reproduce

Observed Python 3.12.16; official MCP Python SDK 2.4.1; HTTPX2 2.18.2; PyJWT 2.15.1;
cryptography 51.0.1; Starlette 1.11.2; Uvicorn 0.58.0. The optional Linux Python 3.12 dependency
versions are captured from the installed SDK's dependency graph, not a new clean-environment
install test. Existing project environment or a separate environment may be used. From repository
root:

```sh
python -m venv .venv-oauth-test
. .venv-oauth-test/bin/activate
python -m pip install -r evaluation/mcp_oauth_flow/requirements-linux-py312.txt
PYTHONPATH=backend PYTHONDONTWRITEBYTECODE=1 python evaluation/mcp_oauth_flow/run.py \
  --approve-synthetic-fixture --out evaluation/mcp_oauth_flow/observed.json
```

The final run used the existing isolated Python 3.12 environment. After package installation,
execution needs no network outside IPv4 loopback, no external account, secret, model, corpus,
database, API key, browser launch or LLM call. Both HTTP clients ignore ambient proxy settings
and verify target origins. Both servers stop in the runner's cleanup path. All signing material,
grant state and tokens are ephemeral process memory. `--approve-synthetic-fixture` explicitly
permits the **fixture-only** browser simulation; it does not authorize or skip sign-in on any
real site. A real browser or human was not driven.

## How the actual protocol is exercised

- The official SDK `OAuthApp`, `authorize_in_browser` and Streamable HTTP client perform
  protected-resource discovery from a real 401 challenge, authorization-server metadata
  discovery, pre-registered public client authorization, S256 PKCE, state and actual loopback
  callback validation, authorization-code exchange, bearer retry, refresh and revocation.
  There is no pre-injected access token, client secret, API key, arbitrary client registration
  or client-credentials shortcut.
- The official SDK's authorization, token and revocation routes perform protocol validation.
  The issuer provider supplies an explicitly registered exact redirect URI, an invented
  resource owner, a one-time expiring consent ticket, approved scopes, in-memory grants,
  and library-generated RS256 access tokens. GET of the consent endpoint never grants
  permission. The local synthetic user agent must POST an explicit approve or deny decision;
  missing consent times out, and the callback mismatch cannot exchange a code.
- The verifier pins the ephemeral RSA public key, issuer, strict exact canonical audience,
  client ID, scope, subject, token type and issuance ID. It consults authoritative live fixture
  issuance state. The provider binds issued tokens to the validated authorization resource;
  the outgoing client hook verifies that the token/refresh request also carries the canonical
  resource indicator. The SDK's installed generic token handler does not independently
  demonstrate enforcement of arbitrary token-endpoint resource mismatch, and this test is
  **not** an issuer security certification. In a real IdP this binding must be enforced
  throughout the authorization and token lifecycle.
- The SDK's configured callback has one fixed port and issuer-specific path. Authorization
  rejects a nonregistered redirect; a normal callback path mismatch is rejected by SDK before
  token exchange. Successful PKCE exchange is library-validated, not reimplemented.
  Negative PKCE verifier testing, production IdP registration and RFC-wide conformance are
  not claimed in this fixture.
- The test checks search and fetch of the granted excerpt, denial of a different reader's
  item, JWT exact audience, rotated tokens and read after refresh. SDK revocation withdraws
  the current pair; the old access token after refresh and current access token after
  withdrawal return 401 on the next request, and withdrawn refresh returns standard
  `invalid_grant`. New authorization is required rather than silently reacquiring grants.
- The saved [observed receipt](../evaluation/mcp_oauth_flow/observed.json) contains only
  versions, counts, status codes, boolean assertions and generic failure reason labels.
  Server access logs and SDK debug-level HTTP logs are disabled. Effective process
  warning/error log messages are captured in memory, checked against fixture code/state/
  token/PKCE material, then discarded; exception payloads and HTTP bodies are not printed.
  This does not audit independent browser, reverse-proxy or real IdP logs.

## Results

| Actual local protocol case | Observed |
| --- | --- |
| Anonymous MCP request | HTTP 401 with protected-resource challenge |
| SDK discovery exact resource + issuer + S256 | Pass |
| Dynamic registration route | HTTP 404 |
| Missing explicit synthetic consent | SDK authorization timeout, no tokens |
| Explicit denial | SDK access-denied failure, no tokens |
| Callback path mismatch | SDK redirect-URI-mismatch failure, no tokens |
| Nonregistered redirect URI | HTTP 400, no redirect |
| Approved authorization-code flow | One successful exchange; bearer-backed search/fetch and ACL pass |
| Exact signed canonical audience | Pass |
| SDK refresh | One successful exchange; next read works; prior access rejected (401) |
| SDK revocation | Success; next bearer rejected (401); withdrawn refresh rejected (400) |
| SDK after withdrawal | Authorization required |
| Credential-bearing captured application records | None observed under test logging settings |
| External hosts, model calls | 0, 0 |

Two fixture approval POSTs are expected: one is for the callback mismatch negative control;
the other is the successful authorization. Exactly one code exchange, one refresh and one
revocation complete. Approval count does not equal token issuance count.

## Remaining deployment gates (not verified)

A private operator test requires separately provisioned HTTPS, the intended canonical public
MCP resource URI and approved real issuer metadata with correct audience, registration,
consent, scopes, rotation and immediate revocation behavior; a real user must be able to read
the requested evidence and authorize its transfer to the selected AI host. Keep the resource
and issuance state isolated from the live Research Copilot database. Verify TLS termination,
origin/Host handling, no bearer/codes in access logs, no upstream credential passthrough,
metadata path routing and actual https:// audience matching. Do not publish this local fixture,
its synthetic issuer, registry or unprotected preview. No proxy was built or deployed.

For an owner-approved ChatGPT or Claude private-host trial, follow the selected platform's
then-current official registration instructions, register its actual callback in the real IdP
rather than guessing, start with a separately authorized synthetic corpus, test discovery,
genuine interactive consent, tools/list, search/fetch, citation/receipt behavior and removal
of access. Confirm the host actually supports the chosen client registration method.
No assertion is made that ChatGPT or Claude can connect now; no account, real sign-in,
registered callback, platform tool invocation, public HTTPS listener, data transfer or
platform-specific configuration has been verified here.

Official protocol and implementation references consulted:
- [MCP authorization specification, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- [MCP authorization-server discovery](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/authorization-server-discovery)
- [Official Python SDK OAuth client documentation](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/client/oauth.md)
- [Official Python SDK resource-server authorization](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/run/authorization.md)
