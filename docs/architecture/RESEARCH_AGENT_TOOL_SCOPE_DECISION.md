# Research Agent Tool Scope Decision

**Decision status: pending project-owner approval.** This document records the discrepancy; it does not change the governing two-tool MVP rule or silently remove existing operations.

## Current implementation

`backend/app/rag/agent.py` exposes five bounded, read-only operations through a server-side allowlist:

| Operation | Input schema and bounds | Output contract | Scope and functional overlap |
|---|---|---|---|
| `search_papers` | `query` (1–500 chars), `top_k` (1–20, default 5), optional `document_ids` (1–20 persisted IDs/aliases) | `ResearchSearchResponse`: chunk results with document/chunk IDs, physical page, text, similarity, content type, and rights label | Dense or definition-aware pgvector search. Main evidence-discovery operation; overlaps with `read_chunks` when a document is already known. |
| `list_papers` | `page` ≥1, `page_size` 1–100 (default 20) | `ResearchDocumentPage`: metadata, page count, indexing status, chunk/embedding counts | Paginated catalog metadata. Overlaps with `get_document` for discovery; does not return arbitrary paths or SQL. |
| `get_document` | One persisted `document_id` or request-local alias (1–32 chars) | `ResearchDocument`: persisted bibliographic metadata and indexing completeness | Single-document metadata lookup; narrower than `list_papers`. |
| `read_chunks` | Document ID, `pagination_page` ≥1, `page_size` 1–100 (default 20) | `ResearchChunkPage`: persisted chunks with chunk index, physical PDF page, text, content type, rights | Ordered chunk browsing for a known paper. Pagination page is not a physical PDF page; overlaps with search/page-context reading. |
| `get_page_context` | Document ID and `pdf_page_number` within persisted page count | `ResearchPageContext`: indexed chunks for that page and an explicit incomplete-original-page marker | Physical-page inspection from indexed chunks only; it cannot reconstruct the original complete PDF page. |

### Execution, authorization, and read-only boundary

- The model does not select arbitrary functions. `BoundedResearchAgent` accepts only the five server-listed names and validates each argument with a strict Pydantic schema (`extra="forbid"`). The operation dispatcher calls the corresponding `ResearchTools` method.
- All five methods issue bounded ORM `SELECT` operations against the shared academic corpus. They do not expose filesystem paths, arbitrary SQL, document ingestion, writes, code execution, or solver operations. Read-only is a property of the implemented operations; the tool session itself is not marked PostgreSQL `READ ONLY`.
- The outer API route supplies the request's database session. Hosted route authentication is enforced at the Cloudflare Worker/Access boundary; the local API binds to loopback. The tool layer has no per-user/per-project document ACL, so corpus visibility is shared by design.
- Current Compose Agent deadline is 90 seconds, maximum 5 tool calls, 8 steps, 15 evidence items, and 20,000 tool-result characters. A provider request may be shorter; tool methods have no separately configured SQL statement timeout. Search itself bounds `top_k` at 20, document filters at 20, page size at 100, and query length at 500 characters.
- The Phase 2.1 pilot temporarily set the whole Agent/provider deadline to 45 seconds and output to 256 tokens, then restored the existing 90-second Agent, 120-second Ollama, and 1,024-token output settings. PostgreSQL remained unchanged.

`AGENTS.md` and the project Skill describe a two-tool MVP (`search_papers`, `get_paper_section`). That two-tool interface is not the current runtime implementation. Existing aliases and citations are request-scoped and validated against persisted evidence. No tool can issue arbitrary SQL, read a user-supplied filesystem path, or execute code.

## Options

| Option | Benefits | Costs and risks | Governance impact |
|---|---|---|---|
| **A. Retain five operations** | Supports search, navigation, bounded page inspection, and paper metadata; existing implementation and traces remain compatible. | More actions for the model to choose; more schema and regression surface; potential extra calls and latency. | Requires owner to update the two-tool MVP rule and Skill after reviewing each operation. |
| **B. Restore a strict two-tool MVP** | Smaller action space and simpler evaluation; closely matches current governance text. | Requires defining `get_paper_section` semantics and migrating clients/tests/traces; may remove current navigation/page functionality. | Preserves the written two-tool scope, but removal still needs approval and a migration plan. |
| **C. Capability-controlled subset** | A server-side profile can expose only approved tools per mode/model/experiment, enabling staged comparison. | Adds configuration and more combinations to evaluate; every subset becomes part of the reproducibility fingerprint. | Keeps current operations available while making deployment scope explicit; still needs owner approval of allowed subsets. |

## Evaluation criteria before choosing

Compare the options on answer relevance, citation validity, source discoverability, number of provider calls, completion rate, latency, invalid-action rate, and regression burden. Use the same reviewed questions, corpus, model, and scoring protocol. Keep held-out cases untouched during iteration. Do not infer a preferred option from the current unreviewed candidate matrix.

## Current pilot usage evidence — 2026-12-15

Five pilot questions were run once each through Research Agent with local `qwen3:4b`. The traces contained
five `search_papers` calls and five final events; no `invalid_action` event occurred in this small sample.
The five calls selected 24 evidence items in total, returned six structurally valid citations and zero
structurally invalid citations, and averaged 3.8 seconds end-to-end (maximum 6.7 seconds for the Agent; the
15.4-second maximum across the entire pilot was a Literature RAG request).
These are unreviewed execution observations; they do not establish which tool architecture is more accurate,
whether every tool is needed, or whether citations support the claims.

## Current action

No tool was added or removed in Phase 2.1. The provider-neutral wrapper retains the existing five-action schema. The owner must choose A, B, or C before updating the governing MVP documentation or declaring the scope discrepancy resolved.
