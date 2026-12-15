# Phase 2 — Model-Agnostic Architecture and Scientific Evaluation Report

**Date:** 2026-12-14
**Repository:** `TommyKeGong/E-CARGO-AI-Support-Platform`
**Scope:** local implementation, isolated tests, and bounded local Qwen verification. No deployment,
commit, push, online model call, corpus mutation, or infrastructure change was performed.

**Historical snapshot note:** this 2026-12-14 report describes the state before local API integration. Its runtime statement that the persistent API did not contain `app.llm` is superseded by the 2026-12-15 [Phase 2.1 integration report](../benchmark_v1/PHASE_2_1_BENCHMARK_INTEGRATION_REPORT.md), which records the integrated API build and a healthy local `/health` response. Hosted Worker behavior and semantic answer quality remain unverified.

## Status vocabulary

- **IMPLEMENTED — UNVERIFIED:** code or a procedure exists, but the required integration or real-provider
  result has not been demonstrated.
- **VERIFIED — LOCAL:** exercised in the local workspace or an isolated local test environment. This does
  not imply deployment or hosted verification.
- **VERIFIED — INTEGRATED:** verified across the deployed service boundary. No Phase 2 change reached this
  status in this mission.
- **BLOCKED:** acceptance depends on an owner decision, human labels, provider access, or another missing
  dependency.

## A. Executive Summary

The workspace now has a normalized synchronous `GenerationRequest` / `GenerationResult` contract, a
server-selected model-profile registry, a local Ollama adapter, and a mocked OpenAI-compatible Chat
Completions adapter. Shared grounded RAG and Agent orchestration use the normalized boundary. Online inference
remains disabled by default and is guarded by provider/URL allowlists, persisted rights labels, and bounded
evidence and prompt sizes. The external adapter was tested only with mocked HTTP responses; no external
provider or credential was used.

Scientific evaluation preparation is local and usable for future review: dataset import/validation, a blank
human annotation CSV template, experiment-manifest validation and plan generation, and operator-supplied
price estimation. The experiment runner is **plan-only**; it does not execute models. No human-reviewed gold
dataset exists, so comparative accuracy claims remain blocked.

The local Qwen3:4B example-query smoke returned an answer from the workspace source code, with five retrieved
records, three selected passages, one structurally valid citation, and zero structurally invalid citations.
This was a bounded diagnostic sample, not a benchmark or semantic-entailment review.

## B. Existing Architecture Findings

Before this Phase 2 change, provider details were concentrated in `backend/app/rag/providers.py` and the Agent
provider in `backend/app/rag/agent.py`: Ollama `/api/chat` and legacy `/api/generate` envelopes, Qwen `think`
control, model-specific usage/completion fields, timeout behavior, and tool-call parsing. The shared
orchestrator called an Ollama-shaped grounded-generation interface. Evaluation scripts also include
Qwen/Ollama-specific local runners. The detailed coupling inventory and dependency diagram are in
[`PROVIDER_ARCHITECTURE_AUDIT.md`](PROVIDER_ARCHITECTURE_AUDIT.md).

Protocol documentation was checked for the [Ollama Chat API](https://docs.ollama.com/api/chat), the
[OpenAI Chat Completions API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create),
and [Structured Outputs](https://platform.openai.com/docs/guides/structured-outputs). This specification
review does not verify a real endpoint or model compatibility.

## C. Unified Provider Architecture

`backend/app/llm/contracts.py` defines normalized messages, tool calls, capabilities, generation requests and
results, usage provenance, deadlines, and error codes. `backend/app/llm/registry.py` selects server-owned
profiles; clients cannot select an endpoint, provider, or model. Shared grounded prompt construction and
evidence-reference parsing live in `backend/app/rag/generation.py`. `GroundedRAGOrchestrator` and
`StructuredResearchAgentProvider` consume the common contract. The synchronous interface preserves the
existing application call model.

The Research Agent still uses a validated JSON action schema for one action per step; it does not dispatch
parallel native function calls. Normalized tool-call types also represent prior tool-call history and adapter
responses, but that capability does not make every Agent profile native-tool capable.

## Runtime and data boundary snapshot

- Branch `main`, workspace baseline `67eb5752decfa27cd3bfd2a84801bae1c0a8c845`; `pre-benchmark-v1` still
  resolves to `c5c7cc5051999e492d579c90dc2ab16cf3811dae` as inspected before and after this work.
- The running API container is healthy and its in-container `/health` returned HTTP 200. Its copied source
  does **not** match the workspace provider source, it has no `app/llm` package, and `backend/app` is not
  bind-mounted. The running API therefore does not contain this Phase 2 workspace implementation.
- The Qwen smoke used a one-off Compose container with the workspace `backend/app` mounted read-only, a
  25-second provider timeout, a 128-token output cap, offline embedding-cache flags, and a 30-second process
  ceiling. It connected to PostgreSQL in a transaction explicitly set to read-only. The long-running API,
  PostgreSQL, Ollama, Tunnel, and Personal RAG services were not restarted.
- No PDFs, corpus rows, chunks, vectors, or database volumes were modified. Unit/integration tests used a
  separate disposable pgvector container/network with synthetic fixtures only.
- No secrets or `.env` values were printed. No Cloudflare resources, Worker variables, policies, or routes
  were changed.

## D. Provider Compatibility Status

| Workstream | Status | Evidence | Remaining limit |
|---|---|---|---|
| Normalized provider contract | **VERIFIED — LOCAL** | `backend/app/llm/contracts.py`; full backend suite and provider contract tests | Synchronous contract follows the existing call path; it does not make provider outputs semantically equivalent. |
| Ollama / Qwen adapter | **VERIFIED — LOCAL** | `/api/chat`, Qwen-only `think:false`, usage and tool normalization covered by mocks; two bounded Qwen RAG smoke calls completed from workspace source | The persistent API image remains older. Qwen smoke does not establish accuracy across questions. |
| OpenAI-compatible adapter | **IMPLEMENTED — UNVERIFIED against a real service** | Mocked Chat Completions responses cover message/tool normalization, missing usage, errors, timeout, budget and truncation | This supports only the configured Chat Completions protocol. No real endpoint compatibility, account, or provider policy was checked. |
| Capability registry | **VERIFIED — LOCAL** | Server-selected `mock`, `local_reference`, and disabled `online_candidate` profiles; capability rejection covered by tests | Context windows are never inferred from model names. Operator-configured capability values require per-endpoint verification. |
| Egress policy | **VERIFIED — LOCAL** | External inference requires both gates, allowlist, exact HTTPS base URL, secret, allowed rights labels, bounded evidence, and prompt budget; `unknown` is denied | This does not establish legal/contractual transfer rights. No external call was made. |
| Prompt and output budgets | **VERIFIED — LOCAL** | Character budget includes serialized messages, tool-call history, tool schemas, and response schema; output tokens are separately capped | Character count is not a tokenizer estimate. Provider context-token windows are not automatically enforced. |
| Research Agent normalization | **VERIFIED — LOCAL by mocked tests** | Normalized assistant/tool messages and request-scoped evidence aliases; malformed action and unsupported capability fail closed | Agent continues one validated JSON action per step. The existing five-tool surface conflicts with the two-tool MVP rule; owner decision is pending. Native parallel tool execution is not enabled. |
| Citation handling | **VERIFIED — LOCAL structurally** | Shared evidence-reference parser resolves only selected evidence; existing database/request-scoped validator remains strict | Structural provenance is not claim-level semantic support. Human annotation remains required. |
| Request observability | **IMPLEMENTED — UNVERIFIED in the running image** | Response/diagnostic contracts include safe provider/model/location, reported usage, latency, request IDs and call counts | Workspace changes are not active in the persistent API container. Retrieval/model latency fields do not yet provide a complete, independently measured phase breakdown for every route. |
| Dataset import and annotation | **VERIFIED — LOCAL** | JSON/JSONL/CSV validation, duplicate and split checks, optional corpus-ID mapping, pending-reference preservation, and blank CSV annotation export; 10 stdlib tests passed | No owner-provided benchmark dataset was imported or promoted to gold. Candidate answers and evidence remain unverified. |
| Experiment planning | **VERIFIED — LOCAL for validation/plan generation** | Separate architecture/model experiment types, fingerprints, bounded plan controls and resumable status planning | The runner deliberately makes no model calls. A reproducible execution adapter, result persistence, and reviewed holdout are not implemented. |
| Cost estimation | **VERIFIED — LOCAL for supplied inputs** | Versioned operator-supplied dated rates; unknown when usage/rates are absent | No provider price is hardcoded and no actual invoice cost is established. |
| Solution Advisor | **IMPLEMENTED — UNVERIFIED (design only)** | `docs/architecture/SOLUTION_ADVISOR_ARCHITECTURE_PROPOSAL.md` makes Constraint Discovery Engine the first strategic priority | No product, schema, formulation, solver, or optimization code was added. |

## E. Security and Privacy

Online inference and external evidence transfer are false by default. External requests additionally require
the `openai_compatible` provider allowlist, an exact HTTPS base-URL allowlist, server-side API credentials,
explicitly allowed persisted rights labels for all selected passages, and bounded evidence item/character and
serialized prompt-character budgets. `unknown` and unapproved rights labels are denied before dispatch. The
adapter cannot read source PDFs or arbitrary filesystem paths. No paid or remote inference was performed.

These controls are engineering gates, not legal clearance. A project owner must review a provider's exact
data-retention, training, and privacy terms and authorize each content class before enabling external
transfer. Do not place credentials in frontend variables, source code, or logs.

## F. Model Configuration

The server selects a profile using `RAG_MODEL_PROFILE`; existing `RAG_PROVIDER` values remain a compatibility
path. The local profile uses `OLLAMA_MODEL`, `OLLAMA_BASE_URL`, timeout/output limits, and capability flags.
The optional candidate profile uses `OPENAI_COMPAT_MODEL`, `OPENAI_COMPAT_BASE_URL`, and the server-side
`OPENAI_COMPAT_API_KEY`. Its HTTPS URL must also appear in `ONLINE_PROVIDER_ALLOWED_BASE_URLS`, and
`ONLINE_PROVIDER_ALLOWLIST` must include `openai_compatible`. Both `ONLINE_INFERENCE_ENABLED` and
`EXTERNAL_EVIDENCE_TRANSFER_ENABLED` must be explicitly enabled before the adapter can be constructed.
`EXTERNAL_ALLOWED_RIGHTS_STATUSES` must enumerate approved persisted labels. All online gates remain disabled
by default; these names describe future configuration, not values set or used in this mission.

## G. Model Capability Management

Profiles declare schema output, JSON, tool calling, parallel calls, system messages, reasoning controls,
streaming, usage reporting, output limits, optional context metadata, and prompt-character limits. The Agent
rejects a profile without schema-constrained output. The Ollama adapter sends Qwen's `think:false` only from
the Ollama profile. Character budgets include messages, tool history and definitions, and response schema;
they are not token counts. Context limits are not inferred from model names or automatically converted using
a provider-specific tokenizer.

## H. Research Agent Tool Governance

The current implementation has five read-only operations: `search_papers`, `list_papers`, `get_document`,
`read_chunks`, and `get_page_context`. The governing `AGENTS.md` and Skill require the two-tool MVP
`search_papers` and `get_paper_section`. The five-operation registry is fixed and excludes arbitrary SQL,
filesystem, shell, network, write, and code-execution tools, but it still exceeds written scope. The
comparison and options A/B/C are in
[`RESEARCH_AGENT_TOOL_SCOPE_DECISION.md`](../../docs/architecture/RESEARCH_AGENT_TOOL_SCOPE_DECISION.md).
No tool was added or removed; project-owner approval remains pending.

## I. Benchmark Readiness

`dataset_import.py` accepts JSON, JSONL, and CSV candidate data, validates identifiers/categories/splits,
flags duplicate or near-duplicate held-out questions, and can check document/chunk/page references against
an owner-generated read-only corpus index. Without that index, mappings remain pending. Reference answers
remain unverified. `annotation_template.py` exports a blank CSV for human review. No GPT-generated dataset
was present or fabricated; the existing candidate matrices were not promoted to gold labels.

## J. Scientific Experiment Design

Architecture comparisons and model comparisons must remain separate. Architecture comparisons should hold the
model, corpus fingerprint, evidence policy, output cap, and evaluation protocol constant while comparing
retrieval/orchestration variants. Model comparisons should hold the reviewed questions, retrieved evidence,
prompt, output budget, and scoring protocol constant while comparing providers. Report fixed-evidence and
end-to-end Agent results separately.

Report retrieval relevance, answer relevance/grounding, citation provenance, claim-level citation support,
appropriate abstention, completion rate, tool-call reliability, latency, reported usage, and estimated cost as
separate metrics. Human-dependent metrics remain pending until a qualified reviewer labels answerability,
gold evidence, required facts, and claim support. Never treat a structurally valid citation or successful HTTP
response as proof of answer quality.

Architecture experiments should hold model, corpus fingerprint, data policy, prompt/output budget, and scoring
protocol fixed while comparing retrieval/orchestration. Model experiments should hold reviewed questions,
evidence, prompt, and scoring protocol fixed while comparing providers. Report fixed-evidence generation
separately from end-to-end Research Agent execution. Keep topic groups together across splits and preserve
failed/timeout results instead of retrying silently.

`experiment_manifest.schema.json` captures the experiment type, dataset/corpus/Git fingerprints, systems,
request budget, concurrency, deadline, and optional cost ceiling. `experiment_runner.py --plan-only` validates
and creates a resumable `NOT_RUN` plan while preserving prior results. It does **not** execute requests or
persist model results. Cross-model execution therefore remains unimplemented.

## K. Observability and Usage Accounting

Workspace API response/diagnostic fields include request ID, provider/model, execution location, provider
request ID when returned, completion/error category, call counts, provider latency, and provider-reported
input/output/cached token usage when present. Missing usage remains unavailable rather than being invented.
The cost estimator accepts dated operator-supplied rate cards and returns unknown if usage or a matching rate
is missing. It does not encode live pricing, invoice totals, or local compute/electricity cost. End-to-end
phase timing and every Agent path still need verification in the persistent API runtime.

## L. Remaining Example Query

The updated workspace path was run twice for **“What is an example of role collaboration?”**. Each request was
bounded to a 25-second Ollama timeout, 128 output tokens, and a 30-second process ceiling. Both runs returned
`answered`, retrieved 5 candidates, selected 3, returned 1 structurally valid citation, and returned 0 invalid
citations. The first run took 7,733 ms in the provider and 15,505 ms total (including cold local embedding
model initialization); the warm run took 1,528 ms in the provider and 6,514 ms total.

The warm answer directly gave a role-collaboration example. Its selected evidence included a passage mapped to
physical PDF page 79; a read-only term check confirmed that the selected passage contained the named example
and role terms. This supports retrieval answerability for this sample, but does not independently establish
that the single citation covered every answer claim. No semantic evaluator or human adjudication was run.

The earlier observed abstention cannot be assigned a confirmed cause because its request trace and answer body
are unavailable. A separate version discrepancy is confirmed: the persistent API image does not contain the
workspace Phase 2 source. This may explain differences between tests against the workspace and behavior from
the persistent API, but it is not evidence that version drift caused the earlier abstention. Keep this query
in the human-reviewed benchmark.

## M. Solution Advisor Design

[`SOLUTION_ADVISOR_ARCHITECTURE_PROPOSAL.md`](../../docs/architecture/SOLUTION_ADVISOR_ARCHITECTURE_PROPOSAL.md)
is a design proposal only. It separates business-problem understanding, requirement extraction, the
Constraint Discovery Engine, completeness checking, human approval, deterministic formulation, solver
integration, independent solution verification, and a versioned project workspace. The Constraint Discovery
Engine is the first strategic development priority. No formulation, solver, optimization, or autonomous
decision code was added.

## N. Test Results

- Backend: **203 passed** in Python 3.12 against a disposable PostgreSQL/pgvector database; Ruff reported
  `All checks passed!`.
- Benchmark tooling: **10 passed** with Python's standard-library `unittest`.
- Frontend/Worker: **10 passed**, ESLint passed, Cloudflare development preflight passed, and the Cloudflare
  mode TypeScript/Vite build passed.
- Workspace source imports and Python `compileall` passed. The backend final suite had 203 passed, zero
  failed, and zero skipped. The benchmark tooling had 10 passed. Worker/config tests had 10 passed; ESLint,
  Cloudflare preflight, Cloudflare-mode build, Ruff, JSON parsing, Markdown links/fences, and `git diff --check`
  passed. An intermediate run exposed four compatibility assertions; behavior/tests were corrected and the
  final full suite passed. No tests were run against a remote provider or hosted Worker.

## O. Deployment Status

- **Workspace:** Phase 2 source and documentation are local, uncommitted changes.
- **Persistent API:** container is healthy and in-container `/health` returned HTTP 200, but its copied source
  does not match workspace `providers.py`, `/app/app/llm` is absent, and `backend/app` has no bind mount.
- **Cloudflare:** no Worker deployment, hosted request, route/policy/resource change, or Access change occurred.
- **Providers:** local Qwen was called through the one-off workspace-source container; the external adapter
  was mock-tested only. No remote provider request occurred.
- **Git:** branch `main` is based on `67eb5752decfa27cd3bfd2a84801bae1c0a8c845`; changes are uncommitted and
  unpushed. `pre-benchmark-v1` remained at `c5c7cc5051999e492d579c90dc2ab16cf3811dae`.
- **Other services/data:** no E-CARGO long-running service was restarted. PostgreSQL for the Qwen smoke was
  read-only; test data lived in a separate disposable database. Personal RAG containers remained running.

## P. Remaining Decisions

1. Select whether to keep five tools, restore two, or use a capability-controlled subset; update governance
   only after owner approval.
2. Select any future online provider/model and review budget, credentials, privacy/retention terms, and
   academic data-processing authorization before enabling external inference.
3. Approve the benchmark dataset, human annotation protocol, gold evidence, holdout, and experiment budget.
4. Authorize any deployment separately; first rebuild the local API and verify active source/build identity.
