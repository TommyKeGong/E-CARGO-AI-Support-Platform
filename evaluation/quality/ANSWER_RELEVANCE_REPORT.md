# Answer Relevance and Question Alignment

Audit date: 2026-12-03. This report distinguishes whether a request completed from whether its answer actually satisfied the question. No answer text from today's live runs was retained, so no semantic answer-quality pass is claimed.

## Evaluation dimensions

Human review should score each dimension independently on a documented ordinal scale (for example, 0–2) and preserve an explanation for every non-full score:

1. **Question understanding:** identifies the requested concept, comparison, scope, and language.
2. **Direct answer:** answers the original user question before providing background.
3. **Evidence use:** selected passages support the specific claims made.
4. **Appropriate depth:** explanation matches the question without irrelevant tangents.
5. **Topic drift:** retrieved-paper descriptions and tool metadata do not displace the user's task.
6. **Uncertainty and abstention:** distinguishes absent source evidence from missing knowledge and avoids unsupported specificity.

Reviewers should judge the original user question and answer body first, then consult source passages. Do not award relevance because the right paper was retrieved or because the answer contains domain terminology.

## Current evidence

| Case | Mode | Runtime result | Semantic result |
|---|---|---|---|
| A01 — “What is E-CARGO?” | Literature | `answered`; 11,423.51 ms; 5 retrieved, 2 selected; one structurally valid citation | **Not reviewed.** Answer body deliberately not retained. |
| R01 — “why role based assignment is important” | Research Agent | `answered`; 14,909.23 ms; one tool call; 5 evidence items; five structurally valid citations | **Not reviewed.** Answer body deliberately not retained. |

The R01 first attempt failed in the evaluation timing wrapper before it could measure the Agent: its wrapper used a stale parameter name. The harness defect was fixed and covered by a test; it was not an application failure. Both results demonstrate request completion and structural output only.

The pre-existing 63-case cross-mode matrix is a candidate set, not an answer-quality benchmark: all cases remain `UNLABELED` / `NEEDS REVIEW`, and `expected_answer_elements` are empty. `evaluation/reliability/run_eval.py` now validates the schema, topic split isolation, and expected-answer-element field, but does not automatically grade semantic relevance.

## Supported implementation observations

- Source preserves the original question and separates follow-up retrieval context.
- Research Agent uses role-separated chat messages and bounded read-only tools; tool output is represented as evidence, not trusted instructions.
- A final-output guard rejects known internal-state leakage patterns. This is a narrow structural defense, not a general semantic relevance classifier.
- The UI exposes Literature Q&A and Research Agent. There is no distinct E-CARGO mode in checked-in frontend/backend source.

## Next work and acceptance criteria

1. Human-review a balanced development subset and a topic-isolated held-out subset before using the matrix as ground truth. Record expected answer elements, source support, language, ambiguity, and abstention behavior.
2. For each live quality sample, retain only approved, access-controlled answer text if needed for human review; never export confidential paper passages into public artifacts. Otherwise use a reviewer in-session and store scores/reasons without the answer body.
3. Require direct answers to the original query, no tool/protocol narration, and no unsupported claim elements. Report per-dimension results and disagreements, not a single unlabeled “accuracy” figure.
4. Run model comparisons only against the same reviewed queries, retrieved evidence, output budget, and bounded deadline. A general-purpose LLM comparison is future work.

Until these steps are complete, answer relevance is **IMPLEMENTED — UNVERIFIED** at the application level and **NOT VERIFIED** in live semantic evaluation.
