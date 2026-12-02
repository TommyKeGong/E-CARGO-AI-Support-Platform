# Query Intent Routing Evaluation

`cases.json` records the 12 route expectations stated in the user-provided acceptance table. These are
implementation acceptance labels, not independently adjudicated academic ground truth. Ten additional
multilingual/adversarial variants are exercised by `backend/tests/test_intent_routing.py` and are excluded
from the accuracy denominator.

## Acceptance-set results

- Route match: 12/12 (100%) against the explicit user acceptance expectations.
- Research/follow-up items that incorrectly bypassed retrieval: 0/6 (0%). The six items are the five
  required academic prompts plus one contextual research follow-up.
- Greeting/help/creative items that unnecessarily entered retrieval: 0/6 (0%).
- Fast-path API replies return HTTP 200, `status=answered`, empty evidence/citation collections, and zero
  retrieval counts. An actual `Hi` request did not invoke the embedding model, database retrieval, or Ollama.

## Local latency observations

All measurements were one request each against the local FastAPI API. Qwen generation time varies and the
sample is too small to establish a performance trend.

| Request | Routing/result | Latency | Retrieved | Selected | Valid citations | Invalid citations |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `What is the E-CARGO model?` before routing | Existing RAG; answered | 52,562.6 ms | 5 | 3 | 1 | not present in prior response |
| `Hi` after routing | Deterministic greeting; answered | 145.6 ms | 0 | 0 | 0 | 0 |
| `What is the E-CARGO model?` after routing | Research; answered | 61,685.7 ms | 5 | 3 | 1 | 0 |
| `Explain that again` with prior user question `What is the E-CARGO model?` | Contextual follow-up; answered | 34,923.1 ms | 5 | 2 | 1 | 0 |

The citation counts above mean structural validation against the request's selected evidence and database
records. They do not establish semantic entailment. The existing research route, evidence selection, citation
validation, and academic data were not loosened or rewritten.

## Automated checks

- Full backend + Phase 3 suite: 102 passed.
- Ruff check: passed for backend app/tests and Phase 3 evaluation files.
- Ruff format check: passed for all five files changed by this feature. The repository-wide check also found
  pre-existing formatting differences in `backend/app/rag/agent.py` and `backend/app/research_tools.py`; those
  unrelated files were left untouched.
- Frontend ESLint: passed.
- Frontend Cloudflare build: passed.
- Frontend/avatar/Cloudflare config/Worker tests: 14 passed; the deployment script's Worker/config tests: 10 passed.
- Wrangler 4.170.0 dry run: passed for `ecargo-rag-dev`; deployment completed as version
  `a61771ca-03d2-4b4a-8452-4ce462fc71fa`.

The acceptance expectations come from the user task; this evaluation does not claim independent human labels,
relevance judgments, or semantic citation review.
