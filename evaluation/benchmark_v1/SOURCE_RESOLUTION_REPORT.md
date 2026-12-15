# Candidate Source Resolution Report — Benchmark v1

## Scope and method

The candidate source references were compared read-only with the current PostgreSQL/pgvector corpus. Matching used a normalized title core against persisted source filenames, then checked candidate physical pages against indexed page/chunk metadata. No passage was promoted to gold evidence from title or page similarity alone. Full IDs and page-to-chunk mappings remain in the Git-ignored private review package.

## Findings

- All 39 candidate references point to one matching local book-file record. The match is **CANDIDATE_SOURCE_MATCH**, not an exact bibliographic match: the database has no persisted title, author, or publication year for that record.
- The title/year discrepancy is resolved as two different metadata fields, not as evidence of two editions. Wiley lists Haibin Zhu's *E-CARGO and Role-Based Collaboration: Modeling and Solving Problems in the Complex World* as first published on 27 September 2021, with print ISBN 9781119693062, online ISBN 9781119693123, and DOI 10.1002/9781119693123. The same publisher page states copyright © 2022 IEEE. The supplied PDF copyright page also says © 2022; its 2021 filename and PDF creation date are not publication-date evidence. No distinct edition statement was found in the inspected PDF front matter. The candidate dataset's `publication_year=2022` therefore needs a reviewer correction to 2021 if the field means first publication year; preserve © 2022 separately as copyright metadata. [Wiley publisher record](https://onlinelibrary.wiley.com/doi/book/10.1002/9781119693123)
- 38 of 39 candidate physical-page references have one or more chunks in the indexed book; these map to 70 page-level chunk IDs. One reference has no physical PDF page and remains **PAGE_NOT_VERIFIED**.
- The database has no printed-page labels for the mapped chunks, so printed-page references cannot be independently cross-checked against the index. Wiley's chapter pagination is book pagination; it does not by itself establish a mapping from a local PDF physical page to a printed page.
- None of the 39 candidate reference objects supplies a supporting passage. Therefore, zero candidate claims could be text-matched to source chunks, and zero references are verified as fact-supporting evidence. Every reference remains **HUMAN_REVIEW_REQUIRED**.
- The indexed source has 389 physical PDF pages. All supplied numeric physical pages fall within that range. This validates only the range, not the cited claim or printed-page mapping.
- Candidate evidence labels and GPT-generated reference answers were not used as model evidence. No missing source was ingested, and no paper, section, chunk, embedding, or database volume was changed.

## Reviewer procedure

1. Record the publisher-verified first-publication year (2021) and copyright year (2022) separately. The inspected PDF front matter contains no distinct edition statement; confirm this during review and map printed pages to physical PDF pages.
2. For each candidate evidence ID, inspect the cited physical PDF page and record the printed page separately.
3. Identify the exact source passage and the fact(s) it supports; record the real local document and chunk IDs only after confirming both page and content.
4. Mark evidence as supported, partially supported, unsupported, contradicted, or unverifiable. Keep formulas and definitions pending domain-expert review where needed.
5. Do not treat a matching filename, page, or keyword as proof that the passage supports the candidate answer.

The populated source-resolution worksheet is private at `evaluation/results/local-private/benchmark_v1/review_csv/Source_Resolution.csv`.
