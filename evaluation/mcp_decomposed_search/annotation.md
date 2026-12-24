# I1a — independent frozen multi-duty research-question design

**Status:** collection, annotation and data freeze only. No I1 ranking, decomposition strategy,
retrieval method, generated answer, database access, or model call was performed by this annotator.
The question-only file is the only question artifact to provide to a strategy implementer. Keep
qrels, ledger and duplicate-review details in the adjudication environment.

## Scope and preregistration

- Fixed corpus: the same 265 previously screened authorial passages of four CC BY 4.0 articles
  used in E3.1, including the exact E2 passages. The four local PDFs' SHA-256 values matched
  their pinned publisher editions, corpus SHA matched the E3 frozen manifest, and previously
  reconstructed corpus bytes were identical. All rows agree with the source-specific edition
  and license. The annotation is limited to these screened prose excerpts, not every paper page,
  private source, additional download, or broader literature universe. No paper body, PDF, model
  data, or credentials are included.
- Twelve new natural-language English research questions, nine answerable, three controls.
  Five answerable questions entail multiple duties within a single source; four entail duties
  across sources, including one three-source question. Twenty-one required evidence duties and
  28 accepted passage-ID entries were fixed. The control questions concern missing survey
  statistics, absent calibration measurements, and an explicitly unavailable DOI.
- These are provisional sparse designated-support annotations by one reviewer. They are not a
  comprehensive relevance judgment or independently adjudicated expert QA benchmark. Every
  accepted passage was inspected against the task-specific claim before the freeze; every ID
  resolves within the fixed corpus, each alternative set stays within its designated source,
  and an enumeration of just the accepted alternatives confirmed all nine answerable questions
  can meet the three whole-passage/2,400 Unicode-character budget. Feasibility is an annotation
  property only, not an available retrieval policy or measured result.

## Frozen artifacts and access boundaries

| File | Intended audience |
| --- | --- |
| `frozen/questions.jsonl` | Method developer; only `id` and `question` |
| `frozen/qrels.jsonl` | Evaluation scorer; `id`, answerable, category, grouped IDs, locked sources, note |
| `frozen/annotation-ledger.jsonl` | Independent adjudicator; per-duty acceptance criteria, ID alternatives and source lock |
| `frozen/near-duplicate-audit.json` | Independent adjudicator; prior query file hashes and overlap diagnostics |
| `frozen/manifest.json` | Freeze audit; exact corpus/metadata/source and file hashes, counts, budgets |

Do not share the annotations or adjudication notes with the strategy developer. Do not revise
selected questions, category assignments, acceptable alternatives, or scoring after observing
I1 outputs. If a subsequently inspected passage is independently found to supply the exact
claim but not listed in a frozen group, the official run retains its original score; a
separate blinded adjudication and a separately versioned sensitivity analysis may document
the alternative. That process is not part of this collection.

## Scoring contract

- Predeclared descriptive endpoints: complete designated group coverage at **3** and **5**
  unique returned result IDs, group coverage (numerator of distinct satisfied duties), and
  complete coverage after rank-ordered whole-passage packing with at most 3 passages and
  2,400 Unicode characters from the same top 5. At most 5 unique fetches per question and
  no padding with extra results; same constraints for every method. Report ranks and packed
  IDs separately, and both same-source and cross-source denominators.
- Completeness on an answerable item is strict conjunction: every required group must be
  represented by at least one eligible exact passage ID in the evaluated result set.
  Alternatives inside each group are logical OR. Duplicating a passage or citing several
  alternatives cannot compensate for a missing duty or increase its credit. Partial support,
  lexical relevance, citation count and a headline hit are not complete coverage. A passage
  could satisfy multiple duties only if explicitly listed in each relevant group; no such
  cross-credit may be inferred from topic overlap.
- The local corpus ID is the frozen ID from the metadata, not an invented semantic identifier.
  The service's corresponding content-hashed evidence identifier must be joined to that
  metadata row using verified edition, page, locator and text digest; validate each actual
  fetch matches the pinned metadata and excerpt. Never use just the article title, DOI,
  another edition, page-adjacent passage, under-specified quotation, a different source
  asserting a similar fact, or an unsupported source citation as a substitute. The source
  key and equivalent passage set in the ledger define each duty. A cross-paper question
  cannot be satisfied by extra passages from only one source. Different-source agreement
  may be interesting but is not interchangeable evidence for a source-specific question.
  The entire question's source list is evaluation metadata, not a query restriction given
  to a strategy; explicit source/DOI restrictions naturally expressed in the question
  must still be respected.
- Controls have empty groups and no positive completeness score; do **not** count their
  empty conjunction as a success. Their result counts and any absent-source filtering
  can be reported separately. An exact unavailable DOI has no eligible candidate. A
  topical control can legitimately retrieve a related limitation passage but does not
  obtain the requested measurements. The ledger describes why the required evidence is
  absent from this fixed universe. Do not infer genuine nonexistence of an external
  measurement from exclusion. Do not claim answer/refusal correctness without an actual
  answer and independent semantic review.
- Denominator: 9 answerable questions, 21 duties, strata 5 same-paper and 4 cross-paper.
  Three controls are excluded from the answerable/group denominator. Use paired per-item
  differences and raw counts; this tiny purposeful sample does not establish population
  statistical significance or a product default change.

## Prior-question overlap screen and independence

All 55 prior E2/E3 question texts were read before finalizing the freeze. No prior question
text was copied verbatim. The lexical review used case-insensitive alphanumeric token-set
Jaccard and character SequenceMatcher over the complete question text, plus a manual
claim/scope overlap check. Maximum old-question Jaccard across the nine answerable new
questions is 0.1875; maximum across all 12 is 0.2105 (the deliberately absent DOI control
against earlier absent-source control); maximum character sequence similarity is 0.3991.
These are descriptive lexical heuristics, not independent semantic-equivalence metrics.
The ledger documents meaningful overlap where an old individual duty appears in a new
comparison (e.g. maintenance satisfaction scale), while the new question requires a
distinct source-specific joint conclusion. Existing passage reuse is intentional fixed-corpus
evaluation, not evidence of question independence. No full old ranking or I1 output was
required for the annotations. This is a new held-off **question set** within previously used
articles, not a new-corpus or independent expert-labelled test. The author reviewed the
question text, supporting prose, metadata and alternatives, but did not design or run an I1
retrieval method. Independent reviewer checking the paraphrased duty-to-source pairs is
still needed before making strong conclusions.

## Freeze verification

Check each file against the exact hashes in `frozen/manifest.json`. The question-only
and separate qrels SHA-256 values at freeze were:

```
0c1d077ea89e022330fe367b3ebf8c41e2a5c7a621ff2a5d462581265ce3e712  questions.jsonl
66fca1e12bcb7431f9c1c789f18bf20aa321f20150a30919cbd6ab7fed41a534  qrels.jsonl
```

The four exact publisher edition hashes and prior metadata reconstruct procedure are retained
in [E3 frozen fixture documentation](../mcp_multisource_retrieval/frozen/README.md).
