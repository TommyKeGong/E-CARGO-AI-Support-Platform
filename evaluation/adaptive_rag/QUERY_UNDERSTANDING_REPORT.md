# Query Understanding Report

**Status:** deterministic parser implemented and locally regression-tested; no calibrated semantic classifier

## Current representation

`backend/app/rag/query_understanding.py` returns the original question, primary and secondary task labels, target concepts, requested aspects, source constraints, language, estimated complexity, classification method, uncertainty flag, and (only for a direct definition) a generic target concept. The current method is deterministic rules. Its uncertainty flag is not a probability.

Recognized task classes include direct definition, critical analysis, objective explanation, benefit assessment, application search, constraint analysis, mathematical analysis, comparison, source-specific, ambiguous follow-up, and general research. Cue vocabularies describe task/aspect language, not E-CARGO concepts or paper titles. The original question is retained. Questions not confidently matched fall back to general research retrieval.

The Research Agent's restrictive definition retrieval remains gated to explicit, single-target definition forms. Broad aspect requests such as drawbacks or goals should not receive the definition-specific abstention rule. Definition-aware retrieval is still a heuristic: exact target presence and textual definition cues do not prove that the passage answers the question.

## Diagnosed and corrected behavior

The baseline Agent routed “What are the drawbacks of RBC?” through the direct-definition path. Four passages were retrieved and selected, but the definition evidence gate returned `insufficient_evidence` before the model was called. The current parser recognizes a limitations aspect and treats the request as critical analysis; the bounded post-fix Qwen request answered with five selected evidence items and one structurally valid citation. This confirms the routing/gate regression for the tested wording; it does not establish general answer quality.

“Tell me about the goal of RBC” already answered in the baseline with two structural citations, so its earlier user-reported failure was not reproduced. The post-fix request also answered. Its original failure cause remains unknown.

The exact “an example of role collaboration” request remains a gap: it produced `insufficient_evidence` after eight passages were selected and two model exchanges completed. A private excerpt inspection found no literal `example` term, but that lexical observation cannot determine whether semantically sufficient evidence was present. Do not mark it as unsupported by the corpus until a reviewer checks coverage and relevance.

## Evaluation and limitations

- The focused query-understanding, definition-retrieval, Agent, and RAG tests passed: **100 passed** using an isolated disposable PostgreSQL test database.
- English and Chinese aspect cases have deterministic unit coverage. No independently annotated set was available to compare deterministic rules with embedding-based or Qwen classification.
- No semantic classifier, LLM classifier, or confidence calibration was implemented. Such a layer would add latency and should remain optional until measured against human labels.
- The candidate matrix contains 30 unlabeled questions. Its two-mode validation produced 60 `NOT_RUN` rows and zero model requests; it is not a performance evaluation.
- The query `What is an example of role collaboration?` is phrased differently from `examples of X`; it remains an observed retrieval/generation failure rather than a parser fix claimed complete.

## Acceptance status

| Criterion | Status | Evidence / next action |
|---|---|---|
| Preserve original query and represent task/aspect | Implemented; locally tested | Parser and Agent regression tests |
| Non-definition aspect avoids definition-only gate | Verified locally for drawbacks and goals | Bounded post-fix Agent cases |
| Ambiguity falls back to general retrieval | Implemented; unit-tested | Review edge cases on annotated data |
| Semantic/LLM classification is justified by independent labels | Not evaluated | Requires a human-annotated development set |
| Generalization to varied “example” phrasings | Unverified; one observed failure | Add paraphrase families only after labeling the evidence |

See the [baseline report](BASELINE_REPORT.md) and [final report](ADAPTIVE_RAG_FINAL_REPORT.md).
