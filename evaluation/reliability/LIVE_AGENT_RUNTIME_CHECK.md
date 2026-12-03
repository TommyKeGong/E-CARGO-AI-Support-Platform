# Live Research Agent Runtime Check

Date: 2026-12-02

## Scope and privacy

This check used the local Docker FastAPI service and real local `qwen3:4b` calls. It did not call the deployed Cloudflare Worker or use an authenticated browser session. For prompt diagnostics, the capture retained message roles, original user text, prompt-local evidence aliases, source IDs/pages, raw structured model output, and processed API results. Retrieved passage text and Ollama `thinking` content were neither printed nor persisted.

## Runtime version finding

Before this check, `e-cargorag-api-1` ran an image whose `agent.py` SHA-256 was `327b4dc...`; the workspace source was `0e6afc...`. Compose mounted the papers directory read-only and the model cache, but did not mount `backend/`. The image therefore continued to run its copied old code: it used `/api/generate` and lacked the workspace `/api/chat` role handling and contamination guard. This is why the previous local source fixes had not changed the running service.

After rebuilding only the API service, the live container source matched the workspace at SHA-256 `59c533efa4b0303a8cfb0cc96b2085ae691947723c3f76ec7f59b0f75da94657`. The active provider is `ollama`, model `qwen3:4b`. Runtime limits for this verification were a 90-second Agent deadline, a 90-second per-call limit, 512 generated tokens, and at most two tool calls per request.

The frontend bundle uses same-origin `/api/v1/agent/ask`; the Worker source proxies that path to `https://ecargo-api-dev.kegong.dev`. Project configuration documents the Tunnel origin as `http://api:8000`. The API and connector share `e-cargorag_default`; `http://api:8000/health` returned 200 from that network. Dashboard resources were not changed or independently re-read.

## Confirmed failure and fix

After the first API image refresh, a real Qwen Agent request returned FastAPI HTTP 200 with `status=provider_error`, zero tool calls, and an invalid-action trace. Instrumentation of the same provider path showed the first search action succeeding, then a later Ollama HTTP 200 response ending with `done_reason=length`, `eval_count=512`, and empty `message.content`. The Agent could not parse an action because the model's default thinking output had consumed the structured-output budget.

Local Ollama reported version 0.40.16 and `qwen3:4b` capabilities including `thinking`. Research Agent chat requests now explicitly set `think: false`. The parser now reports token exhaustion directly when Ollama returns `done_reason=length`. Compose also passes a default 90-second Agent deadline. A direct short `/api/chat` probe through the API container's configured Ollama route returned HTTP 200 with `OLLAMA_CONNECTION_OK` in 0.6 seconds; model communication was available.

## Live API requests

These requests went to `http://127.0.0.1:8000/api/v1/agent/ask` after the final rebuild. All used the real Ollama provider, a two-tool-call request cap, `debug_trace=true`, and the bounded limits above. No evidence passage text is included below.

| Original question | HTTP / status | Wall / Agent time | Retrieved | Valid citations | Invalid citations | Result note |
|---|---|---:|---:|---:|---:|---|
| What is E-CARGO? | 200 / answered | 24.7 s / 17.874 s | 5 | 1 | 0 | Direct conceptual answer; provenance validation passed. |
| Why is role-based assignment important? | 200 / answered | 3.0 s / 2.983 s | 3 | 1 | 0 | Direct answer, but includes logistics-specific details; their exact terms were absent from the cited chunk in a phrase-only check. Semantic support remains unverified. |
| How does the literature address conflict in collaboration? | 200 / answered | 4.1 s / 4.104 s | 5 | 5 | Directly discusses conflict approaches; the retrieved set included a globalization paper and an AI staff-assessment paper whose claim-level relevance remains unreviewed. |

### Instrumented model messages and raw structured output

The following capture used the same current `app.main.ask_research_agent` handler and Ollama provider, instrumented in-process to inspect real requests without recording passage content. Each planning call had roles `[system,user]`; each final call had `[system,user,assistant,tool]`. All calls set `think=false`, `num_predict=512`, and returned Ollama HTTP 200 with `done_reason=stop`.

#### What is E-CARGO?

- Search call: `{"action":"tool","tool_name":"search_papers","arguments":{"query":"E-CARGO","top_k":5}}`
- Final raw `message.content`:

```json
{"action":"final","answer":"E-CARGO is a formal modeling framework for social simulation systems that uses classes of objects, agents, roles, groups, environments, and messages to represent social structures and interactions. It allows for the formal analysis of societies, social systems, and social simulations by defining components such as roles (positions/tasks), agents (individuals), groups (teams/societies), and their relationships through role-based collaboration (RBC) and group role assignment (GRA) submodels.","citation_refs":["E1"]}
```

- Retrieved evidence IDs/pages: `DOC-356dfc59be3c3ff43ec4-C0007-df235b9552ac7205` p.3; `DOC-61491c15836b2cec5bb5-C0003-edca8d55d48c0eac` p.2; `DOC-61491c15836b2cec5bb5-C0006-3d2ee1030323513b` p.3; `DOC-288cb79206f5d65daee6-C0007-0e922f0517107ee9` p.3; `DOC-1734eb7a27088d2ba8e1-C0036-d77c2f47a69992c3` p.12.
- Processed status: `answered`; 1 tool call; citation `E1` mapped to the first persisted chunk; 0 invalid citations.

#### Why is role-based assignment important?

- Search call: `{"action":"tool","tool_name":"search_papers","arguments":{"query":"role-based assignment importance","top_k":3}}`
- Final raw `message.content`:

```json
{"action":"final","answer":"Role-based assignment is important because it ensures that tasks are distributed according to the specific capabilities and requirements of roles within a system, which directly impacts the effectiveness of collaboration and the quality of service delivery. By structuring roles with clear relationships (e.g., mutual exclusion, prerequisites), role-based assignment optimizes resource allocation, minimizes inefficiencies such as overloading, and aligns with real-world constraints like product shelf life and courier convenience. This approach allows for dynamic evaluation of role qualifications based on factors that influence performance, ensuring that the right roles are assigned to the right tasks to achieve optimal outcomes.","citation_refs":["E1"]}
```

- Retrieved evidence IDs/pages: `DOC-1734eb7a27088d2ba8e1-C0018-9ed2643f962ee652` p.6; `DOC-288cb79206f5d65daee6-C0008-d46dd966202b7e8c` p.3; `DOC-356dfc59be3c3ff43ec4-C0009-7dbc743e51708f38` p.4.
- Processed status: `answered`; 1 tool call; citation `E1` mapped to the first persisted chunk; 0 invalid citations. The response is not considered semantically verified.

#### How does the literature address conflict in collaboration?

- Search call: `{"action":"tool","tool_name":"search_papers","arguments":{"query":"conflict in collaboration","top_k":5}}`
- Final raw `message.content`:

```json
{"action":"final","answer":"The literature addresses conflict in collaboration by identifying and resolving various types of conflicts through models like GRACCF (which considers both conflict and cooperation factors) and extensions such as KD45 logic algorithms to balance team performance and conflict factors. Studies also highlight the need for methods that handle full conflicts, partial conflicts, and zero conflicts in group role assignment (GRA) to avoid issues like task prioritization and ensure sustainable team formation. Additionally, research emphasizes the importance of integrating computational models (e.g., E-CARGO) to manage interpersonal conflicts and enhance human-AI collaboration efficiency.","citation_refs":["E1","E2","E3","E4","E5"]}
```

- Retrieved evidence IDs/pages: `DOC-288cb79206f5d65daee6-C0030-c01e46b7f1b61ff5` p.11; `DOC-240c84590736a7db559f-C0008-171d76be542cee67` p.3; `DOC-7ccd6e48393c1f332330-C0003-65ce46c0d6f0c72e` p.2; `DOC-af6019d8a1c8e1918247-C0029-1e584134a96829d2` p.10; `DOC-8efeafb6a5e7a753ac62-C0003-68548c93c77b9c28` p.2.
- Processed status: `answered`; 1 tool call; refs `E1`–`E5` mapped to the five persisted evidence records; 0 invalid citations. This proves source identity, not that every cited chunk supports every claim.

## Regression and deployment state

- Backend plus Phase 3: **139 passed**. Reliability runner: **5/5 passed**. Ruff passed.
- PostgreSQL remained healthy with 25 papers, 1,012 chunks, 1,012 embeddings, 0 section rows; pgvector 0.8.7. The API image alone was rebuilt. The PostgreSQL and `cloudflared-dev` containers were not restarted; no corpus data changed.
- The actual authenticated Worker/browser/Tunnel request remains untested in this pass. The local RAG route and local Qwen provider are verified operationally, but answer relevance, semantic citation support, and end-user Cloudflare integration are **not fully verified**.
