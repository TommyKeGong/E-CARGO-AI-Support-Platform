# F3b — Protected HTTPS reverse proxy / future production access plan

**Checkpoint 2026-12-24, isolated tests.** The actual E-CARGO website, existing
Windows Docker services, Cloudflare access policies, DNS, issuer accounts and
personal RAG deployment were not changed. This is not a public MCP release.

## Measured transport path

```text
Official TS SDK v2 client
  │ HTTPS (validated temporary CA, exact IP SAN)
  ▼
Temporary loopback TLS frontend
  │ HTTP (same machine; bounded proxy, fixed upstream, private fixture marker)
  ▼
Separate loopback protected_app ─ EvidenceService ─ invented passage only
```

The environment did not contain an installed mature reverse proxy
(Caddy/Nginx/Apache/HAProxy). The test therefore uses a small integration
fixture assembled from maintained Uvicorn, Starlette, and HTTPX2 libraries.
It is explicitly not intended for deployment.

The observed [sanitized receipt](../evaluation/mcp_https_proxy/observed.json)
records eight forwarded HTTP requests, each verified at the backend with the
temporary proxy identity. Test conditions/results:

- A normal HTTPS request using default system trust failed certificate
  validation; using only the designated temporary CA with hostname checks
  succeeded. The system trust store was not changed. Node used an explicitly
  scoped CA file for the test process and ordinary TLS verification.
- Protected resource metadata returned the **external HTTPS MCP URL**, expected
  issuer and exact evidence scope. Anonymous MCP request returned 401 and a
  Bearer challenge pointing to the external HTTPS metadata URL, not an
  internal HTTP host or browser-only redirect.
- A normal request to the backend without the proxy identity was refused
  (403). The backend accepted only the fixed canonical Host/Origin via
  the verified proxy; ordinary incoming forwarding headers were discarded.
  A token issued for the *internal* HTTP resource rather than the externally
  identified HTTPS audience was rejected (401).
- Actual official TypeScript `@modelcontextprotocol/client@2.6.0` executed
  discovery, tool listing, search, fetch, and empty-result control over HTTPS.
  The SDK negotiated MCP 2026-07-28, and the data result matched both structured
  content and JSON-text fallback. The certificate check was not bypassed.
- No model API, outbound AI traffic, real documents, existing DB, or actual
  IdP was used. Both temporary listeners were stopped; all certificate/key
  files were removed. The test key and bearer were never added to repository,
  logs or receipts.

See [reproduction instructions](../evaluation/mcp_https_proxy/README.md).
This uses the protected protocol adapter directly, **not** a public
configuration of the F1 candidate launcher. The current candidate launcher
intentionally permits only a loopback HTTP resource and does not yet
implement a production ingress identity binding. Do not relax that restriction
just to get an external URL.

## Production architecture recommendation (not implemented)

Use a separate, stable approved HTTPS hostname for MCP, not the existing
research chat page's HTTP API or its browser session. The resource identifier
must be byte-for-byte aligned across the client config, server's resource
policy, signed token audience, challenge/metadata, and real IdP registrations
(for example, `https://mcp.example.invalid/mcp` is an illustrative placeholder,
not an assigned hostname). Keep the PostgreSQL reader and local encoder in a
private resource service.

```text
Authorized host ─ provider-managed model
        │ OAuth access token scoped to evidence:read
        ▼
Approved TLS HTTPS endpoint / maintained reverse proxy or approved tunnel
        │ protected private ingress (prefer mutually authenticated transport
        │ or an OS-protected local socket and verified canonical origin)
        ▼
E-CARGO MCP resource ─ SQL authorization/license checks ─ approved excerpts
                                              └─ pinned CPU embedding
```

The server remains a resource server; it does not mint tokens, own a user's
model API key, or forward queries to a generation model. User account/model
charges are handled by the user's chosen host. Retrieval, availability and
operational costs remain ours.

### Decision and deployment gates

1. **Confirm scope with owner before touching infrastructure.** Decide the
   audience/organization, permitted sources and host surfaces, expected
   authentication flow, whether any actual user data may be transferred to
   that host, and whether an internal-only first stage or public routable
   protected hostname is appropriate. Select an approved real IdP and a
   separate test hostname or supported private MCP tunnel. The current service
   has no authority to change Cloudflare, DNS, existing website access, actual
   model billing or IdP registration. Never repurpose a service token or an
   existing browser login as the user's MCP credential.
2. **Separate canonical resource from listener settings.** Add a reviewed
   production-only configuration with explicit public HTTPS resource,
   independent private bind/socket, verified origin/Host and trusted ingress
   identity. Preserve the loopback-only local launcher and no-model architecture.
   Require certificate and hostname validation across relevant network hops.
   The test fixture's temporary marker and homemade proxy are not a
   production-grade inter-service trust solution; prefer a maintained gateway,
   private socket ownership/permissions, or mTLS service authentication.
3. **Preserve MCP and OAuth semantics at ingress.** Maintain exact route for
   `/mcp` and protected-resource metadata; forward method, accept/content-type,
   authorization and MCP protocol/session/routing headers needed by approved
   clients. Strip untrusted forwarding headers and do not allow clients to set
   trusted ingress identity. Apply defined Host/Origin allowlists; only derive
   external scheme/authority from reviewed proxy configuration. Keep
   `WWW-Authenticate`, HTTP status and canonical HTTPS metadata intact; avoid
   access portals that replace protocol errors with HTML redirects. Use a
   fixed upstream, body/response bounds, reasonable request timeouts,
   rate/connection limits and streaming-aware behavior for any supported
   protocol mode. Do not cache private results or log bearer tokens, raw
   queries, retrieved passages, session IDs or connection strings.
4. **Use an established proxy.** Caddy's official reverse-proxy documentation
   explains trusted-proxy and header handling; Nginx documents explicit
   upstream Host and buffering settings. Pin a reviewed supported version and
   test a restricted configuration. The test wrapper cannot substitute for
   a production configuration. If choosing a named Cloudflare tunnel, preserve
   exact resource hostname through to origin, maintain certificate checking
   for HTTPS origins, keep the origin private, verify routing from an
   authorized host, and ensure edge access policy interoperates with MCP's
   per-user OAuth instead of bypassing it. Do not expose a quick/tunnel preview
   or create a new DNS mapping without authorization.
5. **Validate real IdP lifecycle separately.** Explicitly register only
   permitted clients, use OAuth authorization code/PKCE, verify issuer,
   resource/audience and scopes, verify access-token key rotation, expiration
   and actual revocation, and maintain per-user eligibility. Depending on the
   chosen AI host, supported options may include pre-registered clients, CIMD
   or DCR; do not presume support without a real client/issuer test. No need to
   weaken auth for metadata discovery. The F1 local registry is only an
   interim test/operator credential activity mapping.
6. **Run release checks before publication.** Start with permitted synthetic
   fixtures; TLS chain and hostname verification from the actual test host,
   exact HTTPS discovery/401 challenge, valid user login, read-only tool schema,
   source URL/metadata fidelity, no-hit handling, per-user rights/revocation,
   media/protocol negotiation, and no generation-provider calls. Then use a
   small specifically approved and licensed academic corpus from an authorized
   host, with user-facing actual citations checked. Validate configuration
   and least-privilege role before requesting real user traffic.
7. **Operate and roll back.** Archive an exact artifact/config provenance
   record without secrets, retain the existing service untouched, monitor
   only aggregate operational/error/latency counters, and be able to remove
   the new test route/stop its worker/revoke test OAuth grants without changing
   the existing research site, databases or tunnel policy. Add integration
   and concurrency/streaming tests before claiming production reliability.

### Source and protocol references (official)

- [MCP authorization (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) identifies the OAuth resource server and canonical resource/audience model.
- [MCP authorization-server discovery](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/authorization-server-discovery) describes the protected-resource metadata and 401 challenge behavior.
- [Caddy reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) and [Caddy global options](https://caddyserver.com/docs/caddyfile/options) discuss trusted-proxy/forwarding configuration.
- [Nginx HTTP proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) describes upstream Host headers, proxy buffering and timeouts.
- [Cloudflare Tunnel concepts](https://developers.cloudflare.com/tunnel/concepts/) and [HTTPS-origin troubleshooting](https://developers.cloudflare.com/tunnel/troubleshooting/https-origins/) describe tunnel-private origins and validated origin certificates.
- [OpenAI private MCP connection testing](https://developers.openai.com/plugins/deploy/connect-chatgpt) and [host compatibility matrix](mcp-host-compatibility.md) distinguish private test connection from production publication.

No product-specific actual OAuth login, DNS, public proxy, CI gateway or commercial
host is certified by this checkpoint.
