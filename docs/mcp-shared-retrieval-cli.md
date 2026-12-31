# One evidence retrieval engine, multiple client interfaces

The user's goal is to access E-CARGO from their own AI without running Qwen
or paying a second model provider. CLI and MCP are not competing retrieval
algorithms. MCP is the protocol; CLI can be one client (native Codex already
uses MCP). ChatGPT, Claude and other compatible hosts can use the same
remote MCP tools after their actual entitlement/OAuth checks.

## Existing code and boundaries

| Path | Ranking and evidence representation | Authorization |
|---|---|---|
| Local standalone CLI / STDIO | `stdio_pack.PackRepository` → `EvidenceService` (BM25); `mcp_adapter` | Explicit reviewed local pack + principal; source and item release flags and hash/provenance checked on every call |
| Invite-only remote MCP | `invited_cf_access.Service.search` builds authorized snapshot → same `EvidenceService` (BM25) | Verified edge identity, SQLite per recipient release, expiry, discovery/replay, fetch/character budgets and revocation checked in each transaction |
| Owner and managed MCP | `owner_private_scope`, managed candidate runtime and `EvidenceService`; private or SQL scoped repository | Independently reviewed owner/recipient policy, exact evidence IDs and authority; not available to invited path |
| Existing Research Copilot | `ResearchTools.search_papers`, semantic / definition-aware SQL chunk retrieval, RAG orchestration and generation | Separate owner-managed corpus and web app authorization; full private chunks are not transferable reviewed excerpts |

Do **not** replace the invite fetch transaction with plain `EvidenceService.fetch`:
it would lose discovery, replay and lifetime budget checks. Do not expose the
Research Copilot SQL repository or `/ask` as a convenient MCP shortcut. A
future common ranking kernel can consume only the already authorized and
reviewed evidence snapshot; private/full-chunk web ranking and invited excerpt
ranking should remain distinct evaluations. This code review found the current
shared BM25 implementation already avoids needless duplicative indexing.
No need for a ranking-engine rewrite merely to offer another client.

## Additive developer client

`scripts/query_mcp_evidence_json.py` is a read-only source developer diagnostic.
It starts the existing official-SDK local STDIO module with an explicitly
provided, separately approved absolute pack and principal. Defaults to listing
only; optional selection 1–5 fetches exactly one returned ID. It returns
machine-readable JSON including exact provenance and explicit status, **not a
generated answer**, does not automatically retry or infer rights, and does
not read a DB or build an export pack. No arbitrary remote URL, shell command,
credential or auth assertion option is accepted from the command line.

```
python -B scripts/query_mcp_evidence_json.py --pack /absolute/approved-local-pack.json --principal approved-local-principal --query "role assignment" --select 0
```

The reusable `read_once(client,query,selection)` function works with an
already authenticated official MCP Client via STDIO or Streamable HTTP.
For real remote use, keep native host's OAuth login and the exact public
MCP endpoint; this diagnostic does not reimplement browser OAuth or issue
credentials. Do not export the invited DB into local CLI packs. No actual
pack is automatically created by the diagnostic.

## Actual public test

D released data (7 works,317 excerpts); two synthetic identities and
independently constructed scoped local test packs, no real invitation export.
Eight actual CLI subprocesses and seven official SDK HTTP read operations
with byte-equivalent JSON values on seven comparisons. Two fetched passages
matched exact evidence data and citations, the lexical list had identical
order, three visible-scope misses/no-hit, independent withdrawal and wrong
principal controls passed. Existing remote discovery/replay/expiry and
budgets remain separate: STDIO local pack is not equivalent to lifetime
remote accounting. Six rights controls including denied remote same-session
fetch after withdrawal. No model, real users or live backend changed.
