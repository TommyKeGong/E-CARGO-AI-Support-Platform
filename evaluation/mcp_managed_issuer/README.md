# Managed issuer candidate: authenticated OAuth token introspection

**Default off, not installed on a real server.** This is an isolated
resource-server verifier implementing the actual official MCP Python SDK
2.4.1 `TokenVerifier.verify_token → AccessToken | None` contract.
It does not replace the authorization server or register clients, issue,
sign or refresh tokens. It does not require a custom JWT/JTI format.

Official references:
- [RFC 7662 OAuth Token Introspection](https://www.rfc-editor.org/rfc/rfc7662.html) sections 2.1–2.2 and 4: authenticate the resource, send POST with token, interpret authoritative active state.
- [RFC 6749](https://www.rfc-editor.org/rfc/rfc6749.html) section 2.3.1: form-encode client credentials before Basic authentication.
- [RFC 8707 Resource Indicators](https://www.rfc-editor.org/rfc/rfc8707.html): audience restrictions identify the intended resource.
- [RFC 9728 Protected Resource Metadata](https://www.rfc-editor.org/rfc/rfc9728.html): canonical resource and associated issuer discovery.
- [MCP OAuth authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) and [official Python SDK authorization](https://py.sdk.modelcontextprotocol.io/run/authorization/): resource token validation and SDK external authorization-server integration.

## Contract and supported profiles

| Authority capability | This candidate |
|---|---|
| HTTPS same-origin issuer and RFC 7662 authenticated endpoint, JSON response, resource credential via Basic | Implemented, mock-authority test only |
| Authoritative `active` boolean, explicit `iss`, `aud` equal to canonical resource (single exact string or singleton array), `sub`, `client_id`, `exp`, `scope`, Bearer token type | Required in this intentionally narrower profile; missing members rejected even though RFC 7662 permits optional members |
| Provider with opaque tokens | Can be supported if the required introspection contract and access-token-only policy are demonstrated |
| Provider with JWT access tokens | Can be supported through introspection under same contract; direct RS256 verification remains separate |
| Provider-specific audience alias, multiple audiences, alternate origin, omitted issuer/subject/client, signed JWT introspection response (RFC 9701), mTLS/private_key_jwt, token exchange/refresh token | Not supported by this candidate; separate documented validation/profile required |
| Unknown provider or real host login | Not verified; do not enable |

Configure the exact authority issuer, endpoint, canonical HTTPS MCP resource,
and an explicit accepted client list with operator-held resource credentials.
This does not automatically discover or register a client. Do not send a
commercial host's token to an unreviewed introspection authority. Intentional
enablement is required; no credentials loaded from user environment by this module.
Authority must confirm the presented credential is an active **access token**,
not a refresh token or ID token; the hint alone is not a guarantee. The authority
must provide trustworthy subject and client identity, access-token lifetime,
required scope, and RFC 8707 resource binding. A claim with a provider-specific
audience alias cannot simply be rewritten to the resource URL.

The operator reader lookup uses exact issuer + subject + approved recipient
client, not external roles or anonymous identity strings; remove a local mapping
to revoke local reader access. In a real deployment use the existing recipient-
bound ACL for every catalog/search/fetch/receipt operation, mapping the actual
approved reader + client + resource. Do not use a common principal that gives
multiple hosts the same rights. This candidate does not wire or replace the
production ACL. No authorization response or bearer credential is cached.
Fresh introspection and lookup are performed on each SDK verification; no
positive reuse when the authority is unavailable. With a real provider, revocation
semantics depend on its authoritative response being current, replication and
expiry; previously delivered text and already in-flight work cannot be recalled.
Operational logging must keep SDK and HTTP wire/body tracing and diagnostic
headers off; this module outputs no request body, raw token, response or secret.
Authority/provider logs and external proxy logs need separate review.

The module uses the installed maintained HTTP client SDK dependency httpx2
2.18.2 with fixed POST endpoint, verified TLS default, no environment proxy,
no redirects, no cache, bounded response/time, strict JSON duplicate-member
rejection. Test fixture swaps transport for MockTransport without real network
traffic. No live IdP/key/config was inspected. The module is not yet exposed
via application configuration.

## Reproduction

```sh
PYTHONPATH=backend python -m unittest discover -s backend/tests_mcp -p test_issuer_introspection.py -v
```

4 unit methods passed, covering inactive/revoked, removed local grant,
missing and wrong authoritative fields, valid singleton audience, 401/429/500/
302, malformed/duplicate/oversize response, and actual official SDK protected
ASGI (RFC9728 discovery, 401 anonymous, search/fetch allowed exact fixture,
hidden row refused, subsequent revocation 401). The ASGI test uses an explicitly
mapped single reader/client and invented records. It proves a candidate protocol
contract, not native HTTPS transport, real authorization flow, live host login,
provider-specific compatibility or readiness.
