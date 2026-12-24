# F2a — Independent MCP host compatibility, not hosted AI integration

**Development checkpoint: 2026-12-24.** The research service supplies retrievable
evidence. The user's own AI performs conversation, reasoning, citation synthesis,
and final answer generation. It is consequently possible to design a service
that does not require users to enter an OpenAI/Gemini model API key into E-CARGO.
Users may still need a subscription, account or API credits with their chosen
AI host, and separate authorization to access E-CARGO's approved corpus. The
server retains retrieval costs (database, local embedding inference, and
operations). No end-to-end commercial AI client has been connected.

## Measured on the same protected protocol adapter

A new independent test uses Node.js v24.24.0 and the official TypeScript SDK
against the repository's Python MCP SDK 2.4.1. Each run starts a disposable
loopback protected resource (same `protected_app`, `make_server`, and
`EvidenceService` adapters, in-memory **invented** corpus). It issues a short-lived
fixture token using an ephemeral in-process signer; no real identity provider,
signing credential, account, existing DB, local files from research corpus, or
model call. The SDK must perform its own normal discovery/handshake and tool calls.

| Independent official client package | Offered → actual negotiated revision | Observed lifecycle | Tool calls |
|---|---|---|---:|
| `@modelcontextprotocol/sdk@1.17.4` (legacy alias) | 2025-06-18 → 2025-06-18 | initialize, initialized | 5 |
| `@modelcontextprotocol/sdk@1.32.3` | 2025-11-25 → 2025-11-25 | initialize, initialized | 5 |
| `@modelcontextprotocol/client@2.6.0` (auto) | 2026-07-28 → 2026-07-28 | server/discover, no initialize | 5 |

All three verified the expected protocol version on subsequent request headers.
The modern protocol uses per-request capability/version metadata, unlike the
legacy initialize-based negotiation. See the official [2026-07-28 versioning
guide](https://modelcontextprotocol.io/docs/2026-07-28/learn/versioning), [TypeScript
protocol versions](https://ts.sdk.modelcontextprotocol.io/v2/protocol-versions),
and [Python v2 release guide](https://py.sdk.modelcontextprotocol.io/whats-new/).

All 15 authenticated calls passed. For every SDK:

- Only `search(query)` and `fetch(id)` were advertised. Read-only annotations,
  argument types, and output schemas were present.
- Search, fetch, and the empty-result control each returned both matching
  `structuredContent` and a JSON text content block. The retrieved item had
  the exact expected id, title, URL, passage, page/locator, attribution and
  license fields. The synthetic URL intentionally cannot be opened; the
  test proves payload fidelity, not UI hyperlink rendering or real sources.
- An unavailable explicit DOI returned zero results; no answer was generated.
  Cross-principal and unknown ID produced indistinguishable tool errors.
- Anonymous request got HTTP 401 with no browser redirect, resource metadata
  got 200; verified short-lived bearer enabled authorized calls. No external AI,
  actual authorization-code flow, commercial client or paid credential was used.

The [official tool result specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
recommends dual structured/text JSON results for compatibility. [OpenAI's
search/fetch guidance](https://developers.openai.com/api/docs/mcp) requires these
shapes for supported research and company-knowledge experiences. The test checks
these data shapes; it does not establish eligibility or a functioning plugin
inside ChatGPT. This historical F2 fixture reported an empty software-version
string. The later [version-stamped 73cf201 wheels](../evaluation/mcp_version_stamp/README.md)
report their verified installed distribution version; their separate acceptance
tests do not retroactively change these earlier wire receipts.

Full receipts: [legacy](../evaluation/mcp_host_compat/observed-legacy.json),
[v1](../evaluation/mcp_host_compat/observed-v1.json),
[v2](../evaluation/mcp_host_compat/observed-v2.json). See [reproduction](../evaluation/mcp_host_compat/README.md).

## Separate official native Inspector acceptance

The [actual MCP Inspector CLI 2.20.0](../evaluation/mcp_inspector_cli/README.md)
also exercised local stdio on a fictional pack in its legacy and modern modes.
Ten process invocations verified tool discovery, exact search/fetch, no hit and
withdrawal, including a deliberate tool error on a withdrawn ID. These CLI results
did not expose a numeric negotiated revision. No GUI, public listener, production
IdP, hosted AI or generated answer was involved.

## Host configuration possibilities (official documentation, not tested)

| Host/surface | Documented transport options | Authentication / access consequence | E-CARGO status |
|---|---|---|---|
| ChatGPT web / research / company knowledge | Remote SSE/streaming HTTP or Secure MCP Tunnel for supported private tests. No direct reading of local CLI config. | Custom plugin setup depends on permissions and account/workspace. OAuth may use registered credentials, CIMD or DCR when supported. Mixed auth allows unauthenticated tool discovery, but our current resource requires auth for all tool RPCs. | Data shape passed; actual ChatGPT login, feature eligibility, tool discovery behavior, host invocation and final citations untested. |
| Codex CLI / IDE / ChatGPT desktop MCP setup | Local stdio and Streamable HTTP; supported configurations use an URL or a local launch command. | OAuth or an authorized bearer credential; configured scopes and permissions determine access. Local process may reach localhost; environment/network matters. | No actual Codex integration performed. Separate HTTP and single-principal local stdio candidates exist; neither was registered in a real Codex host. |
| Claude custom remote connector (including desktop using a web connector) | Remote MCP over standard HTTPS/443; Anthropic cloud connects, not the user's localhost. A private-network route may need the documented organization tunnel. | Per-user OAuth; registration choices include CIMD, DCR, or registered client. Fixed shared credentials do not give per-user isolation. | No actual Claude connector installed or tested. A loopback address alone cannot support this flow. |
| Claude Code and VS Code Copilot | Local stdio or supported network HTTP endpoints; these are separate from web-hosted connectors. | Client-specific OAuth / explicit credentials, local host networking and workplace policy. | No actual Claude Code / Copilot login. Separate native stdio and HTTP paths passed independent SDK tests, not this commercial application. |
| Custom application using official SDK | A client-owned local or remote Streamable HTTP transport. | The host owns its login, credentials and any model API expense. | Three independent Node SDKs passed the synthetic transport test. Actual own-model generation has not been tested. |

Official source links for the matrix:

- [ChatGPT custom MCP setup](https://developers.openai.com/api/docs/guides/custom-mcp-server) and [private connection testing](https://developers.openai.com/plugins/deploy/connect-chatgpt).
- [Codex/ChatGPT MCP configuration](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).
- [Claude remote connectors and networking](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp), [Claude Code MCP configuration](https://code.claude.com/docs/en/mcp).
- [VS Code MCP configuration](https://code.visualstudio.com/docs/agents/reference/mcp-configuration).
- [OpenAI Responses API MCP tools](https://developers.openai.com/api/docs/guides/tools-connectors-mcp) (own-model application example; still billed by model provider).

## Per-tool OAuth descriptor correction (source candidate)

The [MRDescriptor1 comparison](../evaluation/mcp_tool_auth_descriptor/README.md)
found and corrected a missing per-tool OAuth declaration in protected tool
descriptors, consistent with current OpenAI official guidance. Both search and
fetch now advertise the SDK's actually enforced read scope when OAuth is enabled;
stdio retains its existing descriptor. Actual SDK sessions in both protocol
generations verified the only descriptor delta and equal tool-result hashes,
while 401/403 and discovery remained unchanged. No real OAuth linking UI or
host was tested, and the older 73cf201 installed wheels are unchanged.

## Recommended next gate

Keep the protected resource, versioned evidence IDs and scoped retrieval exactly
as-is. Use an explicitly approved real issuer and a separate protected test
endpoint with stable HTTPS or appropriate private tunnel, verify per-user OAuth
registration/discovery, browser authorization with PKCE/callback, expired and
revoked credentials, then use one genuine host/account with a clearly licensed
fixture. Confirm actual citations on the host UI and no-hit behavior, as well as
retention/data-transfer conditions. Do not relax authentication just to make
host discovery appear functional, do not expose the local backend or whole
research library, and do not advertise all accounts as compatible. Current local
bearer verification is **not** the implementation of a full OAuth issuer.
