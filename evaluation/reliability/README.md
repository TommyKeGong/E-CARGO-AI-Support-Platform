# Research Copilot Reliability Evaluation

This directory contains a candidate question matrix, a dependency-free runner, and reliability reports. It does not replace or modify `evaluation/phase3/benchmark.jsonl`.

## Matrix

`cross_mode_matrix.jsonl` contains 63 candidate cases across ten categories. Every case records its test ID, query, language, intended modes, expected behavior type, evidence-label field, ambiguity, review status, topic group, and split. There are 52 development cases and 11 held-out candidates. No answer keys or source IDs were created. All cases are `UNLABELED` and `NEEDS REVIEW`; zero cases are human-verified or confirmed unsupported by the corpus. Nine new cases cover answer relevance/topic drift, including the owner-reported role-assignment and conflict-in-collaboration failures.

The split keeps each `topic_group` within one split and the file has no exact duplicate queries. It is only a provisional question-level split: source excerpts and semantic overlap have not been reviewed, so it is not yet a valid held-out quality benchmark. Human reviewers must verify required evidence and inspect related source overlap before calculating relevance metrics.

## Runner

The standard-library runner validates the matrix by default and does not make model calls:

```powershell
python evaluation/reliability/run_eval.py --split all --limit-cases 80 --modes all
```

For deterministic runner tests:

```powershell
python -m unittest discover -s evaluation/reliability/tests -v
```

Optional local end-to-end checks are explicit, serial, limited to at most five request jobs, and run each job in a killable subprocess. They use the existing PostgreSQL/pgvector data and local Ollama configuration. The runner caps model output tokens (default 1,024) and sets a per-job timeout. It writes no answer text, evidence passages, prompts, or secrets. It records retrieved document/chunk IDs, scores, selection outcomes, citation IDs/counts, status, error type, and stage timings. Known provider errors are mapped to fixed safe codes; unknown errors are reported only by exception type. If a hard deadline is reached, it stops later inference jobs; server-side Ollama cancellation is reported as unconfirmed.

Answer review capture is off by default. For an explicitly designated Research Agent review run, add `--save-private-results` and set `--modes research_agent`. This writes generated answers, Ollama message-role sequences and raw model responses, citations, and at most four 400-character evidence excerpts per request to a JSONL file under the Git-ignored `evaluation/results/local-private/` directory. The normal console/CSV report remains sanitized. Do not commit or share that private file; a timeout still stops the remaining inference jobs.

Example from the repository root in PowerShell, with the existing API dependencies and local services:

```powershell
docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml run --rm --no-deps `
  -v "${PWD}/backend:/app:ro" `
  -v "${PWD}/evaluation:/evaluation:ro" `
  -e PYTHONPATH=/app api python /evaluation/reliability/run_eval.py `
  --live --categories basic_ecargo --modes literature,research_agent `
  --limit-cases 2 --max-requests 4 --timeout-seconds 30 --max-output-tokens 1024
```

The `ecargo` mode is recognized by the matrix but is reported as skipped because no distinct E-CARGO endpoint or front-end mode exists in the current source. The runner does not restart services. A timeout kills the local worker process but cannot prove that Ollama cancelled inference on its own side; do not immediately rerun the same timed-out case.

## Labels and result interpretation

Allowed labels are `HUMAN VERIFIED`, `AUTOMATICALLY PROPOSED`, `UNLABELED`, `UNSUPPORTED BY CORPUS`, and `NEEDS REVIEW`. Assign `UNSUPPORTED BY CORPUS` only after a reviewer has checked corpus coverage. A valid citation ID proves provenance and request scope only; it does not establish semantic support. Do not calculate Recall@K, MRR, nDCG, answer accuracy, or citation-support rates until relevant cases and evidence are human-reviewed.

## Citation contract test coverage

The canonical API citation is `{document_id, chunk_id, source_filename, pdf_page_number}` and is constructed from persisted data. Literature model output references selected evidence using a bounded integer `evidence_ref`; Agent model output references only exact chunk IDs enumerated from current tool results. Both are resolved and structurally validated by the backend. The current tests cover valid references, out-of-range/non-integer references, nonexistent or unselected chunks, document/page mismatch, duplicate-reference deduplication, uncited answers, and multi-source Agent citations. See [`backend/tests/test_rag.py`](../../backend/tests/test_rag.py) and [`backend/tests/test_agent.py`](../../backend/tests/test_agent.py). Semantic claim support remains a human evaluation task.

## Current reports

- [Answer relevance and Agent output leakage](ANSWER_RELEVANCE.md)
- [Bibliography-aware retrieval audit](BIBLIOGRAPHY_AUDIT.md)
- [Failure analysis](FAILURE_ANALYSIS.md)
- [Before/after results](BEFORE_AFTER.md)
- [Cross-mode candidate matrix](cross_mode_matrix.jsonl)
- Latest reliability evidence: [execution baseline](AGENT_EXECUTION_BASELINE.md), [timeout and cancellation report](TIMEOUT_AND_CANCELLATION_REPORT.md), and [final report](AGENT_RELIABILITY_FINAL_REPORT.md). On 2026-12-10, fifteen serial local Research Agent attempts produced fourteen answers and one pre-fix empty-filter tool error; the corrected case passed. Semantic answer support and hosted Worker verification remain unverified.
