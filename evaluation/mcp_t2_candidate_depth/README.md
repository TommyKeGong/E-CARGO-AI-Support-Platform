# T2 candidate-depth question freeze and preliminary source/pool screen

A separate question bank authored from six exact local publisher research
fixtures, frozen before constructing these candidate qrels and before observing
any T2 retrieval results. It is **not** a duplicate-routed P1/P2/R1/I1/E2/E3
question set, human or professor gold, or a performance result. Previous
question texts were consulted only to avoid same semantic families, not to
change prior benchmarks. Questions are English, conceptual and non-equation;
some scientific comparators request published numerical trends or discuss a
condition described alongside the paper's formulas, but a response need not
reproduce a formula. Controls request explicitly bounded missing measurements.

- questions-frozen.jsonl: 14 independently worded topic families (12
  source-answerable candidates +2 scoped insufficient controls). Six papers:
  two AGRA, one construction training, two privacy-aware composition, two
  maintenance, three edge-cloud offloading, two GMRACCF; controls offloading
  and privacy. Question-text SHA
  56e57aa525074702ccedf1d5189fd6c30e17f38eed77187637ed6ef4c77e4fef.
- qrels-candidate.json: exact source and approved-pool metadata-only targets
  created by the question author after the question text freeze. SHA
  001d0f70f60587b5938df7e3978e745946d6a69084ace77860ff185521695171.
  This file is a **draft reviewer candidate**. An independent reviewer should
  assess the frozen questions directly against the source and approved spans
  without seeing the candidate labels or ranking, then reconcile disagreements
  before execution is scored. Do not use this draft to tune retrieval.
- reconstruction-receipt.json: exact version and range SHA checking, **not**
  independent semantic adjudication.

## Source versus approved-pool feasibility (candidate labels, not retrieved results)

The local six-paper approval fixture has 384 exact reviewed excerpts:
315 from the earlier five-paper metadata scope and 69 separately reviewed
GMRACCF excerpts. The 69-span pool is distinct from the P2 question-specific
18-spans proof file. No new source or snippet is admitted because a T2 answer
requires it. This is a local simulated-principal benchmark with previously
reviewed publisher source rights, not an authorization to expose documents
or metadata to external AI users or to deploy the corpus. Bibliographic
metadata, verified publisher source URL and source artifact hashes are in
the qrels file. No source PDF/prose is stored here.

Source review identifies 23 designated claim groups across the 12 candidate
answerable questions. The two insufficient controls each have one unestablished
measurement target (no source group complete). For candidate initial review,
the approved 384 excerpts provide complete evidence for 9 of the 23
source-answerable claim groups. Four complete-source families also have all
targets available in the pool under the same three-span/2400-codepoint budget:
T201, T202, T206, T210. Two families are partly supported in the approved pool
(T203, T207), and six source-answerable families have no fully satisfied target
group in the approved excerpt pool (T204, T205, T208, T209, T211, T212).
This is a structural limitation of the fixed approved corpus and the draft
strict targets, not a TopK retrieval failure. It is deliberately retained
rather than choosing only pool-supported questions. T210 requires the union of
up to three individually complementary pool excerpts; the others need one or
two. Pool-oracle analysis uses AND within support alternatives and OR across
alternative sets; no complete alternative means not supported. Zero groups
available is not vacuous question success.

Given the small pool-complete count, any candidate-depth retrieval result
needs two clearly separated denominators: all 12 source-answerable families
and the independently adjudicated pool-answerable subset. A later benchmark
can expand independently reviewed evidence/coverage with a new frozen
version, not silently revise this test. No generalized RAG or E-CARGO
superiority claim.

## Reproduce metadata validation

Supply the exact local publisher editions; no new source download/model needed.
From repo root:

```bash
python evaluation/mcp_t2_candidate_depth/verify.py \
  --agra /private/agra.pdf --training /private/training.pdf \
  --privacy /private/privacy.pdf --maintenance /private/maintenance.pdf \
  --offload /private/offload-v2.pdf --gmraccf /private/gmraccf.pdf
```

Checks both original approved metadata files, six PDF SHA and physical page
counts, every approved excerpt SHA, every referenced approved/source-only range
SHA, and question/group source pairing using pypdf 6.21.4 NFKC, line-hyphen and
whitespace normalization. Source-only ranges locate a premise in the source
paper for audit, **not** a permission to include that body in the approved
candidate pool. Some range records identify displayed-condition context
involving mathematical notation; text is never emitted, and no formula
reproduction is requested. Physical page numbering and GMRACCF printed page
numbers are kept separately. This is metadata verification, not proof that
candidate or future independent semantic judgments are exhaustive. Draft
controls are bounded to the named exact paper; not all-world nonexistence.

### Independent second review, frozen before any T2 rankings

A second AI reviewer read the 14 original questions, exact six editions and 384 approved passages without the author's proposed labels or any T2 run. The unchanged [separate review](qrels-independent.json) identifies 24 required groups for the 12 source-answerable families, with 10 groups and five whole families fully supportable in the approved corpus. The question author's version identifies 23 required groups, nine eligible groups and four whole families. Both retain source-answerable but corpus-incomplete questions and the two separately scoped controls. The independent difference on full-question coverage concerns T203 (construction project stages and participants). Preserve both criteria and [input gate](review-gate.json), score them separately, and never interpret a corpus limit or reviewer disagreement as a retrieval error. These are not 12 expert-adjudicated answers and not an external AI transfer grant.
