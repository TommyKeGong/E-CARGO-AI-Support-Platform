# Protected MCP resource: local integration candidate

`app.evidence.protected.protected_app(service, verifier)` builds an ASGI resource server
for the existing two evidence tools. This module neither binds an address nor issues tokens.
There is **no deployed URL**, no real IdP client registration, no Cloudflare change and no
remote AI-host connection in this checkpoint. The simpler local synthetic preview remains
separate; do not expose that preview as a substitute.

## Trust contract

Use the official Python MCP SDK's `AuthSettings`, `TokenVerifier`, qualified resource URL,
request-scoped identity and protected-resource discovery. Configure all of the following:

1. Trusted canonical issuer and resource URL (HTTPS except IPv4 loopback in tests),
   pinned RSA public verification keys, and allowed OAuth client IDs. Keys are supplied
   administratively, never downloaded from a token-provided URL. Sign-in, consent, JWKS
   rotation and secure secret provisioning remain the IdP/deployment owner's responsibilities.
2. An authoritative mapping from *verified issuer plus subject* to a reader principal,
   and a fail-closed active-token callback for subject/client/token ID. In this prototype
   the callbacks must be lightweight, nonblocking local lookups. There is no cached allow
   decision. Do not derive identity from an HTTP hint or from tools' arguments.
3. A separately reviewed evidence repository that checks the resulting principal and
   individual source/export grant at search and at every fetch. A valid access token
   alone is not permission to read every paper.

The implemented verifier accepts a signed RS256 JWT access token (`typ: at+jwt`) checked
by the maintained PyJWT library against a configured key and exact issuer/audience. It
requires expiry, issue time, subject, token ID and client ID. The SDK independently checks
the resource indicator and mandatory `evidence:read` scope. Host/Origin checks use the
configured canonical origin. No bearer, credentials or user assertion are tool inputs.

No document/PDF download route is added. A public licensed publisher citation may point
directly to its publisher page. For any future nonpublic source the deployment must supply
an authorized user-openable citation target; do not invent a public URL or expose a raw
local source. A browser click on a protected resource is not equivalent to MCP-client OAuth.

## Verified vs not verified

Run from `backend/` after installing `requirements-mcp-local.txt`:

```sh
python -m unittest discover -s tests_mcp -p test_protected.py -v
```

The actual SDK/HTTP client and server communicate over an ephemeral loopback port. The
issuer is simulated: test-only signing key in process memory, **no** real token acquisition,
real identity provider or OpenAI/Claude account. Expected and observed:

| Scenario | Result |
|---|---|
| No credentials | HTTP 401 + Bearer challenge pointing to RFC 9728 metadata; no 302 |
| Protected-resource metadata | HTTP 200; exact resource, trusted issuer and read scope |
| Expired, wrong issuer/audience, unknown client or unmapped subject | HTTP 401 |
| Valid token without required scope | HTTP 403 |
| Two readers with different evidence grants | Each can fetch its own item only; hidden/unknown returns same tool error |
| Evidence grant withdrawn in an active client | Next fetch denied |
| Token deactivated by authoritative test callback | Next request HTTP 401 |
| Direct raw-source/document route | HTTP 404 |
| Bearer values in captured application logs | None observed; this does not audit future proxies |

`ECARGO_MCP_AUTH_TRACE` optionally writes a metadata-only test receipt. Tests do **not**
establish general replay prevention for bearer tokens; proper TLS and storage remain
essential. A production launch additionally needs real issuer metadata/registration,
rotation and availability policy, caller-level quotas, HTTPS, authorized corpus and
citation UX, host interoperability and owner approval.
