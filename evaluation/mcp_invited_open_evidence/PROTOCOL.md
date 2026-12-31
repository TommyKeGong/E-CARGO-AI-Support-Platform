# Open-evidence invited MCP diagnostic (pre-ranking protocol)

The release is frozen independently of questions/results at SHA-256
`302ec99c0b72a8c3ab9e1b33db1d8cb904ae5aceece25cf7dbb5096a1e37dc63`.
Five exact public publisher editions, 215 eligible excerpts, no private owner
material. Preserve historical alias→new stable evidence ID crosswalk. Source
inclusion and the second conservative eligibility screen were fixed before
ranking. No label-dependent re-admission of held excerpts.

Use the repository preexisting frozen E2 (27: 23 positive, 4 controls), E3
(28: 24 positive, 4 controls) and P1 (12, keep source-answerability and empty
support group distinctions). These are retrospective agent-authored diagnostic
labels with incomplete qrels, not a fresh blind or professor-reviewed evaluation.
The P1 set includes general E-CARGO and Offload questions. Report strata
separately, not a pooled significance claim.

Arms use identical eligible corpus, caller/grants, exact-source identifier
constraint, max five results. Baseline is deployed candidate's current BM25
(title+body+DOI). Diagnostic comparison uses BM25 body only with same k1=1.2,
b=0.75. Predeclared candidate is equally weighted reciprocal-rank fusion
(RRF, k=60) of current BM25 and body-only BM25, using existing EvidenceService
hybrid implementation. All methods are CPU-only, no external model or new
dependencies. Candidate is experimental; do not modify production ranker
based on this small retrospective analysis.

For each question: count full-pool availability of all required support
groups (OR alternatives, AND IDs within one alternative); Top5 any/all groups,
MRR for first designated support, and rank-order after at most three whole
excerpts/1500 Unicode chars. Report coverage on *all* labeled positive
questions, then complete results among the pool-complete subset. Record
actual per-question IDs and latency, no text. Explicit absent DOI should
return empty; other controls may return related evidence and do not prove
answer hallucination. No generated answers, no real user identities/remote
requests. Run two passes with Python hash seed 0 and verify ordered ranks
equal (timings excluded); actual local wire path separately tested with
the real released corpus and official MCP SDK. Do not call repeated ranking
runs independent statistical samples.
