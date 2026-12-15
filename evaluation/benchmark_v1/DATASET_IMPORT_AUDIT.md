# Dataset Import Audit — Candidate v1

These files remain candidate evaluation material, not validated academic ground truth. No answer, passage, or corpus record is reproduced here.

## Source fingerprints

- JSON file: `ecargo_benchmark.json`; 109,487 bytes; SHA-256 `31abcbc32d451e2dd4fb7902d73ea2336195426440b762ac4f53df0cb2cb9a00`.
- Markdown file: `ecargo_benchmark_reference.md`; 79,092 bytes; SHA-256 `8c299936629c66bcab841aecc42e23f2bd2358b5ba408ba777fea6bd6ae66b20`.
- Full local source paths are recorded only in the Git-ignored import manifest; dataset version: `1.0-candidate`; declared status: `PENDING_HUMAN_REVIEW`.

## Structure and distributions

- Questions: 30; Markdown records: 30; required-field import validation: passed for all 30 records.
- Categories: `{"Advantages, Limitations, and Critical Analysis": 3, "Conceptual and Cross-Method Comparisons": 4, "Examples and Practical Applications": 4, "Fundamental Definitions": 6, "Goals and Theoretical Objectives": 3, "Insufficient-Evidence and Unanswerable Questions": 3, "Mathematical Formulations and Constraints": 5, "Source-Specific Knowledge": 2}`.
- Difficulty: `{"Advanced": 8, "Basic": 10, "Intermediate": 12}`; language: `{"EN": 26, "ZH": 4}`.
- Original splits: `{"development": 15, "heldout_test": 10, "pilot": 5}`.
- Candidate answerability: `{"ANSWERABLE": 26, "PARTIALLY_ANSWERABLE": 2, "UNANSWERABLE": 1, "UNCERTAIN": 1}`.
- Source verification labels: `{"SOURCE_IDENTIFIED_BUT_NOT_VERIFIED": 1, "SOURCE_UNKNOWN": 1, "SOURCE_VERIFIED": 28}`; human-review labels: `{"PENDING_HUMAN_REVIEW": 30}`.
- All 30 source answers are retained as candidate-only; `answerability_verified=true`: 0; source `SOURCE_VERIFIED` labels: 28 (not independently promoted to verified by this import).

## JSON/Markdown comparison

- Missing Markdown IDs: 0; extra Markdown IDs: 0.
- Scalar-field mismatch groups: `{}`.
- Evidence-ID mismatch questions: []; fact-ID mismatch questions: [].
- Required-fact text mismatches: []; optional-fact mismatches: []; evidence-page mismatches: [].
- Candidate evidence title/printed-page mismatches: []; mathematical notation mismatches: [].
- Target-concept/requested-aspect mismatches: [].
- Markdown scalar fields absent: `{}`.
- The original JSON remains the import source; Markdown discrepancies, if any, remain separately preserved and are not silently resolved.

## Quality and leakage checks

- Duplicate IDs: 0; duplicate question strings: 0; invalid candidate physical pages against the indexed book's 389-page count: 0.
- Candidate evidence references: 39; candidate supporting-passage text included: 0.
- Cross-split near-duplicate pairs at Jaccard >= 0.82: 0. This lexical screen does not establish independence or leakage by itself.
- Historical regression overlap matches: 5. These questions remain in the five-question pilot, so the pilot is not independent of the existing regression set and reviewers may recognize prior cases. Do not use these cases as unbiased comparative evidence; review and replace/reassign them before a confirmatory pilot. The proposed split map is a separate private artifact; original split labels are retained.
- Topic overlap across splits remains a review concern because conceptually related E-CARGO questions can share terms without being duplicates. No split has been rewritten in the source data.

## Read-only source resolution summary

- Current corpus snapshot: 26 documents, 1687 chunks, 1687 embeddings; fingerprint `5b975f4c3ea94c0524b2881d978d224df76c181ea8362851e61c441fc33c3093`.
- Candidate references resolved to one book-file candidate: 39/39.
- Candidate pages with indexed chunks: 38; unverified page references: 1.
- Exact normalized passage matches: 0; each reference remains `HUMAN_REVIEW_REQUIRED` because the candidate data contains no source passage text and bibliographic fields are incomplete.
- Matched document/chunk identifiers and per-question page statuses are kept in the Git-ignored source-resolution artifact. No missing paper was ingested and no corpus row/vector was changed.

## Review limitations and priorities

1. Verify candidate source identity, edition/year, author, physical PDF page, printed page, and the source passage against the original PDF. Current filename matching is only a candidate record match: the database lacks bibliographic metadata for an exact identity check.
2. Independently confirm each required fact and answerability label; the supplied `SOURCE_VERIFIED` and answerability fields remain candidate claims.
3. Review every mathematical expression and formula visually against the PDF; no formula has expert approval.
4. Review the unreferenced/unanswerable case and references without a physical-page mapping; do not score missing corpus support as system error.
5. Confirm historical and topic-group split separation before any held-out evaluation. The held-out split was not executed.

## Private artifact locations

Full path, original copies, normalized records, source-resolution IDs, split proposal, and populated reviewer CSV package are stored under `evaluation/results/local-private/benchmark_v1/` and excluded from Git.
