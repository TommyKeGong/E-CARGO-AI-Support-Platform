# Research Agent Quality and Architecture Audit

Audit date: 2026-12-03. Scope is local source and one bounded Qwen run; no deployment or Cloudflare request occurred.

## Runtime path and behavior

The selected Research Agent route uses a bounded orchestration loop with Ollama chat messages, the original question preserved as the user task, and tool observations separated from instruction messages. Its five registered read-only tools are `search_papers`, `list_papers`, `get_document`, `read_chunks`, and `get_page_context`. Limits include five tools in the application policy, eight steps, 15 evidence items, 20,000 tool-result characters, and an environment-controlled 90-second service deadline. The local evaluation harness used stricter limits: two tool calls, three steps, eight evidence items, 12,000 characters, 30-second deadline, and 512 output tokens.

The repository-level MVP instructions in `AGENTS.md` and the project Skill specify a two-tool Agent, while the implementation exposes five. This is a governance/architecture mismatch. No permission expansion or tool reduction was made during this quality audit; reconcile the intended contract before changing capabilities.

## Live bounded result

R01 (“why role based assignment is important”) completed locally in **14,909.23 ms**, made **one** tool call, returned **five** evidence items and **five structurally valid citation references**, with **zero invalid citations**. Provider time was 7,461.99 ms; retrieval 249.37 ms; citation validation 3.63 ms. No answer text was persisted. Directness, claim support, and topic drift are therefore **unverified**.

The first evaluation attempt raised a sanitized `TypeError` because the timing wrapper signature did not match the tool's `query=` argument. Fixed the wrapper and added `test_timed_agent_search_wrapper_matches_query_keyword_contract`; the failed diagnostic is preserved as a harness failure, not counted as a Research Agent failure.

## Existing protections found in source

- Ollama `/api/chat` role separation rather than a single flattened prompt.
- Original user question remains primary; contextual retrieval query is separate.
- Tool results are bounded and marked as untrusted evidence.
- Citation aliases are request-local and mapped to selected evidence before the existing strict citation validator.
- Final output has an internal-state/tool-leak guard. It catches known forms, not arbitrary topic drift or a model that describes legitimate retrieved passages instead of answering.
- Tool calls and iteration are bounded; tools are read-only.

## Known gaps and acceptance criteria

1. Human-review answer relevance and claim support across concept explanation, mathematical explanation, cross-paper comparison, synthesis, limitation, and abstention cases.
2. Ensure user-task fidelity, no internal JSON/tool narration, and no citation outside request evidence.
3. Keep Agent tools read-only and allowlisted; align tool count with the approved MVP specification.
4. Confirm every answer and tool cycle finishes within its configured deadline. The successful single bounded request is not an SLO or stability rate.

Status: one **VERIFIED — LOCAL** end-to-end Agent pipeline completion with structural citations; semantic quality is **IMPLEMENTED — UNVERIFIED**. Deployed Worker-to-FastAPI behavior was not tested in this mission.
