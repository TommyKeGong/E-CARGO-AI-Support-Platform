# Remote MCP: operator readiness and decision gates (December 30, 2026)

This is a public-discovery acceptance check for the independently approved
**fictional-only** remote test, not a server, an OAuth client, an account
registration tool, or a public deployment. The existing Research Copilot
site and the user's verified local STDIO flow remain unchanged.

**December 30 later update:** the reconciled bounded remote runtime is now packaged, and an actual installed official OAuth SDK + synthetic TLS issuer + native SQL end-to-end lifecycle has passed. See [M19 integration](../evaluation/mcp_remote_runtime/OAUTH_INSTALLED_REPORT.md) and [actual connection checklist](mcp-actual-connection-checklist.zh.md). The original public-probe guidance below remains valid; the earlier implementation gap details are retained as historical observations, not current blocks. Real issuer, eligible account, public route and source permissions remain unverified.

## First decide which host can actually create a connection

The current plan-specific [OpenAI Help Center article](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
lists custom MCP creation for Business and Enterprise/Edu on web. In Business
it is an owner/admin operation; Enterprise/Edu can delegate creation via
workspace permissions. The article does not establish private custom-server
creation entitlement for a personal Plus account; an eligible separate
workspace, account rollout or other authorized capability must be checked.
The general [custom MCP guide](https://developers.openai.com/api/docs/guides/custom-mcp-server)
also describes personal plugin listings and account policy restrictions, so
do not infer a categorical account-specific denial or permission from the
general documentation. No current account UI or organization entitlement
was verified in this test. The creation UI is web-only.

**Next human checkpoint:** in the intended ChatGPT web account/workspace,
open Plugins and check whether the plus menu actually has Add custom MCP
server and allows creation (do not submit or create anything yet). If absent,
use the already verified local Codex route or an independently authorized
eligible workspace rather than paying for an upgrade or preparing an
unusable public endpoint. Provider/model API usage is a separate billing
decision. A published reviewed plugin is a later distribution route, not
a way around private creation restrictions: availability of listed
plugins depends on account policies, surface and plan
([OpenAI Apps documentation](https://help.openai.com/en/articles/11487775-connectors-in-chatgpt)).

For a private proof, [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
is another candidate only if the user has the relevant Platform
organization/ChatGPT workspace permissions. Tunnel management requires
Read + Manage; running/selecting it requires Read + Use, an associated
workspace and runtime API key. It is a transport path, not a substitute
for MCP-side authorization. A public plugin submission needs a stable
publicly reachable HTTPS endpoint, so a private tunnel alone is not
the distribution path. We have not checked entitlement, created or
requested a tunnel or a key.

## Historical candidate mismatch (before remote package M17/M18/M19)

- The older F1 executable configuration permits local loopback HTTP, not
  a public audience. The managed recipient-bound HTTPS runner is
  intentionally POSIX/local and pins both resource and authority to
  private loopback listeners; see [managed runner](mcp-managed-local-runtime.md).
- The earlier [canonical HTTPS experiment](../evaluation/mcp_canonical_https/README.md)
  verified a private mTLS proxy path, not deployable public canonical
  configuration or a real authorization server. Its proxy is bounded
  experimental transport, not a mature production streaming ingress.
- Read-only check on Windows: proposed mcp.kegong.dev A record did not resolve
  in the observed query. cloudflared 2026.10.7 exists and a process was
  running, but ownership/routing to the proposed host is not established;
  OpenAI tunnel-client was not found on PATH. Do not repoint the existing
  Research Copilot tunnel or reuse its browser login/API surface.
- A real remote test still needs a deliberately reviewed separate,
  canonical public resource profile with exact audience metadata, genuine
  issuer/recipient binding and read-only approved synthetic corpus. DNS
  alone cannot make the loopback-only runner externally deployable.

## Public discovery preflight for a later authorized HTTPS test

The previously released [static audit](../evaluation/mcp_remote_pilot_audit/README.md)
checks copied public fields offline. The new script checks the live public
HTTP contract when an operator has independently reviewed the fictional
test endpoints and explicitly chooses to run it.

Create a small local JSON file with exactly the structure below. The
illustrative issuer domain is deliberately invalid and must be replaced
only by the independently approved real test issuer and matching discovery
URL. The public resource host is limited to the originally discussed
mcp.kegong.dev/mcp; no automatic domain discovery. No credentials,
client secrets, client IDs, bearer tokens, cookies, certificate private
keys, real evidence or authorization header belong in this file.

    {
      "profile": "remote-pilot-public-discovery-v1",
      "fictional_only": true,
      "resource": "https://mcp.kegong.dev/mcp",
      "resource_metadata_url": "https://mcp.kegong.dev/.well-known/oauth-protected-resource/mcp",
      "issuer": "https://issuer.example.invalid/tenant",
      "issuer_metadata_url": "https://issuer.example.invalid/.well-known/oauth-authorization-server/tenant",
      "registration_mode": "cimd",
      "token_auth_method": "none"
    }

From the source checkout (standard Python 3.12, no SDK model required):

    python -B scripts/probe_mcp_remote_readiness.py --config /absolute/operator/public-fictional-profile.json --probe-approved-fictional-remote

The command deliberately refuses placeholders, alternative resource hosts,
query strings, URL credentials, unexpected fields, unsafe/private DNS
addresses, and ambiguous redirects. It connects only to explicit URLs,
requires system-trusted TLS and exact host verification, pins the DNS result
to the socket, and makes no proxy, redirect, credential, token or registration
request. At most three HTTP attempts after valid configuration:

1. Anonymous MCP POST (valid initialization envelope): require 401 with an
   exact Bearer protected-resource metadata URL and evidence read scope,
   not a browser redirect/HTML login or anonymously exposed tools.
2. GET the pinned protected-resource metadata: matching canonical resource,
   single approved issuer and evidence read scope.
3. GET the explicitly selected issuer discovery endpoint: exact issuer,
   same-authority authorization/token/introspection endpoints, S256, code
   flow, selected client mode and read scope. The script never calls those
   endpoints or follows values from response headers. It reports advertised
   issuer identification and refresh capability separately.

The narrower single issuer, exact same-origin endpoints, explicit
introspection and challenge/scope rules are E-CARGO's reviewed private
pilot profile; they are **not** universal OAuth requirements. The public
docs support [resource metadata discovery](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/authorization-server-discovery)
and path-sensitive OAuth/OIDC metadata. The operator selects one of the
valid issuer metadata forms; script does not probe fallback URLs.
Official [MCP Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)
and [OpenAI authentication](https://developers.openai.com/plugins/build/auth)
describe HTTP MCP and the protected-resource/issuer binding, PKCE and
supported client registration options. CIMD supports none/private_key_jwt;
DCR requires explicit registration metadata; provided client setup is
an independent human step. The script does not validate actual client
registration or possession of keys. It reports advertised RFC 9207
issuer identification; the actual callback must return the matching
issuer in success and failure. Use the exact redirect URI the host shows
rather than guessing a stable vs per-connection callback. Refresh
capability advertisement is not proof of refresh issuance.

## What a pass means

Only public discovery is ready, not actual connectivity. The redacted report
contains enums/counts/booleans, not raw response bodies, headers or config
values. Socket timeout is 5 s per operation; DNS duration depends on the
OS. No sign-in, published plugin, token, scope enforcement, grant
authorization, SSE delivery, issuer registration, actual host tool call,
copyright rights or academic accuracy is inferred.

After public preflight and operator approvals, run the existing static audit
with independently copied public fields, use the host's actual consent,
verify token audience/issuer/client/subject/type/expiry and current
recipient-bound grants in a separate reader, and execute one fictional
search/fetch/receipt/no-hit/withdrawal acceptance. Keep all real papers
unavailable unless independently approved for that specific recipient.

## Observed diagnostic regression

Windows Python 3.12.16, existing cryptography runtime. 11 new tests passed:
19 diagnostic invocations and 34 actual ephemeral TLS HTTP request
receipts, plus 4 actual CLI rejection/opt-in controls. The TLS fixture
uses temporary CA and certificate-host checking, no TLS bypass. Wrong
trust/hostname fail before HTTP; redirects and unexpected discovery stop
without outbound requests. Malformed/oversize/duplicate JSON, incorrect
challenge/resource/issuer, missing S256, CIMD/DCR mismatch, unsafe DNS
and extra config fields fail. Previous six static tests also passed.
No actual remote HTTPS diagnostic run: no issuer/host entitlement or
reachable independent DNS confirmed.
