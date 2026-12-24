# R1 — blinded scoped-query pair protocol (pre-ranking freeze)

This is a different experiment from P1. Test whether, **after** a caller-authorized
single explicit source has been resolved, using the semantic query without that
identifier's verified syntax changes evidence selection under the same source,
method, and budget. Do not change the production default, combine this with
P1 results or optimize on P1 scores. No question writer has inspected the 315
approved passage bodies, P1 annotations/output scores or any R1 candidate ranking.
Question quality and answerability will be judged separately by an independent
annotator blinded to both retrieval conditions. This freeze does not contain gold
passage IDs, answer keys, support claims, or scores.

## Inputs and independent families

- Sixteen independent English question families across the five already verified
  CC BY 4.0 pinned articles: AGRA 3, construction training 3, privacy service
  selection 3, maintenance scheduling 3, edge-cloud offloading 4. No formulas.
  Themes cover modeling assumptions, what a claimed experiment actually supports,
  narrow vs broad application scope, modeling/solver roles and practical contexts.
  Questions were authored from public title/abstract bibliographic context and
  hypothetical research needs, not by inspecting actual eligible passages.
  Publisher search snippets can include extra body fragments, which were not used
  for passage selection or support annotation; no local real passage or ranking
  file was opened during this question-authoring task. No question is asserted
  to be answerable from the fixed release set merely because the title/abstract
  suggests its research topic.
- Each family has the identical literal core sentence in two explicit source
  packaging forms: A = `DOI <doi>\n<core>`, B =
  `<core> (https://doi.org/<doi>).` A uses canonical bare DOI label, B is a
  sentence-end resolver URL with ordinary wrapping/punctuation. The 32
  resulting query strings are **16** independent semantic units, not 32
  independent samples. All are below the existing 512-character bound.
- `queries.jsonl` alone is the strategy/developer question file; strict keys
  `id`, `question`. `families.jsonl` stores the paired core, source and authoring
  rationale for the separate annotator/evaluator. Do not feed the pre-written core
  as an oracle to the candidate. The source syntax must actually be recognized
  from the raw query, and the stripped text must be produced by the proposed
  implementation rather than from a family-ID lookup table.
- Old question **texts only**: 27 E2, 28 E3, 12 I1, 12 P1 (79 total).
  Manual meaning/scope comparison plus token-set Jaccard and character sequence
  similarity on the core, not wrappers. No prior question copied verbatim.
  Maximum prior lexical Jaccard 0.2424, maximum character sequence ratio 0.4464,
  maximum within-R1 cross-family Jaccard 0.1667. These measures are descriptive
  checks, not proof of semantic uniqueness. Manual annotations record why an old
  overlapping general topic is not the same research question, without reading
  earlier labels or answers. No data or corpus change is made.
- Public bibliographic context: [AGRA](https://www.mdpi.com/2076-3417/16/20/10298),
  [training](https://www.mdpi.com/2075-5309/13/2/482),
  [privacy](https://www.mdpi.com/2227-7390/10/10/1675),
  [maintenance](https://www.mdpi.com/2076-3417/13/22/12483),
  [offloading](https://www.mdpi.com/2079-9292/13/2/313).
  Their exact approved edition scope is the prior frozen metadata identified
  by SHA-256 `ee19dec9ea745bdd83749e74f24c3bd731766316ed8e6e02efa0545e1ee6de3c`.
  This reference is bibliographic only. This fixture must be separately
  authorized as benchmark-to-self; it is not a human-reviewed production
  release or permission to transmit to an external AI host.

## Fixed paired comparison contract

- Both conditions receive **the exact same original wrapped question**.
  Baseline ranks that unchanged query with the existing implementation.
  Candidate may remove only the source-marker syntax that actually
  resolved to one caller-authorized exact source: the corresponding DOI,
  its recognized resolver URL, attached DOI label and syntactic wrappers.
  No new keywords, question rewriting, source name injection, synonym list,
  extra search, decomposition, model-generated query or answer. Preserve
  semantic words, qualifiers and punctuation that are not part of the
  recognized citation syntax. Do not strip semantic quotation or negation
  content. No access to prewritten cores inside the actual method.
- The raw, unmodified query determines identifier recognition, literal-first
  resolution, visibility, ACL, export and edition eligibility. Only **after**
  one authorized source is selected may the candidate alter the local ranking
  query. The source-filtered authorized candidate ID set must remain identical
  in baseline and candidate. Both receive the same per-request snapshot,
  cap, reader, corpus and encoder profile; no global prefilter ranking or
  source fallback. Do not normalize a query to evade otherwise missing
  authorization, distinct identifier guidance, invalid input, capacity failure
  or a nonexistent source. Ranker calls must remain confined to authorized
  selected-source excerpts. If that invariant cannot be established, mark
  the condition invalid and record the functional failure; do not score it
  as a valid quality result, cherry-pick surviving pairs, or silently exclude
  it from the overall coverage report. Report the number of rejected/invalid
  families and wrappers explicitly.
- Freeze baseline and candidate code/methods before seeing any R1 ranking.
  Each compared retrieval mode must have the same configuration on both sides.
  If evaluating standard BM25, Dense and Hybrid, keep existing title+excerpt+
  identifiers BM25, existing pinned local exact-excerpt cosine encoder
  (official FP32 MiniLM 384 dimensions, 128 tokens, masked mean/L2),
  and equal-weight RRF constant 60 respectively; no new weights/tuning.
  Do not pool scores from different modes. No external provider.
- E3/P1 budget: one search, max five unique returned results and five
  fetches of those exact IDs, retain result ordering, whole-passage packing
  in rank order, max three passages and 2,400 **Unicode characters**;
  skip too-long passages rather than truncate. Same budget per condition
  and family wrapper. No unscoped fallback candidate, no retries or
  parameter changes after rankings are known.
- The independent evaluator must first prepare frozen answerability and
  source-specific evidence duties across the 16 core families without
  seeing the rankings. Use the same evidence criteria for A, B and both
  conditions; wrappers do not alter what evidence is necessary. Preserve
  uncertainty or absence of available support explicitly; do not fabricate
  labels because a question was intentionally natural and source-specific.
  Recommended primary endpoint: paired complete designated evidence coverage
  in packed contexts among independently annotated answerable families,
  comparing within each method. Also report all-duties@5, group coverage,
  and A/B consistency; report family-level results (e.g. both wrappers
  reported descriptively within each family and paired average), rather
  than treating wrappers as independent statistical observations.
  Invalid scope or operational failure rows remain visible in the full
  attempt denominator and separately labeled. Independent reviewer makes
  any alternative-passage or unsupported-evidence judgments before seeing
  ranks; no assessment or scoring code is supplied here. This diagnostic
  cannot prove final answer quality, global RAG improvement or a default
  production change.

## Separate functional controls (18, excluded from evidence-quality score)

See `functional-controls.jsonl` and `synthetic-fixture-contract.json`. These
are not additional academic question families and receive no evidence-quality
score. Pure DOI / resolver or pure synthetic ISBN with no semantic text must
not produce a broad query after identifier stripping; retain the existing
scoped behavior or explicit safe failure. The two synthetic absent/unavailable
comparisons must yield the same result shape without revealing source existence;
two distinct source assertions must yield the same fixed guidance across
known/unknown/other-principal combinations. Same canonical literal repetition
must not be misclassified as different sources. Quoted explicit single source
should remain source-scoped; quoted/negated alternatives must remain
conservative, never silently use the wrong source or fabricate intent.
The single-negation control recognizes a known potential parser limitation:
record the existing baseline outcome without assuming semantic negation
understanding; candidate must not run a stripped query in that ambiguous
case, and no evidence-quality score is allowed. Any such limitation is
reported as a functional behavior, not a quality result.

All ISBN controls use the expressly artificial records in the synthetic
contract, not any actual book or restricted E-CARGO source. No outside
resolver lookup, ISBN catalog access, external user, source regrant or
data transfer. The runner should use the existing protected SDK and isolated
native database with the ordinary authorization controls; the synthetic fixture
allows only its identified principal to search/fetch its own released items.
Do not add tool arguments or weaken authorization to test the candidate.

## Freeze and adjudication boundary

See `manifest.json` for fixed SHA-256 and counts. Provide only the question
file plus this execution protocol to the retrieval implementation team;
the reviewed family ledger and duplicate audit stay with annotation/evaluation.
Functional control fixtures may be shared for separate protocol testing.
No R1 ranking, model call, database operation, test method implementation,
scoring, production edit or result observation was performed by the
question writer.
