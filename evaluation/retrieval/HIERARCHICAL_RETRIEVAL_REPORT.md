# Hierarchical Retrieval Investigation

**Status:** read-only neighbor-context probe completed; no application integration or quality claim

## Existing structure

The corpus has 1,687 chunks but only two section records, both associated with the Zhu book. The audit found 675 book chunks linked to detected section structure; the remaining 1,012 corpus chunks have no section link. This is insufficient evidence for a general document → chapter → section → paragraph hierarchy across the corpus.

## Probe design

`evaluation/adaptive_rag/hierarchical_probe.py` evaluates a window of one previous/next chunk only when the neighbor has the same document and section as a seed and the section is marked main content. It runs inside a read-only transaction, reports IDs/counts/character totals only, and never changes retrieval behavior or writes to the corpus.

Seven Research Agent post-fix cases supplied 32 seed chunks; 26 seeds had section links. The corpus had 45 unique same-section neighbors available for these cases. The probe found no cross-document or cross-section expansion.

## Context-size result

Across the seven cases, seed text totaled 39,653 characters. Adding every eligible one-chunk neighbor yielded 129,275 characters; the largest per-case expanded context was 37,643 characters versus 7,628 seed characters. Six of seven cases would add context. This demonstrates possible context inflation, not improved evidence completeness. No additional Qwen request was made for the expanded contexts; relevance and answer quality remain unverified.

## Design decision

Do not enable unconditional neighboring-chunk expansion. A future isolated experiment should expand only when a reviewed evidence task identifies a missing parent/definition context, enforce a strict character/token budget, preserve original chunk IDs/pages, and compare against flat retrieval on held-out human judgments. Generated summaries or section labels must remain retrieval metadata, never be represented as original source evidence.

## Acceptance status

- **Implemented:** evaluation-only same-document/same-section neighbor probe.
- **Verified — Local:** read-only execution and counts above; query-level evidence text was not exposed.
- **Unverified:** parent-child completeness, formula fidelity, semantic relevance gains, citation completeness, and cross-document hierarchy.
- **Dependencies:** human-reviewed evidence set; better section metadata for legacy documents; bounded context-budget policy.
- **Next:** annotate candidate definitions, then run one controlled flat-vs-context expansion comparison only on reviewed cases.

See the [book coverage audit](../corpus/BOOK_DEFINITION_COVERAGE_AUDIT.md) and [final report](../adaptive_rag/ADAPTIVE_RAG_FINAL_REPORT.md).
