# Foundational Book Coverage Audit

**Audit mode:** read-only PDF/database comparison
**Document:** user-provided Haibin Zhu, *E-CARGO and Role-Based Collaboration* (2021)
**Status:** page/chunk/vector coverage verified locally; definition and mathematical fidelity remain unverified

## Coverage snapshot

| Measure | Observed result |
|---|---:|
| PDF physical pages | 389 |
| Stored database page count | 389 |
| Pages with indexed chunks | 389 / 389 |
| Pages with at least 40 extracted characters | 388 |
| Text-bearing pages with chunks | 388 / 388 |
| Book chunks | 675 |
| Book embeddings | 675 / 675 |
| Chunks without an embedding | 0 |
| Median unique-word overlap, extracted page text vs stored page chunks | 1.00 |
| Pages below 0.50 overlap | 0 |

The PDF SHA-256 matched the database content hash. A corpus-wide read-only fingerprint was identical before and after evaluation: 26 documents, 1,687 chunks, 1,687 embeddings, two section records, fingerprint `26abd9812a08b81efc0d59da75d04880aba03c97a87b48848099c5119c164840`. This supports that the audit and bounded inference did not alter academic records or vectors.

The overlap score is a token-coverage proxy. It does not verify reading order, equations, tables, footnotes, exact wording, OCR accuracy, or page-to-chunk semantic completeness. A page may be represented by one or more chunks without its formula being faithfully extracted.

## Bibliography boundary and page-number caveat

The stored section classifier identifies physical PDF pages 1–365 as main content and pages 365–389 as bibliography; the bibliography section contains 40 chunks and 40 embeddings over 25 physical pages. The first bibliography chunk has no printed page label.

The user's “references from page 341 onward” may refer to printed pagination. The available stored metadata cannot map printed page 341 to a physical PDF page. Physical pages 341–364 are currently classified as main content; they must not be relabeled as references based on physical-page arithmetic. Printed-page boundary: **UNVERIFIED**. No section, chunk, or vector was rewritten in this audit.

## Definition coverage sampling

The read-only script selected 30 page candidates (page-spread and lexical-cue sampling); all are marked `UNVERIFIED`. It counted 302 physical pages containing a broad automatic definition/concept cue. This is not a count of formal definitions. The sample was not visually checked against rendered PDF pages or manually labeled as a set of definitions, and it does not satisfy a gold-standard 20–30 definition evaluation.

The audit did not establish whether multi-page definitions, numbered definitions, formulas, or theorem statements are fully preserved. Nor did it trace a human-selected set of 20–30 definitions through dense candidates, reranking, context assembly, and answer generation. Do not infer that every definition is retrievable from page coverage alone.

## Failure localization

| Stage | Status | Evidence / limitation |
|---|---|---|
| Original PDF available and page count | Verified locally | 389 pages; file hash agrees with stored hash |
| Text extraction coverage | Partially verified | 388 text-bearing pages represented; token overlap proxy only |
| Chunk/page persistence | Verified locally | All 389 physical pages have chunks; 675 book chunks |
| Embedding persistence | Verified locally | 675 matching local-model embeddings; none missing |
| Heading, formula, table, footnote fidelity | Unverified | No visual/manual inspection of a stratified PDF sample |
| Candidate retrieval for a reviewed definition set | Unverified | No human-labeled gold evidence set |
| Ranking, selection, final context, claim support | Unverified generally | One bounded GMRA query is not a coverage study |

## Next actions and acceptance criteria

1. Have a reviewer inspect the 30 page candidates and choose at least 20 actual definition/technical-content samples spanning chapters, including unnumbered concepts and formulas.
2. Record each sample's physical page, printed page if visible, source chunk IDs, extraction quality, and human relevance judgment in a protected evaluation set.
3. Trace the judged samples through retrieval, selection, final model context, and structural citation provenance without writing to the corpus.
4. Consider re-ingestion only if the review identifies a concrete extraction/chunking defect; prepare a reversible migration plan before any data change.

Full diagnostics contain no copied PDF or passage text and are stored under the Git-ignored `evaluation/results/local-private/` directory. See the [hierarchical retrieval report](../retrieval/HIERARCHICAL_RETRIEVAL_REPORT.md).
