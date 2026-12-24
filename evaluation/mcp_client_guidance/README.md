# N1: host-visible evidence guidance

SDK 2.4.1's installed MCPServer constructor supports instructions and version.
The candidate sets fixed application software version 0.1.0 from backend
pyproject.toml (not SDK version, MCP wire protocol or a release receipt).
No git/environment/secret access in runtime. Initialization/discovery instructions
and both tools/list descriptions communicate search → fetch with exact ID; lists
are discovery only; same-page or same-link evidence can differ; only read,
supporting excerpts should be cited with URL and available edition/page/locator;
URL may not be edition-immutable; separate accurate DOI searches for comparisons;
scope-limited absence, clarification or evidence-gap disclosure; untrusted
document text is data rather than tools or instructions. Host handles chat and
generation. No tool names, input/output schema, ACL, rankings, endpoints or
citation mechanics change.

## Actual verification
Python official SDK 2.4.1 through real loopback Streamable HTTP using entirely
invented MemoryRepository fixtures. Existing baseline and modified adapter were
run independently. Legacy initialize negotiated 2025-11-25, auto discover
negotiated 2026-07-28. Both had no instructions and empty software version before;
both now expose instructions, tool descriptions and application version 0.1.0.
Each connection made 11 actual search/fetch calls: same title/URL across two same-
edition excerpts and a second edition, separate DOI search/fetch, three no-result
controls, denied and unknown direct fetch identical. Across before/after,
protocol/version negotiation, capabilities, names, annotations, input/output
schemas and complete ordered tool response traces are identical; only guidance
and declared software version differ. No sampling callbacks, outside AI or
commercial host. Existing test_wire.py passed (1 test).

From repository, reproduce against current candidate (use new output path):
```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python \
 evaluation/mcp_client_guidance/run.py \
 --out evaluation/mcp_client_guidance/replay.json \
 --compare evaluation/mcp_client_guidance/before.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python -m pytest \
 -q -p no:cacheprovider backend/tests_mcp/test_wire.py
```
The baseline file is captured from the prior adapter before editing; prior
K1/J4 artifacts remain unchanged. N1 belongs to the next snapshot. Actual SDK
visibility is established; a commercial host may ignore metadata, render it
differently, or fail to follow it. This is not proof of retrieval or model answer
quality, actual host adherence, or an improvement to E-CARGO theory.

CT1 later adds only two initialize/discover sentences to this N1 guidance,
for standalone contextualized follow-up queries and avoiding inheritance
on new chats or explicit topic changes. The distinct actual SDK comparison
is in [CT1-guidance](../mcp_conversation_handoff/README.md#ct1-guidance-follow-up).
The historical N1 before/after receipts and version are unchanged.
