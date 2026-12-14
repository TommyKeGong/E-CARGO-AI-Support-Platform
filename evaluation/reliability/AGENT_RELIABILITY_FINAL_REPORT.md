# E-CARGO Research Agent Reliability Final Report

**Date:** 2026-12-10
**Verdict:** **LOCALLY VERIFIED**
**Scope:** local Windows Docker development stack only. The authenticated Cloudflare browser-to-Worker-to-Tunnel path was not verified.

## A. Executive summary

The API image was not stale at the start of this mission: the running container copied backend source into the image, and its application build identifier matched the workspace source at the initial comparison. After local fixes, only the API service was rebuilt/recreated. Its final build identifier matches the workspace source (`2055e5dd442a807c`) and `/health` returned HTTP 200.

Two reproducible defects were addressed. First, Qwen emitted an empty optional `document_ids` array that the Agent schema accepted but the search tool rejected; the exact D04 request failed before retrieval. The Agent now advertises non-empty arrays when supplied and normalizes an empty array to the documented no-filter value. D04 then completed successfully. Second, request diagnostics were emitted through an INFO logger suppressed by the running container's WARNING-level root logger; diagnostics now emit JSON lines to stdout and were observed in the active API container.

Fifteen serial local Research Agent attempts were made: fourteen answered and one pre-fix tool action failed with `TOOL_ARGUMENT_ERROR`. The corrected D04 case answered on its one bounded retry. All completed within their configured limits; no request timed out. All returned citations passed structural validation, but corpus relevance and claim-to-source entailment remain **NEEDS HUMAN REVIEW**. The old owner-reported request that ran more than 20 minutes remains unverified and has no established cause.

## B. Root causes and confidence

### Confirmed

1. **Empty optional document filter caused a tool failure.** Qwen returned a valid `search_papers` action with `document_ids: []`. The generated JSON Schema allowed an empty array, while `ResearchTools._validate_document_ids()` rejected empty lists with `ValueError`. The orchestrator correctly classified this as `TOOL_ARGUMENT_ERROR`; retrieval never started. Fix: `SearchPapersArguments` now declares `min_length=1` for a supplied array and normalizes `[]` to `None` before tool execution. Strict citation validation was not changed. A regression test and a live D04 rerun passed.
2. **Structured diagnostics were not reaching container logs.** `ecargo.diagnostics` used `.info()` but inherited a WARNING root level with no handler. Fix: write allowlisted JSON diagnostics to stdout and flush. A deterministic API greeting produced an observable event with request ID/build ID and no question text or exception message.
3. **Runtime source must be rebuilt after workspace changes.** The API image copies source and does not bind-mount `backend/app`. The initial runtime was current at the first source comparison. The final image was rebuilt after changes, and its build ID matches source.

### Not established

- The historical request that exceeded 20 minutes was not reproduced; its cause remains **NOT VERIFIED — request did not complete within the observation window**.
- The earlier user-reported final-answer topic drift or internal-output leakage was not tied to a retained request trace. The current sample passed the implemented structural output guard, but this is not proof of semantic relevance.
- The pre-fix D04 failure was a generated tool-argument edge case, not an Ollama connection failure, timeout, database failure, or citation-validation failure.

## C. Runtime configuration

| Component | Observed configuration/state |
|---|---|
| Git | Branch `main`; HEAD `2260f07`; working tree contains pre-existing and current uncommitted changes. |
| API | Python 3.12.16; Docker `api` healthy; source build ID `2055e5dd442a807c` equals active container build ID. Source is copied into the image. |
| API route | `POST /api/v1/agent/ask`; frontend `api.ask(..., mode="agent")` targets this path. |
| Database | PostgreSQL 16.15; pgvector 0.8.7; 26 papers, 1,687 chunks, 1,687 embeddings. |
| Model | Ollama 0.40.21; `qwen3:4b` available and observed on GPU. Research Agent uses `/api/chat` with `think=false`; output budget was 512 tokens in the reliability matrix. |
| Environment values | `.env` sets `RAG_PROVIDER=ollama`, `OLLAMA_MODEL=qwen3:4b`, `OLLAMA_TIMEOUT_SECONDS=120`. Compose defaults `AGENT_TIMEOUT_SECONDS=90` and `OLLAMA_MAX_OUTPUT_TOKENS=1024`. No secret values are recorded here. |
| Worker source configuration | Local `frontend/wrangler.dev.jsonc` still has `SITE_ACCESS_READY=false`, `API_ACCESS_READY=true`, and the configured API origin. Secret values were neither read nor changed. No Worker deployment occurred. |

## D. Research Agent tool findings

- Query intent routing sends greeting/help/general-chat requests to a deterministic response without retrieval or Ollama. Research questions enter the Agent path.
- Direct-definition questions use the specialized definition-aware retrieval branch, which combines bounded pgvector and PostgreSQL full-text candidates, prefetched target-bearing evidence, and no follow-up retrieval action for that turn.
- Other research questions use Qwen to select among the existing fixed read-only tools: `search_papers`, `list_papers`, `get_document`, `read_chunks`, and `get_page_context`. Maximum configured tool calls are five; maximum Agent steps are eight.
- Document aliases are request-scoped and resolved before tool execution. Chunk-list pagination and physical PDF pages use separate fields. Existing regression tests passed; this mission did not expand document access.
- The repository's two-tool MVP instruction still conflicts with the five-tool source registry. No policy change was made.
- Citation references are resolved against evidence from the current request and checked against persisted document/chunk/page records. Citation validation remains strict. Valid provenance does not prove that the cited passage supports every generated claim.

## E. Timeout and cancellation

The complete layer-by-layer values and cancellation limitations are in [TIMEOUT_AND_CANCELLATION_REPORT.md](TIMEOUT_AND_CANCELLATION_REPORT.md). The Research Agent total budget is 90 seconds, with up to two seconds reserved for finalization. PostgreSQL statements use the remaining budget; Ollama calls receive no more than the remaining Agent time minus that reserve. The `.env` Ollama timeout is 120 seconds but is therefore not the effective timeout for an Agent model call.

The browser waits up to 100 seconds; the Worker upstream fetch timeout is 130 seconds. Cloudflare's current published-application documentation lists a default 125-second Proxy Read Timeout; Tunnel `connectTimeout` is a TCP-to-origin setup timeout, not a generation/read deadline. The configured Access session duration is identity/session lifetime, not an in-flight request timeout. Route-specific Cloudflare timeouts were not inspected. Ollama server-side cancellation after client disconnect remains unverified. The Literature Q&A provider path still has a 120-second provider timeout without the Agent's 90-second total budget; treat this as a cross-mode risk.

## F. Real Qwen results

Reliability-runner calls were serial, each with a 30-second deadline and 512-token cap. The direct FastAPI smoke used a 95-second client timeout and completed in 3.3 seconds. The `retrieved/selected` figures below are runner metrics; the direct API response does not expose a separate selected count.

| ID | Question | Tool calls | Retrieved / selected | Valid / invalid citations | Elapsed | Result |
|---|---|---:|---:|---:|---:|---|
| API | What is E-CARGO? | 1 | 4 / not exposed | 1 / 0 | 3.29 s | answered, HTTP 200 |
| A01 | What is E-CARGO? | 1 | 4 / 4 | 1 / 0 | 8.57 s | answered |
| A02 | What does E-CARGO stand for? | 2 | 2 / 2 | 1 / 0 | 7.96 s | answered |
| A03 | What is Role-Based Collaboration? | 1 | 4 / 4 | 4 / 0 | 8.68 s | answered |
| A04 | How are agents and roles represented in E-CARGO? | 1 | 3 / 3 | 3 / 0 | 8.46 s | answered |
| A05 | How does the E-CARGO model describe a collaborative environment? | 1 | 3 / 3 | 2 / 0 | 8.39 s | answered |
| D01 | Which papers discuss applications of E-CARGO? | 1 | 5 / 5 | 2 / 0 | 8.03 s | answered |
| D02 | Find papers that introduce Group Role Assignment. | 1 | 5 / 5 | 1 / 0 | 9.85 s | answered |
| D03 | Which indexed papers discuss cooperation or conflict constraints? | 1 | 5 / 5 | 2 / 0 | 7.22 s | answered |
| D04 pre-fix | Summarize the mathematical formulation in a selected indexed paper. | 0 | 0 / 0 | 0 / 0 | 6.01 s | provider_error: `TOOL_ARGUMENT_ERROR` |
| D04 fixed | Same D04 question | 1 | 1 / 1 | 1 / 0 | 15.64 s | answered |
| R01 | why role based assignment is important | 1 | 5 / 5 | 5 / 0 | 14.17 s | answered |
| R09 | How does the literature address conflict in collaboration? | 1 | 5 / 5 | 5 / 0 | 8.98 s | answered |
| B02 | What is Group Multi-Role Assignment? | 1 | 4 / 4 | 3 / 0 | 8.41 s | answered |
| C01 | Compare GRA and GMRA. | 1 | 2 / 2 | 1 / 0 | 9.37 s | answered |

Totals: **15 attempts; 14 answered; 1 pre-fix `TOOL_ARGUMENT_ERROR`; 0 timeouts; 32 structurally valid citations; 0 invalid citations.** All captured Ollama completions reported `stop`. A02 exercised two tool calls; the other successful runner requests used one. The D04 repeat was the only targeted retry. The previously failing tool action was not repeated after its post-fix success.

The runner's raw Ollama exchanges, message roles, generated answers, citation IDs, and limited evidence excerpts are available only in Git-ignored `evaluation/results/local-private/` for local review. They are not copied into this report.

## G. Error classification

| Category | Observed |
|---|---|
| `TOOL_ARGUMENT_ERROR` | One pre-fix D04 failure caused by an empty optional document filter. Corrected and live-retested successfully. |
| `PROVIDER_TIMEOUT`, `AGENT_DEADLINE_EXCEEDED`, `OUTPUT_TRUNCATED` | None in the bounded 15-attempt sample. |
| `CITATION_VALIDATION_ERROR` | None in the sample; answered cases had zero invalid citations. |
| `INSUFFICIENT_EVIDENCE` | None in the live sample; unsupported-question behavior was not live-tested. |
| Database/provider unavailable | No such failure in the local checks. |

## H. Hosted website verification

No authenticated browser request to `https://ecargoragdev.kegong.dev` or protected backend request through Cloudflare Access, Worker, and Tunnel was performed. Do not treat the local API smoke as hosted verification. No Cloudflare Access policy, Worker setting, Service Token, DNS, or Tunnel route was intentionally modified or deployed. `SITE_ACCESS_READY=false` remains in the local Wrangler configuration.

The API, database, and cloudflared containers reported healthy/up at the end, but the DB and Tunnel showed recent start times. No restart command targeted DB or cloudflared; the reason for those start times is unknown. The last five minutes of Tunnel logs contained no lines, so current Tunnel connectivity is **UNVERIFIED**.

## I. Academic answer review

- All live matrix cases were `NEEDS REVIEW`; none had human-verified ground truth.
- The API response and runner responses had non-empty answers and structurally validated citations. The output-contamination guard did not reject any successful answer.
- No expert claim-to-passage support review was completed. Relevance, completeness, topic drift, formula correctness, and semantic citation support remain **NEEDS HUMAN REVIEW**.
- The earlier user-reported leakage/relevance issue is not declared resolved solely on the basis of status or citations.

## J. Performance

Runner request elapsed time ranged from 7.22 to 15.64 seconds. The corrected D04 request spent about 8.85 seconds in provider inference, 0.49 seconds in retrieval, and 0.002 seconds in citation validation. The direct API smoke completed in 3.29 seconds; its provider inference stage was 2.82 seconds. Times include process/setup overhead in the runner and are not controlled benchmark measurements. No p50/p95 or SLO claim is made from this small sample.

## K. Automated tests

- Backend tests excluding `tests/test_intent_routing.py`: **137 passed** in 5.06 seconds after the final diagnostics change. The excluded module cannot collect because `evaluation/intent-routing/cases.json` is missing; it was not fabricated.
- Focused empty-filter regression: **1 passed**; also included in the 137-test run.
- Ruff: **All checks passed**.
- Python `compileall`: passed.
- Reliability runner unit tests: **10 passed**.
- Frontend `npm.cmd run lint`, `npm.cmd run build:cloudflare`, and `npm.cmd run test:worker`: passed; Worker suite **10/10**. These checks were run earlier in this mission and do not establish a Cloudflare deployment.
- `git diff --check` reported no whitespace errors. Markdown fenced-block and relative-link checks passed for the six updated/new report and state files.

## L. Main files changed for reliability

- Backend: `backend/app/diagnostics.py`, `backend/app/main.py`, `backend/app/rag/agent.py`, `backend/app/rag/orchestrator.py`, `backend/app/rag/providers.py`, `backend/app/schemas.py`, `backend/tests/test_agent.py`, and `backend/tests/test_rag.py`.
- Frontend error handling: `frontend/src/api.ts`, `frontend/src/types.ts`, `frontend/src/App.tsx`.
- Evaluation: `evaluation/reliability/run_eval.py`, `evaluation/reliability/tests/test_run_eval.py`, `evaluation/reliability/README.md`, and `.gitignore`.
- Reports: `AGENT_EXECUTION_BASELINE.md`, `TIMEOUT_AND_CANCELLATION_REPORT.md`, this report, `PROJECT_STATE.md`, and `docs/DEVELOPMENT_ROADMAP.md`.

Other user work already present in the dirty tree, including bibliography/definition retrieval and corpus-ranking changes, was preserved and is not attributed to this reliability fix.

## M. Remaining issues by priority

### P0

- Verify the authenticated hosted browser -> Worker -> Backend Access -> Tunnel -> FastAPI route when an authorized browser session is available.
- Investigate why DB and cloudflared displayed recent start times; confirm the Tunnel's Cloudflare connection through permitted diagnostics. No cause is assigned from start times alone.
- Restore the missing intent-routing fixture or adjust that test's fixture path; do not mark that module passed.

### P1

- Human-review the privately saved R01/R09, definition, math, and comparison answers against retrieved source passages.
- Run a live unsupported-question case and confirm grounded abstention without fabricated citations.
- Align Literature Q&A with a total backend deadline and verify cancellation behavior across Worker/browser/Ollama layers.
- Resolve the documented two-tool MVP versus five-tool registry governance decision.

### P2

- Add controlled latency/load sampling only after establishing a human-reviewed quality baseline; do not infer an SLO from these 15 runs.

## N. Deployment status

- **Local source:** updated with the empty-filter correction and stdout JSON diagnostics.
- **Local development API:** rebuilt/recreated; healthy; final source build ID matches the active container.
- **PostgreSQL/pgvector:** healthy at 26 papers / 1,687 chunks / 1,687 vectors; pgvector 0.8.7. No re-ingestion, embedding, migration, volume deletion, or deliberate database write occurred in this mission. Regression tests use rollback transactions.
- **Ollama/Qwen:** local `qwen3:4b` available; real bounded Agent inference completed.
- **Cloudflare Worker/site:** not deployed or activated; hosted functional verification remains incomplete. Local `SITE_ACCESS_READY=false` is preserved. Local frontend error-handling changes have not been deployed in this mission.
- **Personal RAG and production:** no intentional changes.

## O. Git state

- Branch: `main`
- HEAD: `2260f07`
- No commit, push, reset, or history rewrite was performed.
- The worktree remains dirty; these changes were not committed. Exact `git status --short` paths at handoff:
  - Modified: `.agents/skills/enterprise-ai-support-agent/references/architecture.md`, `.agents/skills/enterprise-ai-support-agent/references/contracts.md`, `.gitignore`, `DECISIONS.md`, `PROJECT_STATE.md`, `backend/app/embeddings/local.py`, `backend/app/ingestion/sections.py`, `backend/app/main.py`, `backend/app/models.py`, `backend/app/rag/agent.py`, `backend/app/rag/orchestrator.py`, `backend/app/rag/providers.py`, `backend/app/research_tools.py`, `backend/app/schemas.py`, `backend/tests/test_agent.py`, `backend/tests/test_bibliography_sections.py`, `backend/tests/test_embeddings.py`, `backend/tests/test_rag.py`, `docs/DEVELOPMENT_ROADMAP.md`, `evaluation/reliability/README.md`, `evaluation/reliability/run_eval.py`, `evaluation/reliability/tests/test_run_eval.py`, `frontend/src/App.tsx`, `frontend/src/api.ts`, `frontend/src/types.ts`.
  - Untracked: `backend/alembic/versions/0005_document_retrieval_weight.py`, `backend/app/diagnostics.py`, `backend/app/rag/definition_retrieval.py`, `backend/tests/test_definition_retrieval.py`, `evaluation/infrastructure/`, `evaluation/reliability/AGENT_EXECUTION_BASELINE.md`, `evaluation/reliability/AGENT_RELIABILITY_FINAL_REPORT.md`, `evaluation/reliability/TIMEOUT_AND_CANCELLATION_REPORT.md`, `tmp/`.
  - Private evaluation JSON/JSONL files remain under Git-ignored `evaluation/results/local-private/` and are not in the worktree status.
