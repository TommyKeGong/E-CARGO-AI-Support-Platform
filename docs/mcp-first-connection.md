# First connection: what can I use now?

The service provides **evidence, not finished answers**. Your AI host searches and fetches passages; the host's own model can then explain or cite them. You do not paste a model API key into E-CARGO. Your host's account, model charges, connector availability and workspace policies still apply. Permission to use a host does not automatically give it access to any document.

[中文简版：先本机试用，还是给真实宿主开通？](mcp-pilot-decision.zh.md)

To design a future authorized evaluation, use the [three-arm no-material vs direct-material vs MCP pilot recorder](../evaluation/mcp_host_pilot_recorder/README.md). The recorder is not a connector, and fictional-run scores are not product performance.

## Test locally now

**Shortest route for a desktop tool client:** use the [installable local Python wheel](mcp-local-wheel.md), the [source-only portable kit](mcp-local-kit.md), or launch the [local stdio server](mcp-local-stdio.md) with the invented pack. To try actual paper material without a database, [reconstruct the two permitted excerpts offline](../evaluation/mcp_local_paper_trial/README.md) from the exact source files. Start with the [short Windows guide](../evaluation/mcp_local_distribution/START-HERE.zh.md) for the current versioned test package. Its exact source and wheel snapshot passed [independent clean Windows and Linux trials](../evaluation/mcp_local_distribution/README.md), without any commercial host setup. After installing the wheel, you can [type your own search and inspect one exact excerpt](../evaluation/mcp_local_evidence_try/README.md) without using a commercial AI host. The next numbered steps below are for the *separate HTTP/SQL service*. No remote hostname or login is involved in the stdio test; launching a command does not connect a commercial AI host.

1. **For a protocol-only check:** run the [fictional-data preview](mcp-local-preview.md) or [three-client compatibility fixture](mcp-host-compatibility.md). Neither is the live scholarly index. For an existing local HTTP candidate, the [optional anonymous readiness check](../evaluation/mcp_local_readiness/README.md) verifies discovery and the expected 401 challenge without signing in.
2. **For real passages:** use the [closed-loop candidate acceptance test](../evaluation/mcp_candidate_smoke/README.md) on the explicitly permitted fixed-edition papers. For a small machine use the opt-in BM25 profile; no Qwen, ONNX weights or tokenizer is needed in its serving worker. The tested CLI listens on this computer only.
3. Use an authorized client to list the two tools, search an English question and fetch a returned ID. Verify the exact text, attribution, edition and page before citing. A publisher link may point to a newer file. The optional [receipt](mcp-evidence-receipt.md) is an authenticated record of what the tool actually returned. A normal browser tab without its own authenticated session gets 401.
4. If no evidence answers the question, say so. A nonempty list can contain related material without proving a claim. For comparisons a host may call the same tools more than once, but more calls add cost; the measured single-search evaluation [failed to pack all evidence on many comparisons](../evaluation/mcp_multisource_retrieval/README.md).

For an offline check that the published scholarly evaluation numbers really recompute, see the [evidence scorecard](mcp-evidence-scorecard.md). That check is not a model or website test.

## Before inviting someone in ChatGPT or Claude

The qualified launcher explicitly restricts its canonical resource to loopback in both the ordinary HTTP and the isolated HTTPS profiles. Its token verifier also assumes preconfigured signing keys, RFC 9068 style access-token claims and a currently active local issuance record. A new real provider or external canonical host is not enabled by changing DNS alone. The remote pilot needs a separate ingress and an actually compatible token lifecycle; an existing website login does not demonstrate either.

There is **no public MCP URL to paste yet**. A remote AI host cannot connect to an operator's `127.0.0.1`. Do not expose the test issuer, copy a bearer token into a URL, publish a private PDF, or point a test command at the website's database.

| Owner decision | What a private pilot needs |
|---|---|
| Test address and owner | Choose a dedicated, operator-approved HTTPS host, canonical `/mcp` resource and rollback owner. Keep the existing website separate. |
| Who may sign in? | Choose the real identity provider, approved pilot accounts and client registration. Register the **exact redirect URI provided by the chosen host**. Use a supported OAuth flow, exact audience, and a read-only scope; don't use the fixture's simulated user. |
| What may leave the service? | Approve exact editions and excerpts, source license/permission and attribution, intended reader grants, and external-host transfer. Where permission is missing, withhold the material. |
| Which client? | Check tenant/account connector eligibility with [the official host references](mcp-host-compatibility.md). Native SDK tests are not an endorsement from or a successful login to a hosted product. |
| How will success be checked? | Sign in with an approved account, get a cited excerpt, try a cross-paper question, confirm unavailable evidence and access withdrawal, record actual tool use and claim support. Do not call a healthy endpoint proof of good answers. |

No model-provider key is needed for the evidence server's two tools. A hosted pilot **does** need a real login/consent route, proper network and data rights. Those are separate from LLM billing and separate from the current website.

For a minimal professor-facing source package and three non-formula pilot questions, see the [faculty source and approval worksheet](mcp-founder-source-pilot.md). No contact or release is implied.

A separately approved [private bibliography capability](../evaluation/mcp_available_sources/README.md) is optional on the protected server. Existing `search` and `fetch` remain the default. A bibliography card grants no permission to read or send a paper. For a first real pilot, select **one approved host** and one bounded recipient scope. Do not reuse a principal-only deployment for multiple receiving hosts. A globally registered OAuth client is not itself a per-excerpt transfer grant.

The [locally tested recipient-bound profile](../evaluation/mcp_recipient_access/README.md) can require all three permissions together: that person may read the excerpt; that exact edition and excerpt may leave the repository; and that person may send it to this particular reviewed client/recipient. It rechecks access on search, fetch, catalog and receipt reads; revocation stops future requests but cannot recall earlier copies. The feature is opt-in and the synthetic local tests do **not** authorize a real host or prove who owns one. Binding a real client or enabling an external URL still requires an operator decision.
