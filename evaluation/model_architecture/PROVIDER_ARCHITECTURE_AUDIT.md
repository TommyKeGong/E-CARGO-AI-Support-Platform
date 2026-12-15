# Provider Architecture Audit

**Status:** source-audited. The runtime observation in the final Known Limits bullet is a 2026-12-14 snapshot and was superseded by the 2026-12-15 Phase 2.1 local runtime integration report. No Worker deployment or remote-provider verification is implied.

## Current call graph

```mermaid
flowchart TD
    API[FastAPI ask routes] --> REG[Server ModelRegistry]
    REG --> OLL[OllamaProvider]
    REG --> OAI[OpenAICompatibleProvider]
    REG --> MOCK[MockLLMProvider]
    RAG[GroundedRAGOrchestrator] --> BUILD[Grounded request builder]
    BUILD --> CONTRACT[GenerationRequest / GenerationResult]
    CONTRACT --> OLL
    CONTRACT --> OAI
    CONTRACT --> MOCK
    OLL --> PARSE[Provider-neutral grounded parser]
    OAI --> PARSE
    PARSE --> CITE[CitationValidator]
    AGENT[BoundedResearchAgent] --> TOOLS[Fixed read-only ResearchTools]
    AGENT --> STRUCT[StructuredResearchAgentProvider]
    STRUCT --> CONTRACT
    CITE --> RESPONSE[Normalized API response + safe diagnostics]
```

The normalized contract remains synchronous, matching the existing FastAPI orchestration and avoiding an unnecessary async rewrite.

## Coupling inventory

| Source | Direct dependency | Classification | Treatment |
|---|---|---|---|
| `backend/app/rag/providers.py` — `OllamaProvider._generate_normalized` | `/api/chat`, Ollama message envelope, `format`, `think`, `done_reason`, token telemetry | Legitimately provider-specific | Isolated in the adapter; Qwen `think:false` is sent only when the selected local profile enables the reasoning control. |
| `backend/app/rag/providers.py` — `_generate_legacy_grounded`, `generate_conversation`, `_parse_response` | `/api/generate`, Ollama `response` envelope | Backward-compatibility/obsolete path | Retained for existing direct callers and tests. Shared RAG orchestration now uses normalized requests. |
| `backend/app/rag/agent.py` — `StructuredResearchAgentProvider` | Formerly had a direct `/api/chat` request and Ollama response parser | Shared logic previously coupled to Ollama | Now converts bounded Agent messages and response schema through the provider contract. The historical `OllamaResearchAgentProvider` name remains an alias for compatibility. |
| `backend/app/rag/agent.py` — `_messages`, action schema, alias map | E-CARGO tool protocol and citation provenance | Shared orchestration, not provider-specific | Kept independent of transport. Provider output is schema-checked and then validated against request-local evidence aliases. |
| `backend/app/rag/generation.py` | Grounded prompt, evidence references, strict JSON parsing | Shared application contract | Extracted from Ollama-specific prompt/schema/parser methods. Structural citations still resolve only to selected evidence. |
| `backend/app/llm/openai_compatible.py` | Chat Completions request/response, `response_format`, bearer authentication | Provider protocol-specific | Optional adapter is explicitly limited to the OpenAI-compatible Chat Completions protocol. It is not a native Responses API adapter, and compatibility with a concrete service/model is not claimed by mock tests. |
| `backend/app/llm/registry.py` | Server-side profile and capability selection | Shared configuration | No client-supplied provider, model, or URL. External profile is disabled unless both the global gate and provider allowlist permit it. |
| `backend/app/main.py` — conversation fast path | Optional `generate_conversation` convenience method | Legacy adapter-specific behavior | If the selected provider lacks that method, deterministic intent-router text remains available; it is not silently redirected to an online model. |
| `evaluation/reliability/run_eval.py` and historical evaluation scripts | Direct Ollama classes / local Qwen assumptions | Evaluation coupling | Existing scripts remain useful as local-Qwen historical runners, not provider-neutral benchmark execution. The Phase 2 experiment runner validates plans only. |
| `backend/app/embeddings/local.py` | Sentence-transformers identifier, 384-dimensional vectors, pgvector cosine | Embedding/retrieval configuration | Correctly independent from the generation provider. This task does not change embeddings, documents, or vectors. |
| `backend/app/rag/citations.py` | Persisted document/chunk/page records | Provider-neutral validation | Structural provenance validation remains server-side; semantic claim support still requires human evaluation. |

## Identified model-specific assumptions

- The current local profile reads the configured Ollama model name. The registry does not infer a context window from `qwen3` or any other model name.
- `think:false` remains confined to the Ollama transport. The OpenAI-compatible adapter does not receive this field.
- Completion reasons and token usage are normalized, but token counts are marked unavailable when the provider omits them. No tokenizer estimate is presented as exact.
- Literature Q&A uses a schema when enabled; otherwise the prompt requests JSON and the shared parser rejects malformed or out-of-request citation references.
- Research Agent requires schema-constrained output. If the selected model profile lacks that capability, the request fails with a compatibility error; it is not downgraded to Literature Q&A.
- Provider-reported use, local latency, model ID, execution location, request ID, and error category are separately represented. A provider request ID is only present when a provider returns one.
- `GenerationRequest.prompt_characters` counts serialized message content, tool-call history, tool definitions, and response schema. It is a character budget, not an exact token estimate; output tokens are capped separately and model context windows are not inferred.

## Data boundary

External inference is disabled by default. Enabling it also requires an explicit external-evidence gate, a provider allowlist, an exact HTTPS base-URL allowlist, a server-side API credential, approved persisted rights labels, and evidence/item/character limits. `unknown` is always denied. Only selected passage text and bounded prompt context are sent; unrestricted PDF or filesystem access is not part of the adapter. These controls do not establish that an external transfer is legally or contractually authorized. The owner must review the exact provider/model privacy and retention terms before enabling a real request.

## Known limits

- The online adapter has mocked transport tests only. No account, key, external provider request, or paid inference was used.
- OpenAI-compatible implementations can differ. The configured capability flags are operator assertions to review for each endpoint/model, not automatic discovery.
- Provider-reported tokens and latency are available only when returned. Request character budgets are not token counts.
- A configured context-window token value is recorded as capability metadata, but this implementation does not apply provider-specific tokenization or claim an exact input-plus-output token fit.
- No complete provider-neutral live benchmark executor is enabled. The runner currently validates reproducible manifests and resume plans without making model calls.
- At the 2026-12-14 source-audit snapshot, the running API image copied rather than bind-mounted `backend/app` and lacked `/app/app/llm`; a one-off container mounted workspace source for a bounded Qwen smoke. The subsequent 2026-12-15 [Phase 2.1 integration report](../benchmark_v1/PHASE_2_1_BENCHMARK_INTEGRATION_REPORT.md) records a refreshed local API build with `app.llm` present and `/health` HTTP 200. This did not verify the Cloudflare Worker, a remote provider, or semantic answer quality.

## Residual online-inference security gaps

The adapter's application checks are necessary but are not sufficient approval to enable a real external provider:

- The policy classifies persisted evidence rights and bounds request size, but it does not classify or redact sensitive information in the user's query or conversation history.
- The URL allowlist and redirect rejection are application-layer controls. They do not enforce a network-layer destination/IP egress policy or protect independently against a misconfigured or compromised allowed hostname.
- No provider account, contract, data-retention terms, regional processing, or endpoint-specific capability claims have been independently reviewed. Operator capability flags are configuration assertions.
- Mocked tests prove request shaping and guard behavior only; no live endpoint or deployment has been security- or privacy-validated.

Therefore, `ONLINE_INFERENCE_ENABLED=false` and `EXTERNAL_EVIDENCE_TRANSFER_ENABLED=false` must remain the default. Before enabling a real provider, require an approved policy for user-supplied data, network egress restrictions, provider/legal review, endpoint-specific capability verification, and a separately authorized live validation. This is an unresolved security readiness gap, not evidence that a remote provider has been contacted.
