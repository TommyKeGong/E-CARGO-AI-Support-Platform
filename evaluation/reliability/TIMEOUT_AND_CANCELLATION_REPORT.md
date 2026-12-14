# Timeout and Cancellation Report

**Checked:** 2026-12-10. Values below come from the current source, local environment, or official Cloudflare documentation. Cloudflare Dashboard route-specific timeout settings were not read in this mission.

## Current timeout map

| Layer | Current value / behavior | What it bounds | Cancellation evidence |
|---|---|---|---|
| Browser Research request | `RESEARCH_REQUEST_TIMEOUT_MS = 100_000` in `frontend/src/api.ts` | Browser-side `fetch` wait for Literature or Agent POST. | `AbortController` stops the browser wait. The UI explicitly says server-side cancellation is unconfirmed. |
| Cloudflare Worker | `UPSTREAM_TIMEOUT_MS = 130_000` | Worker-side `fetch` to the configured API origin, through `AbortSignal.timeout`. It is a project timeout, not a Cloudflare platform wall-time limit. | The Worker catches an aborted/rejected fetch and returns a controlled 502. It cannot prove that FastAPI or Ollama stopped work. |
| Cloudflare Access | Application/policy session duration | How long an identity token is accepted before session revalidation. It is not an API request deadline. | Not applicable to an in-flight request. See [Cloudflare Access session management](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/). |
| Cloudflare edge for a published Tunnel hostname | Default Proxy Read Timeout is 125 seconds (524); Proxy Write Timeout is 30 seconds (524). A shorter configured limit takes precedence. | Edge-to-Tunnel response/read and write limits for proxied published applications. The actual route/plan override was not checked. | Edge timeout does not establish that local FastAPI or Ollama work was cancelled. See [Cloudflare connection limits](https://developers.cloudflare.com/fundamentals/reference/connection-limits/) and [Error 524](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/). |
| Cloudflare Worker platform | Incoming HTTP request wall time is unlimited while the client remains connected. | Platform invocation wall time only; the Worker source's 130-second AbortSignal remains the effective project limit for its upstream fetch. | A client disconnect may end the request path, but no local cancellation of model inference was demonstrated. See [Workers limits](https://developers.cloudflare.com/workers/platform/limits/). |
| Cloudflare Tunnel to origin | Published-app `connectTimeout` default is 30 seconds; `keepAliveTimeout` default is 90 seconds idle. | TCP connection establishment and idle keep-alive expiration, respectively. Neither is a total response-generation timeout. Route-specific overrides were not checked. | A successful TCP connection timeout does not bound later database/model work. See [Tunnel origin parameters](https://developers.cloudflare.com/tunnel/reference/origin-parameters/). |
| FastAPI/Uvicorn | No global HTTP request deadline found in project configuration. | Individual routes rely on their own operation deadlines. `/health` is liveness-only. | Client disconnect cancellation is not a reliable total deadline for synchronous work in the route thread. |
| Research Agent | Compose default `AGENT_TIMEOUT_SECONDS=90`; `AgentLimits` also caps at the 180-second code default. | One overall Agent budget covers retrieval orchestration, tool calls, model calls, and citation validation. | The Agent checks remaining time at stage boundaries; provider receives no more than remaining time minus a finalization reserve. |
| Agent finalization reserve | `min(2.0s, max(0.05s, 5% of total budget))`; with 90 seconds the reserve is 2 seconds. | Leaves time for citation validation, response construction, and error handling. | Not a cancellation primitive; it is withheld from the next operation's timeout. |
| PostgreSQL | A transaction-local `statement_timeout` is set before Agent retrieval, tool execution, and citation validation using the remaining Agent budget. | Each PostgreSQL statement, capped by the remaining Agent deadline. | PostgreSQL cancels an over-budget statement (`57014`); code maps it to `AGENT_DEADLINE_EXCEEDED`. This does not cancel Python embedding work. |
| Ollama HTTP client | `.env` sets `OLLAMA_TIMEOUT_SECONDS=120`; the Agent uses `min(configured timeout, remaining Agent budget - reserve)`. | Client request wait for the Ollama `/api/chat` call in Research Agent mode. | A client-side HTTP timeout is implemented. Whether Ollama stops generation after the client disconnects is **not verified** for the current Ollama server/version. |
| Qwen generation | Compose default `OLLAMA_MAX_OUTPUT_TOKENS=1024`; reliability checks overrode it to 512 and set `think=false`. | Output token budget, not a wall-clock guarantee. | No independent Qwen generation deadline exists beyond the Agent's provider timeout. |
| Literature Q&A | Generic provider uses the configured 120-second Ollama timeout; no separate overall 90-second orchestrator deadline was found. | Provider HTTP request only. | This leaves a potential mismatch with the browser's 100-second wait. No live Literature request was run in this mission. |

## Effective Agent hierarchy

For the local Research Agent path, the intended order is:

```text
Agent total budget 90s
  ├─ database statements: at most remaining budget
  ├─ each Ollama call: at most remaining budget minus finalization reserve
  └─ citation validation + response finalization: reserve up to 2s
Browser stops waiting at 100s
Published-hostname edge read timeout: 125s default
Worker upstream AbortSignal: 130s
```

In the tested Research Agent route, the 90-second backend deadline is shorter than the configured browser, edge-default, and Worker limits. That ordering is intentional: backend work should return a categorized response before an outer layer stops waiting. The values do not establish cancellation inside the Ollama server.

The literature route is not yet aligned to the same overall deadline: its provider timeout is 120 seconds while the browser waits 100 seconds. The browser can therefore stop waiting before that provider timeout. Treat this as an unresolved cross-mode cancellation risk, not as a proven cause of a user-visible failure.

## Measurement and bounded test behavior

- Fifteen serial Research Agent attempts were made, including one deterministic post-fix D04 rerun. Fourteen completed with `answered`; one pre-fix D04 action returned `TOOL_ARGUMENT_ERROR`. No 30-second runner request timed out.
- Reliability-runner requests used a 30-second Agent/provider budget and a 512-token output cap. The runner executes one killable local process at a time and stops subsequent cases after a timeout. The one direct FastAPI smoke had an explicit 95-second client timeout and completed in 3.3 seconds.
- Observed successful runner elapsed times ranged from 7.2 to 15.6 seconds, including process/setup overhead. The D04 post-fix run spent about 8.85 seconds in provider inference and 0.49 seconds retrieving. These small, uncontrolled samples are diagnostic observations, not latency SLOs.
- Qwen3:4b was present and reported using the GPU during the verification session. No request in the bounded sample timed out or returned `done_reason=length`; all captured model completions reported `stop`.

## Cancellation limits and follow-up

- Browser abort, Worker abort, a Python HTTP timeout, and a PostgreSQL statement timeout are separate mechanisms. None alone proves that a downstream Ollama generation stopped.
- The reliability runner terminates its local worker subprocess at the hard deadline. Server-side Ollama cancellation remains unconfirmed; do not immediately retry a timed-out request without checking Ollama activity.
- CPU embedding/model initialization is synchronous local work and is not interruptible by PostgreSQL `statement_timeout`. Stage checks detect deadline exhaustion around operations but cannot forcibly preempt arbitrary Python execution.
- No timeout values were increased to make a test pass, and no automatic model retry was added.
- Next: verify cancellation behavior with a controlled, low-cost Ollama request; align the Literature route with a total backend budget; verify the actual hosted Worker/Access/Tunnel path only with an authorized browser session; read the route-specific Cloudflare timeout configuration before changing it.
