# Research Agent Execution Baseline

**Checked:** 2026-12-10 (local development environment)
**Scope:** source-backed runtime trace and bounded Qwen3:4b checks. This is not hosted Cloudflare verification.

## Active runtime

- FastAPI is served by the Docker `api` service on `127.0.0.1:8000`; the container copies backend source into the image and does not bind-mount `backend/app`.
- After this mission's fixes, the running API build identifier and the workspace source identifier both report `2055e5dd442a807c`.
- `GET /health` returned HTTP 200 with `{"status":"healthy"}`. This is a liveness response, not a PostgreSQL or Ollama health probe.
- The frontend calls `POST /api/v1/agent/ask` for Research Agent requests. The Worker source allowlists that route and forwards it to `API_ORIGIN` with the configured Service Auth secrets. No authenticated browser or hosted Worker-to-FastAPI request was run in this mission.
- The compose services were shown as API healthy, PostgreSQL healthy, and cloudflared running. The database and cloudflared containers had recent start times at the end of the session; no restart command targeted either service. The reason for their recent starts is not established. Recent cloudflared logs contained no lines, so Tunnel connectivity is not verified here.

## Request paths

```text
Browser api.ask(question, mode="agent")
  -> POST /api/v1/agent/ask
  -> (hosted only) Cloudflare Access -> Worker API allow-list -> Backend Service Auth
  -> FastAPI request-ID middleware and route_query()
       | greeting/help/general conversation
       |   -> deterministic response; no retrieval or Ollama call
       ` research intent
           -> construct AgentLimits and OllamaResearchAgentProvider
           -> get local embedding encoder
           -> BoundedResearchAgent.answer()
                | direct-definition intent
                |   -> bounded definition-aware dense + PostgreSQL FTS retrieval
                |   -> at most four target-bearing prefetched passages
                |   -> no follow-up retrieval tool offered to Qwen for that turn
                ` other research intent
                    -> Qwen chooses a fixed read-only tool action or final action
                    -> validate tool schema and request-scoped document aliases
                    -> execute retrieval/read; bound and collect evidence
                    -> repeat only within step, tool-call, and deadline limits
           -> Ollama /api/chat, think=false, structured JSON action
           -> resolve final citation references against selected evidence
           -> strict persisted document/chunk/page citation validator
           -> AgentAskResponse + sanitized structured request diagnostic
```

The greeting/help branch is deterministic. Direct-definition retrieval is deterministic before generation. Ordinary research planning and tool choice are model-generated. All current indexed retrieval and Agent tools are read-only.

## Tool and evidence contract

The active registry currently exposes five tools: `search_papers`, `list_papers`, `get_document`, `read_chunks`, and `get_page_context`. This is a governance mismatch with the repository's two-tool MVP instruction; this mission did not change the registry. Search uses pgvector for ordinary queries. Direct definitions use the specialized definition-aware path, which combines bounded pgvector and PostgreSQL full-text candidates. Tool results are bounded before prompt assembly.

Stored document IDs and request-local aliases are resolved server-side. Chunk-list pagination uses `pagination_page`; `pdf_page_number` remains a physical PDF page. Final citations are mapped from model references to evidence returned in the current request and checked against persisted PostgreSQL records. Validation was not weakened.

The confirmed empty-filter edge case was fixed: the Agent JSON schema now advertises a non-empty `document_ids` array when present, and an emitted empty array is normalized to the optional no-filter value before calling `ResearchTools`. It no longer reaches the tool's `1..20 unique IDs` validator as an invalid empty selection.

## Errors and diagnostics

`AgentResult.error_category` distinguishes retrieval, invalid tool arguments, document resolution, provider unavailable/timeout/output errors, Agent deadline/limit, truncation, citation validation, and legitimate insufficient evidence. The FastAPI route catches provider and database failures separately; the frontend maps the additive category and request ID rather than turning every failure into “model unavailable.”

The initial structured diagnostic implementation used an INFO logger that was suppressed by the container's WARNING-level root logger. It has been corrected to emit one JSON line to stdout. A deterministic `Hi` request returned HTTP 200 and its container log contained the request ID, build ID, intent, provider status, and result status. The diagnostic contained neither the question nor provider exception text. Live Qwen request details and limited evidence excerpts are stored only under the Git-ignored `evaluation/results/local-private/` directory for local review; do not commit or share those files.

## Bounded live evidence

Fifteen serial local Research Agent attempts were made across the direct FastAPI smoke and the isolated reliability runner. Fourteen returned `answered`; one pre-fix D04 action returned `TOOL_ARGUMENT_ERROR`. After the empty-filter correction, D04 was repeated once and answered. All 14 answered requests had zero structurally invalid citations. No 30-second runner request timed out. The matrix cases remain `NEEDS REVIEW`; structural citation validity is not semantic evidence support. The complete per-request table is in [AGENT_RELIABILITY_FINAL_REPORT.md](AGENT_RELIABILITY_FINAL_REPORT.md).

## Relevant source

- `frontend/src/api.ts` — browser endpoint and request timeout.
- `frontend/src/worker.ts` — route allow-list, Service Auth forwarding, Worker abort deadline.
- `backend/app/main.py` — FastAPI routing, correlation IDs, HTTP error mapping, structured diagnostics.
- `backend/app/rag/intent.py` — deterministic conversation/research intent routing.
- `backend/app/rag/agent.py` — tool schemas, definition branch, bounded orchestration, alias handling, citation mapping, overall deadline.
- `backend/app/research_tools.py` — persisted document search/read operations and argument validation.
- `backend/app/rag/providers.py` — Literature provider and Ollama HTTP behavior.
- `backend/app/diagnostics.py` — safe request identifiers, source build identifier, JSON-line diagnostics.
- `backend/app/rag/citations.py` — strict persisted provenance validation.
- `evaluation/reliability/run_eval.py` — serial, killable, bounded local Research Agent checks.

## Remaining verification boundary

The previously reported request that ran for more than 20 minutes remains **NOT VERIFIED — request did not complete within the observation window**. This bounded sample does not establish that intermittent model output errors cannot recur. Human review of the privately saved generated answers and cited evidence is still required. The authenticated browser -> Worker -> Tunnel -> FastAPI route, Cloudflare Tunnel connection state, an unsupported live question, and cross-device behavior were not verified.
