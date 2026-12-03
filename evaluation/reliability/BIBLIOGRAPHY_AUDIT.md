# Bibliography-Aware Ingestion and Retrieval Audit

Audit date: 2026-12-02. The corpus inspection was read-only. No paper, chunk, embedding, section row, volume, or source PDF was modified. PDF-derived classifications below are estimates; they have not been written into the existing corpus.

## Current corpus and section metadata

| Measurement | Read-only observation |
|---|---:|
| Academic documents | 25 |
| Persisted chunks | 1,012 |
| Pinned 384-dimensional embeddings | 1,012 |
| Existing `paper_sections` rows | 0 |
| Chunks linked to a section | 0 |
| Mounted source PDFs | 27 |
| Database documents with matching mounted-PDF SHA-256 | 25 / 25 |
| PDFs with a detected standalone References/Bibliography heading | 24 / 25 |

The remaining document is **UNKNOWN** for section-boundary purposes; absence of a detected heading does not prove it contains no bibliography. The existing schema already has `paper_sections` and nullable chunk `section_id`; no migration is required for the proposed metadata. The current persisted corpus is still unclassified because no backfill was run.

## Legacy chunk estimate

The original PDFs were compared read-only with stored chunk page provenance and the legacy 350-word / 50-word-overlap segmentation behavior. A heading-based page-range estimate classified the 1,012 existing chunks as:

| Estimated type | Chunks | Share |
|---|---:|---:|
| Main content | 767 | 75.8% |
| Bibliography only | 185 | 18.3% |
| Mixed main content and bibliography | 26 | 2.6% |
| Unknown | 34 | 3.4% |

Three pages had a mismatch between the heading-derived page boundary and legacy chunk/page alignment. Thus 211 chunks (20.8%) are estimated as bibliography-only or mixed, not as a proven exact count of contaminated retrieval records. Mixed chunks need to be split or reviewed before assigning a pure section label.

The highest estimated bibliography-only contributors were:

| Document ID | Bibliography-only / mixed chunks | Estimated reference pages |
|---|---:|---|
| `DOC-1734eb7a27088d2ba8e1` | 12 / 1 | 12–14 |
| `DOC-7ccd6e48393c1f332330` | 12 / 1 | 11–13 |
| `DOC-288cb79206f5d65daee6` | 11 / 1 | 12–14 |
| `DOC-0c11dc8333022e9a1164` | 10 / 1 | 11–13 |
| `DOC-11c38b7ac6160f744ed5` | 10 / 1 | 10–12 |
| `DOC-356dfc59be3c3ff43ec4` | 10 / 1 | 11–13 |
| `DOC-448481058c95c529ca15` | 10 / 1 | 16–18 |
| `DOC-1bf589669e6302bc99f4` | 9 / 1 | 11–13 |

The IDs and aggregates are diagnostic observations, not backfill instructions. The exact per-PDF estimates should be regenerated and reviewed before any data update.

## Retrieval observations

The local pgvector top-15 snapshot for `why role based assignment is important` returned pages preceding the detected References heading for its first 15 results. The BGRA++ paper named in the owner-provided answer was rank 12 in that snapshot. Its References heading was detected at page 14, while the displayed answer citations point to pages 1–2. This makes bibliography-only retrieval an unlikely explanation for that specific sample; it does not establish that those pages semantically support the displayed claims.

Other exploratory queries had likely bibliography-boundary candidates, pending exact mixed-chunk review:

- `What is E-CARGO?` included a page 11 chunk candidate from a paper whose References heading starts on page 10.
- `Explain the difference between GRA and GMRA.` included a page 12 candidate from a paper whose References heading also starts on page 12.
- `What is Role-Based Collaboration (RBC)?` included candidates on pages where the References heading begins.

These are boundary-risk observations based on page ranges; they are not verified pure bibliography chunks. The section-aware filter must preserve unlinked or ambiguous legacy chunks as `UNKNOWN` until an explicitly reviewed backfill is authorized.

## Implementation and safety status

Local code now detects high-confidence standalone bibliography headings using layout/style and reference-entry signals, carries page and section metadata into newly ingested PDFs, avoids chunks that straddle a detected section boundary, and excludes only persisted `References`/equivalent section headings from normal semantic retrieval. Explicit bibliography questions can include those sections. Null/unlinked chunks remain retrievable and are marked `UNKNOWN`.

This code does not backfill the 25 existing documents, re-embed data, modify table definitions, or change stored academic content. New ingestion behavior is **IMPLEMENTED — UNVERIFIED** until the deterministic regression suite runs in the supported Python environment. A dry-run inventory, original-PDF cross-check, mixed-boundary review, backup, rollback plan, and owner authorization remain required before classifying existing rows.

## Method and limitations

- The inventory used read-only database queries and SHA-256 comparison. No chunk excerpts or confidential document contents are included here.
- Heading boundaries were detected from extracted PDF text/layout. Scanned PDFs, unusual typography, split headings, OCR errors, and multi-column reading order can still produce false positives or misses.
- The legacy page-range estimate is conservative but cannot identify exact mixed chunk text without examining chunk/PDF boundaries. Three page mismatch cases remain unresolved.
- Retrieval results are snapshots from current stored vectors, not a quality evaluation. No relevance labels or claim-support judgments were added.
- Before a backfill, generate a dry-run CSV with document/chunk IDs, predicted section, page, confidence, and reason codes; report aggregate counts only; manually review low-confidence and mixed cases; then back up and update rows transactionally with a rollback checkpoint.
