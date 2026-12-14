# Academic Definition Index: Design and Evaluation Status

**Decision:** retain as an evaluation proposal; no definition index has been built or connected to production retrieval.

## Why consider it

Dense retrieval and a bounded definition-aware query route can miss terminology that is expressed through headings, acronym expansions, terminology sections, or multi-chunk explanations. A supplementary index could help locate candidate source passages, but must not become a required dictionary or a gate for other academic questions.

## Candidate record

An evaluation-only record should preserve provenance and uncertainty:

```json
{
  "definition_id": "candidate:<stable-id>",
  "concept": "<reviewable extracted phrase>",
  "aliases": [],
  "document_id": "<persisted document id>",
  "chapter": null,
  "section": null,
  "pdf_pages": [],
  "source_chunk_ids": [],
  "extraction_method": "<rule or reviewer> ",
  "review_status": "UNVERIFIED"
}
```

Candidate extraction should use structural headings, terminology lists, acronym expansions, explicit numbered definitions, and bounded cross-chunk context. General “X is Y” patterns can propose candidates but cannot certify them. A reviewer must validate concept boundaries, aliases, formulas, pages, and whether the text is actually definitional. Retrieved source text remains the evidence; generated summaries are not citations.

## Evidence available so far

The book audit found 302 pages with at least one broad automatic definition/concept cue, but this is a lexical signal, not a definition count. A 30-page spread/cue sample was stored as `UNVERIFIED`; it was not visually or academically reviewed. The audit confirms all pages are chunked and the book's 675 chunks have embeddings, but does not establish definition completeness or ranking quality.

Direct definition retrieval currently uses target-aware dense and lexical candidates with rank fusion and a generic textual cue. It is a retrieval strategy, not a stored index. The 2026-12-10 bounded GMRA request returned one structurally valid citation, but semantic support remains unreviewed.

## Evaluation plan and acceptance criteria

1. Review at least 20 candidate definitions across multiple chapters, including concepts without “defined as,” formulas, acronyms, and spans across chunks.
2. Store reviewer status, exact physical/printed pages, source chunk IDs, and relevance/completeness grades in a protected sidecar.
3. Compare flat dense retrieval, current direct-definition retrieval, and a sidecar-index candidate channel on a topic-isolated holdout.
4. Measure judged evidence Recall@k, definition completeness, page/citation provenance, false candidate rate, retrieval latency, and context size.
5. Accept a prototype only if it improves independently judged retrieval without excluding non-definition evidence or weakening citation validation.

No database schema, corpus rows, vectors, or production route were changed for this proposal. **Current implementation status: NOT IMPLEMENTED.** The dependency is human-reviewed candidate data; next task is candidate review, not index integration.
