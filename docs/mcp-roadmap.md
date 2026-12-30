# E-CARGO MCP Server: Architecture and Development Roadmap

**Decision date:** December 23, 2026.

**Status (December 24):** a [standalone protected candidate](mcp-candidate-runtime.md) serves two read-only tools against a separately provisioned PostgreSQL/pgvector database. A [pinned-excerpt receipt](mcp-evidence-receipt.md) is available to an authorized client. Real local embeddings, controlled lexical/dense/hybrid comparisons, and official TypeScript/Python interoperability have been exercised; see the [four-paper diagnostic](../evaluation/mcp_multisource_retrieval/README.md), [host matrix](mcp-host-compatibility.md), and [fixture OAuth flow](mcp-oauth-flow.md). This is not an integration with the live v15 database, a real issuer or a commercial chat host. The research results do not establish better generated answers.

The separate [local operator workflow](mcp-operator.md) can grant a new explicitly approved excerpt, revoke or retire it, and replace a version transactionally on the isolated candidate database. It is not a normal MCP tool or a production intake pipeline. For up to 2,000 eligible rows an operator may explicitly select the [bounded BM25 profile](mcp-bounded-capacity.md); the default remains 500. A [matched-budget comparison](../evaluation/mcp_decomposed_search/RESULTS.md) found no complete multi-document evidence gain from splitting queries on its small test batch.

The optional [local stdio profile](mcp-local-stdio.md) reuses the same two tools and evidence contract with a single-principal, operator-approved excerpt pack. Two Linux SDK runs each exercised 20 fictional and five permitted scholarly calls; no model, database or listener was used. It is not a web-host connector or an alternative to remote authentication.

Two local onboarding choices are available: the [standard installable wheel](mcp-local-wheel.md)
and the [portable source kit](mcp-local-kit.md). An actual [MCP Inspector CLI run](../evaluation/mcp_inspector_cli/README.md)
checked both of its stdio modes. [Explicit identifier routing](../evaluation/mcp_identifier_resolution/RESULT.md)
now passes 79/79 frozen diagnostic cases compared to the earlier in-memory 45/79.
This is a source-resolution contract result, not 100% research-question accuracy.
[Operator catalog review and rotation](../evaluation/mcp_catalog_rotation/README.md)
keeps corpus changes separate from ordinary read-only clients.

A [five-paper evidence evaluation](../evaluation/mcp_academic_scope/scoring/README.md) and
[method-masked secondary support review](../evaluation/mcp_pooled_support/README.md)
show the current limitation: on nine new answerable research questions, the
three methods each fully supported zero under the fixed evidence alternatives
and one under both reviewers' Top5 semantic judgments. No generated answers were
evaluated. A working transport is not a substitute for academic evidence quality. A [sixth, independently chosen paper](../evaluation/mcp_external_source_pairs/scoring/README.md) confirmed that discovering the right paper is not the same as finding the required evidence. The [actual local package for Windows and Linux](../evaluation/mcp_local_distribution/README.md) demonstrates the two-tool client contract, not a remote hosted model connection.

[Reviewed local export](../evaluation/mcp_pack_export/README.md) creates an
explicit single-recipient snapshot; later remote revocation cannot claw back a
copy. [Same-edition catalog continuation](../evaluation/mcp_catalog_continuation/README.md)
supports explicitly approved disjoint material without silently regranting old
excerpts. The [canonical HTTPS integration](../evaluation/mcp_canonical_https/README.md)
uses loopback, temporary trust roots and a private mutually authenticated
upstream, not a real public identity provider or a hosted AI connection.

**December 30 independent development:** [reviewed fictional own-host stdio](mcp-reviewed-fictional-host.md)
now demonstrates a separate exact generated manifest with explicit transfer
eligibility, empty initial grants, reviewed operator updates and next-tool-call
withdrawal. A real signed-in Windows Codex CLI turn used three distinct
fictional sources and a no-hit control (seven tool calls); all requested
sources and fetched text validated. No service-side generation, no real
paper transfer, no public remote host or production change. The separate
local-only PDF route remains non-transferable. Commercial web-host
authentication/connection is still a separate open gate.

**Development branch:** `feature/mcp-server`. Retain the existing website and benchmark history; defer Solution Advisor development.

## 1. Product objective

Provide a reusable scholarly evidence service for E-CARGO and Role-Based Collaboration. A user can ask a compatible AI host a natural-language research question; the host searches the indexed literature, fetches eligible evidence and generates its own cited answer. The service supplies retrieval and source provenance, not conversation generation, fine-tuning, optimization or solving.

The MCP path must make zero calls to Qwen, Gemini, OpenAI or any other platform-side generative provider, including when evidence is missing. The user's host manages its model, conversation, tool selection and associated account or charges. Connecting a service neither grants redistribution rights nor ensures that every AI account supports custom connections.

## 2. Architecture

The diagram shows the intended reuse boundary; the existing web API does **not** yet call the candidate EvidenceService.

```mermaid
flowchart LR
    Host["Compatible AI host<br/>Model and conversation"] -->|"HTTPS / Streamable HTTP"| MCP["Read-only MCP adapter<br/>search / fetch"]
    MCP --> Auth["Caller identity, authorization<br/>and exposure policy"]
    Auth --> Evidence["Shared EvidenceService<br/>retrieval and evidence selection"]
    Evidence --> Encoder["Shared local embedding encoder"]
    Evidence --> DB[("PostgreSQL / pgvector")]
    Web["Existing Research Copilot Web API"] --> Evidence
    Web --> LocalLLM["Existing Web generation path"]
```

**Validated initial boundary:** one Python codebase, an independent loopback ASGI process with strict reader credentials, and a separate approved candidate database. A shared mount is an optional future deployment, not a requirement. Reuse the database, encoder, and retrieval logic, not the generation endpoints. Use the official Python MCP SDK, pinned after compatibility testing, with a protocol-neutral internal service; a separate public REST interface is not a first-release requirement.

The observed v15 runtime has a retrieval-before-generation boundary: `hybrid_search_and_select` uses indexed text and the local encoder, but the surrounding answer orchestration may invoke a provider even on missing evidence. Merely wrapping existing ask endpoints does not accomplish the MCP goal. Runtime v15 and the reviewed source branch are separate artifacts, so reconcile relevant source and runtime behavior before extraction.

Reuse lexical and dense retrieval, exact source identifiers, bibliography filtering and evidence selection where tests support them. Apply access scope before ranking, to the normal path, dense fallback, exact-source resolution and cache keys. Enforce it again on every direct fetch. A stable opaque ID identifies the document version and evidence unit, not a transient query-selected window.

Share one encoder and database; bound concurrent work, database sessions, response sizes and timeouts. Do not load a second model for MCP. If isolation or load warrants a separate service later, use a thin gateway calling a private retrieval API rather than duplicating indexing. No production changes are part of this prototype plan.

## 3. Initial tool contracts

Use standard names and minimal schemas for intended research/data connector clients; these are host interoperability contracts, not tools mandated for all MCP servers.

| Tool | Input | Proposed response |
|---|---|---|
| `search` | `{query: string}` | `{results: [{id, title, url}]}` containing only items eligible for that caller and intended client exposure |
| `fetch` | `{id: string}` | `{id, title, text, url, metadata}` containing the authorized evidence unit and validated page/version provenance |

Return structured content and a compatible JSON-text result. The same stable ID and canonical citable URL identify an item in both tools. Include physical PDF page and verified printed-page, DOI/ISBN and version metadata when available. Do not guess missing metadata or fabricate links. Fetch serves the complete **authorized evidence item**, not unrestricted copies of source documents. Rank, excerpt, and capacity limits are server-controlled.

Tool descriptions guide the host to treat source text as untrusted evidence, cite relevant items, re-search or clarify when required, and distinguish missing evidence from a proven negative answer. Empty results are valid; no hidden provider call or sampling. No write/upload, unrestricted file access, arbitrary URLs, raw corpus debug traces or execution tools belong in the MVP.

## 4. Security, authentication and source rights

- Test privately with synthetic fixtures or an explicitly transferable corpus. Permission to index a PDF locally does not establish permission to transmit its text to an external AI host. Unknown rights fail closed. Apply a caller and exposure-specific allowlist before ranking, then recheck identity, permissions and rights on direct fetch. Restricted-source existence must not leak via counts, results, metadata or errors.
- Remote protection requires a resource-server authentication boundary with a trusted identity provider. Verify issuer, audience, expiry and scopes, resolve authorization to the actual caller and eligible documents, and enforce rate and output limits. An ASGI mount does not automatically inherit FastAPI route dependencies.
- Keep the existing browser Access boundary unchanged. For private ChatGPT tests, assess Secure MCP Tunnel if eligible. A separately authorized general remote endpoint must support MCP authentication discovery rather than redirect anonymous protocol requests to an HTML login: use the correct 401 challenge and protected-resource metadata, HTTPS, and a protected origin.
- Remote Claude requests originate from the host's infrastructure. A localhost URL or client-specific private tunnel is not a generally reachable service. Verify the actual target client, account/workspace policies, consent, and connection.
- Do not collect users' AI provider API keys for MCP; keep service credentials private. Record minimal audit metrics, not raw chat transcripts or source content. Review external-host privacy/retention terms and source rights before enabling real corpus transfer.

Existing external-inference restrictions remain intact. This plan does not authorize online inference, source redistribution or unrestricted public exposure.

## 5. Development milestones and acceptance

| Stage | Planned deliverable | Acceptance target (not yet tested) |
|---|---|---|
| A: baseline | Reconcile reviewed source/runtime, freeze retrieval baseline, define shared EvidenceService on licensed fixtures | One encoder and database, existing web retrieval preserved; scope enforced in every retrieval path |
| B: private MCP | Two read-only tools and stateless Streamable HTTP, pinned official SDK, MCP Inspector | At least 12 protocol transactions covering success, schemas, empty results, invalid IDs and errors; zero provider/sampling calls while Qwen is stopped |
| C: authorization | Caller identity, allowlist, stable item IDs, canonical citation URLs, limits, minimal logs | Two permission-distinct accounts, search and direct fetch, revoked/expired token and fallback tests; zero restricted-content, metadata or existence leakage; validate page/version links |
| D: real clients | Authorized ChatGPT and Claude connections where available; separate web regression | Each verified host completes a definition, same-source follow-up and source switch using evidence tools and valid citation links; record actual calls, claim support, latency, peak memory and zero platform-side model calls; report unsupported hosts |
| E: limited release | Connection guide, test report, known limits, disable/rollback plan | Existing web route functional, access and rights checks pass, intended audience approved. Deployment/public access are separate decisions. |

Compare the existing 29-question development retrieval diagnostic across equivalent settings where rights and test conditions allow. Otherwise use an explicitly permitted common subset and state its denominator. Freeze source-disjoint holdout cases and avoid tuning on them. Record complete-evidence recall, source/anchor coverage, evidence retention after selection, citation-link validity, claim support, latency and peak memory separately. Historical v15/Qwen diagnostics remain unchanged and are not proof of MCP performance.

## 6. Comparisons and alternatives

For the same host model and approved materials, compare no corpus, direct document provision and MCP retrieval; document actual context and platform limits. This isolates the value of the shared index more fairly than changing both the model and retrieval. Report failure to call tools or unsupported connectors.

MCP is chosen for a reusable evidence service shared by multiple compatible AI hosts. For one short comparison on a few documents, direct provision of authorized files to that AI is simpler. Keep the existing web route for visitors without a compatible connection. Add REST/OpenAPI to the same EvidenceService later if there is a concrete non-MCP client. A new hosted vector store or replacement website generation API is not required for this track.

Scientific novelty is separate: MCP connectivity does not establish an E-CARGO-specific improvement to RAG. Existing quality diagnostics and the role-based adaptive verification/recovery investigation remain in the [README](../README.md); expert-reviewed claim support and strong equal-resource baselines are still required.

## 7. Official references

- [MCP specification](https://modelcontextprotocol.io/specification/2026-07-28)
- [MCP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- [Official Python SDK: ASGI integration](https://py.sdk.modelcontextprotocol.io/run/asgi/)
- [Official Python SDK: authorization](https://py.sdk.modelcontextprotocol.io/run/authorization/)
- [OpenAI: building MCP servers for plugins and API integrations](https://developers.openai.com/api/docs/mcp)
- [OpenAI: connecting and testing MCP servers](https://developers.openai.com/plugins/deploy/connect-chatgpt)
- [Anthropic: remote MCP custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

The references describe interfaces and potential hosts; the planned E-CARGO server must prove its own compatibility and authorization through tests.
