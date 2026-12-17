# OpenAI API readiness for Copilot and Advisor

**Status: design and activation checklist only.** This review branch neither
selects nor calls OpenAI. No new dependency, environment change, API key,
deployment, billing action, or runtime feature flag is included.

## Reuse the existing boundary

The backend already has [provider-neutral generation contracts](../../backend/app/llm/contracts.py),
a [server-side profile registry](../../backend/app/llm/registry.py), and a
[mock-testable Chat Completions transport](../../backend/app/llm/openai_compatible.py).
Keep that seam. Its name describes wire compatibility, not verified access to
a specific OpenAI account, model, or schema. Verify the chosen model's capabilities
when enabling it; do not hardcode a model ID or silently retry with another model.

- **Copilot:** [Literature Q&A](../../backend/app/rag/orchestrator.py) retrieves
  and selects evidence locally, builds a grounded request and validates
  returned citations. The [Research Agent](../../backend/app/rag/agent.py)
  has a distinct, bounded action protocol; the present provider chooser is
  shared, so changing the default Copilot profile can affect both modes.
  Do not use that global switch for a Literature-only pilot; route the opted-in
  task explicitly and leave Research Agent local until it passes its own gate.
- **Advisor:** the [intake engine](../../backend/app/solution_advisor/engine.py)
  sends a structured extraction request, not a RAG request. It rejects external
  providers by default. The [CLI](../../backend/app/solution_advisor/cli.py)
  offers only fixture or loopback Ollama. A later hosted Stage 1 transport
  must explicitly use the same provider contract and its own authorization,
  while keeping source verification, draft rules and candidate selection local.
  Flipping the engine guard or an environment flag alone does not authorize
  outbound payloads.

## Proposed opt-in controls

The following are design names, **not available runtime switches** in this
update. Wire them at the server-side feature entry points when implementing
the pilot, not in the browser or request bodies.

| Control | Default | Required behavior |
| --- | --- | --- |
| `RESEARCH_COPILOT_OPENAI_ENABLED` | `false` | Explicitly opts in only the reviewed Copilot task, starting with Literature Q&A if selected. |
| `SOLUTION_ADVISOR_OPENAI_ENABLED` | `false` | Separately opts in Stage 1 structured extraction, not Q scoring, tools, or a solver. |
| `OPENAI_API_KEY` | Unset | Future server-side secret injected by an approved secret store; never a client setting. |

The existing compatibility adapter currently reads `OPENAI_COMPAT_API_KEY` and
its `OPENAI_COMPAT_*` settings. A future OpenAI-specific configuration can inject
`OPENAI_API_KEY` through a narrow server-side factory. Do not duplicate the
secret or change credential handling for existing compatible endpoints. Keep
the current global external-inference/evidence-transfer policy gates and
require the appropriate **feature gate as well**. An unset flag, missing key,
unsupported capability, or denied policy must fail closed. A local model
failure must never select GPT automatically; a selected GPT request that
fails must not replay the payload on another provider.

Require a server-configured allowlist for the exact approved HTTPS API origin
and route, with no client-selected endpoint, model or redirect. Add a
network egress restriction independent of the application URL check.
Bound deadlines, input/output size and call count. Treat refusals,
incomplete/truncated or malformed results, 401/403, 429 and provider
outages as distinct safe outcomes; no automatic retry for the first pilot.
Log only non-content status and aggregate performance metrics, not keys,
questions, excerpts, tool arguments, draft values, or raw replies.

## Purpose-specific data and output contracts

| Surface | Approved pilot request | Local acceptance |
| --- | --- | --- |
| Literature Q&A | Public or synthetic question plus only separately approved minimal synthetic evidence excerpts and request-local citation aliases. No corpus, document files or embeddings. | Each citation resolves to the sent evidence set. Unsupported or partial support must not be presented as a verified answer; human review of claim-to-evidence support is a separate quality check. |
| Research Agent (later) | Separately reviewed bounded tool schema and permitted synthetic results only. Keep the first pilot local unless this gate passes. No new hosted tools or arbitrary tool execution. | Existing local argument, tool permission, step, evidence and final citation validation; a model proposal never expands tool authority. |
| Advisor Stage 1 | Frozen synthetic utterances, minimal reviewed draft context if needed, and the versioned extraction schema. No real business or research drafts, private chat history, agent rosters or datasets. | Strict schema plus exact unique source evidence, language/scope checks, missing-vs-zero, and revision-bound confirmation. Missing evidence stays unknown and calls for a clarifying question. No Q, model execution or solver readiness. |

The existing [external policy](../../backend/app/llm/policy.py) requires
component-level grants and matching digests and applies conversation/evidence
restrictions. Use an independently trusted authorizer for the exact
messages, schemas and permitted tool components; a digest or
self-declared rights label is not permission or proof of de-identification.
Do not label real content synthetic or weaken existing gates for either feature.

## Activation checklist for a future, separately authorized pilot

1. Keep both feature flags off. With fake HTTP and egress disabled, prove zero
   outbound calls on defaults, missing or revoked authorization, unapproved
   content, wrong origin and a local-model failure. Verify each flag alone cannot
   activate the other feature or change either local fallback.
2. Test synthetic valid packets plus unknown citations, unsupported claims,
   made-up source quotes, contradictory draft revisions, refusal, truncation,
   schema drift, timeout, 401/403, 429 and 5xx. Verify fixtures, request budget
   and logs contain no private data. Run each existing feature's regression suite.
3. Have the owner approve the exact synthetic requests, permitted model/project,
   endpoint, number of calls, timing and spend limits. Verify that project's data
   controls and retention. Keep the first pilot non-streaming and explicitly
   non-storing where supported, and do not treat `store: false` as a guarantee
   of zero retention. Use no hosted tools, memory or unrelated endpoints.
4. Validate the selected fixture with each task's own acceptance criteria.
   Keep both paths off if real verification is unavailable or fails. Revert
   the tested feature's config to its previous local selection if needed;
   deployment requires a separate agreement and rollback review.

Official references: [API authentication](https://developers.openai.com/api/reference/overview),
[API keys and service accounts](https://developers.openai.com/api/docs/guides/api-keys),
[Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs),
and [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data).
