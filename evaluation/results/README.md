# Evaluation results

Results in this directory are sanitized diagnostics. They may contain test IDs, document/chunk identifiers, counts, statuses, and timings. They must not contain prompts, answer bodies, evidence text, credentials, or private PDF content.

- `bounded-baseline-2026-12-03.json`: one local Literature pipeline request for matrix case A01 with a 30-second deadline and 512-token cap. It returned `answered` in 11,423.51 ms, with 5 retrieved / 2 selected, one structurally valid citation, and zero invalid citations. The answer body was not retained; answer relevance and semantic citation support are therefore unverified.
- `bounded-agent-harness-failure-2026-12-03.json`: first Research Agent evaluation attempt ended as a sanitized `TypeError`. Source inspection found a confirmed mismatch in the timing wrapper's parameter name (`search_query`) versus `ResearchTools.search_papers(query=...)`. This was an evaluation-runner defect; it did not establish a Research Agent failure.
- `bounded-agent-baseline-2026-12-03.json` and `.csv`: one corrected Research Agent run returned `answered` in 14,909.23 ms, made one tool call, returned five evidence items and five structurally valid citations, with zero structurally invalid citations. The answer body was not retained; relevance and semantic source support remain unverified. CSV contains allowlisted metrics only.

These artifacts have no human-reviewed relevance labels. Do not derive scientific accuracy claims from these single diagnostic requests.
