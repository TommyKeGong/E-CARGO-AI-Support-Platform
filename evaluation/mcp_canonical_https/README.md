# N2: canonical HTTPS integration candidate (private fixture only)

Actual F1 candidate runtime, its readiness/registry/reader preflight, SDK auth
middleware, scoped native PostgreSQL, BM25, evidence grants and authenticated
HTML receipt. No MemoryRepository substitute. Two previously released CC BY
prose spans from E2 revalidated against pinned PDF, physical page, normalized
offset and excerpt hash. No source text, certificates, tokens or credentials
retained in the repository.

## Protocol and transport

The official [MCP Authorization specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
binds the requested resource identifier to its canonical URI and uses OAuth
protected-resource metadata (RFC 9728). The official
[Python SDK authorization guide](https://py.sdk.modelcontextprotocol.io/run/authorization/)
identifies resource_server_url as the resource endpoint used for discovery;
its verifier must establish the intended token audience. This fixture does
not perform authorization-code login or qualify a real identity provider.

The existing CLI and settings reader default to strict HTTP loopback unchanged.
An explicit internal transport_profile="local_https" keyword accepts only the
exact https://127.0.0.1:<port>/mcp form and HTTPS issuer. It opens no listeners
and is not a new public CLI/config deployment mode. F1's configured issuer,
resource, public verification key set, reader role and registry remain
authoritative; forwarding metadata does not determine resource or identity.

The sandbox denied Unix-socket creation (EPERM); N2 instead uses two loopback
TLS listeners, an outer temporary server CA and separate upstream CA with one
server and one client certificate, requiring mutual TLS. Proxy verifies peer
name and certificate, supplies dedicated client identity, and adds an
in-memory marker verified by the F1 app wrapper. The inner listener is TLS,
never plaintext. Both sockets are bound to 127.0.0.1 only. TLS keys and registry
live in disposable operator-owned 0700 directory; private keys 0600. No global
trust changes. The TLS front and inner TLS peer have separate trust roots.

Strict proxy accepts known paths/methods only, validates fixed canonical Host
and optional Origin, uses fixed upstream URI rather than caller input, discards
untrusted forwarding metadata, refuses repeated security-sensitive fields and
redirects, and bounds body/response sizes. Auth challenges and receipt CSP,
referrer and cache controls preserved. Transport error returns 503/no-store.
This intentionally small bounded JSON/metadata prototype uses maintained Uvicorn,
Starlette and HTTPX2; it is not a production reverse proxy, does not support
persistent streaming/SSE and does not establish public DNS, TLS renewal automation,
multi-instance correctness or full network policy.

## Reproduce
From repo in installed pinned MCP/PG dependencies; no external DSN, credentials,
real host or IdP accepted:
```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python \
 evaluation/mcp_canonical_https/run.py --fixture-dir ../e2-frozen \
 --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_canonical_https/new-run.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python \
 evaluation/mcp_canonical_https/rotation.py --fixture-dir ../e2-frozen \
 --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_canonical_https/new-rotation.json
```

## Verified acceptance
* observed.json and replay.json: 37 matching forwarded/accepted upstream requests
  each, byte-identical sanitized receipts. TLS 1.3; normal trust rejects outer CA;
  upstream denies ordinary client lacking certificate. Exact readiness200,
  protected metadata200, canonical resource, issuer and read scope; challenge401
  points to HTTPS metadata, no redirect. Expired credential401, other audience401,
  missing read scope403. Existing HTTP config unchanged; invalid/nonlocal/ambiguous
  HTTPS resource configuration rejected. Replay requires HTTPS issuer and refuses
  ambiguous repeated security-sensitive headers at front.
* Real Python SDK 2.4.1: legacy 2025-11-25 and discover 2026-07-28 each 5 search/fetch
  calls with exact excerpt and protected HTML receipt; other reader's denied ID
  indistinguishable from unavailable ID. Second reader 3 calls; after PG grant
  withdrawal active SDK fetch denied and receipt404. Registry token retirement401;
  malformed registry readiness503, valid registry restores readiness.
* rotation-observed.json: new front and upstream private CA/client/server certs,
  planned clean restart same canonical endpoint; both epochs new official legacy
  SDK search/fetch exact, 9 verified proxied requests each. New root accepted;
  old front-root-only fresh connection, retired old upstream client certificate
  and missing client certificate refused. During each backend downtime gateway503
  with no-store; registry damage/recovery twice. **Clients closed before restart**;
  continuity of already active/in-flight TLS or SDK sessions not measured.
* Existing candidate runtime and synthetic SDK wire regressions: 11 tests passed.
No vectors, models, external AI, production access or real OAuth login. Temporary
keys, listeners and native PG removed. Not production qualification, not a
deployment, and not evidence of actual commercial-host behavior.
