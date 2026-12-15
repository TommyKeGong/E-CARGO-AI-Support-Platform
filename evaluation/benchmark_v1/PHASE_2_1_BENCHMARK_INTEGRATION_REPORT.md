# Phase 2.1 â€” Benchmark Integration and Runtime Acceptance

**Date:** 2026-12-15
**Repository state at the integration checkpoint:** local working tree only, before the subsequent GitHub synchronization recorded in the root `PROJECT_STATE.md`; no Worker deployment, online inference, or release tag change occurred.

This report records verified engineering and pilot execution outcomes. It does not claim academic accuracy, semantic citation support, or production readiness.

## Executive status

- The model-agnostic Phase 2 implementation is integrated into the continuously running local development API. Its reported source build ID is efe7f6baf2f66260, the app.llm package is present, and FastAPI health returned HTTP 200.
- The candidate benchmark contains 30 structurally valid questions. All 30 generated reference answers remain unverified. No candidate answer was sent to a model or imported into the production knowledge base.
- A bounded 5-question Ã— 2-mode local Qwen pilot completed 10/10 requests. All returned the application outcome answered. This verifies the execution and artifact-capture path only.
- All 39 candidate evidence references remain human-review candidates. They map to one local book-file record; 38 referenced physical pages have indexed chunks, while one reference has no physical page. No supporting passage was supplied in the candidate dataset.
- Human-dependent metrics remain pending. No held-out question was executed, and oracle-evidence execution is blocked until verified passages are entered by reviewers.
- Online inference and external evidence transfer remain disabled. No Worker deployment or hosted browser test was performed.

## Dataset import and quality

The original JSON and Markdown inputs remain byte-for-byte preserved in the ignored local workspace. Their fingerprints, file sizes, distributions, and comparison results are documented in the [dataset import audit](DATASET_IMPORT_AUDIT.md).

- Dataset version: 1.0-candidate.
- 30 JSON records and 30 Markdown records; all required fields passed structural validation.
- JSON and Markdown IDs, scalar fields, evidence/fact IDs, candidate pages, and mathematical notation matched in the audit.
- Original split labels: 15 development, 5 pilot, 10 heldout_test. The normalized execution schema uses held_out for the ten-question split; source labels were preserved.
- Five historical regression questions overlap the candidate set and remain in pilot. This is called out as a leakage concern; lexical near-duplicate checks do not establish topic independence.
- All 30 reference answers and required facts remain generated candidate material. There are zero human-verified answers and zero expert-approved formulas.
- The source-year conflict remains unresolved: the candidate data says 2022 while the local PDF filename indicates 2021. Bibliographic metadata is incomplete.
- Candidate dataset contents, private source passages, raw answers, chunk IDs, and local absolute source paths are excluded from this public report.

## Source resolution

The [source-resolution report](SOURCE_RESOLUTION_REPORT.md) describes a read-only mapping against the local academic corpus.

- Read-only snapshot: 26 documents, 2 sections, 1,687 chunks, 1,687 embeddings; fingerprint 5b975f4c3ea94c0524b2881d978d224df76c181ea8362851e61c441fc33c3093.
- All 39 references map only to a candidate book-file record, not an exact bibliographic identity.
- 38 referenced physical pages map to 70 indexed chunk IDs; one reference has no physical page.
- Printed-page labels are unavailable for the mapped chunks. None of the 39 candidate references includes a supporting passage, so zero references are verified as supporting evidence.
- No source, chunk, embedding, or database volume was changed.

## Human review package

The populated reviewer package is an Excel-compatible 11-table CSV equivalent because openpyxl is not installed. It is stored locally at:

    evaluation/results/local-private/benchmark_v1/review_csv/

Review instructions are in [HUMAN_REVIEW_GUIDE.md](HUMAN_REVIEW_GUIDE.md). The primary package has 11 CSV tables and 96 candidate fact rows. Human requiredness, essentiality, support, and answer-review fields remain blank; candidate classifications are kept separate from human judgments.

The actual pilot outputs have a separate blind package under:

    evaluation/results/local-private/benchmark_v1/pilot/blinded_review/

Reviewers should not receive the private system-ID mapping. Do not open model answers before independent source and gold-evidence review is frozen.

## Executable benchmark infrastructure

The local runner supports manifest validation, planning, bounded serial execution, resume, explicit retry of a named failed case, export, and technical summary. It accepts loopback API requests and requires private result paths. Failed attempts are preserved. Held-out execution requires an explicit gate and separate project-owner authorization.

The metrics module separates technical outcomes from human-judged measures. It reports denominators and annotation coverage; blank labels are not scored as zero, unjudged retrieved items are not treated as irrelevant, and answered rate is not academic accuracy. Structural citation provenance is reported separately from semantic citation support.

The review/import, development-run, oracle-condition, and held-out commands are maintained in the [benchmark workflow guide](../benchmarks/README.md). Current private plans contain 30 development requests and 20 held-out requests, both NOT_RUN. The closed-book pilot input was prepared but not executed. Oracle input preparation correctly stopped because ECARGO-Q001 has no human-verified oracle passage.

## Bounded local Qwen pilot

Five pilot questions were run once each through Literature RAG and Research Agent, sequentially, against the active local API and Ollama qwen3:4b. There were no retries. Temporary bounds were a 45-second server deadline and 256 output tokens; afterward, the normal local API configuration was restored to a 120-second Ollama timeout, 1,024 output tokens, and a 90-second Agent deadline.

| Mode | Requests | HTTP completed | Answered | Evidence exposed | Structural citations | Mean latency | Maximum latency |
|---|---:|---:|---:|---|---|---:|---:|
| Literature RAG | 5 | 5 | 5 | 25 retrieved candidates; 14 selected | 8 valid; 0 invalid | 4.63 s | 15.43 s |
| Research Agent | 5 | 5 | 5 | 24 selected/model-visible evidence items | 6 valid; 0 invalid | 3.75 s | 6.67 s |
| Total | 10 | 10 | 10 | 38 selected items across both modes | 14 valid; 0 invalid | 4.19 s | 15.43 s |

Research Agent API results do not expose the complete broader vector-search candidate ranking. The pilot review package therefore treats the ordered evidence returned to the model as the Agent's observable evidence list. This is a limited model-visible retrieval measure, not a complete pgvector Recall@K measurement. No claim-level citation support or answer correctness was judged.

The pilot included the E-CARGO question in both existing modes. There is no separately routed E-CARGO API mode. The five Agent traces each used search_papers and ended with a final event; no invalid_action event occurred in this small sample.

Raw responses and retrieved text remain private. The public metrics-before-review artifact reports human metrics as pending rather than zero.

## Phase 2 runtime and security acceptance

- Active API: e-cargorag-api-1, local development Compose; reported build ID efe7f6baf2f66260.
- API: /health returned HTTP 200; app.llm was present in the running container.
- Provider: local Ollama qwen3:4b; 10 bounded pilot requests completed.
- PostgreSQL: healthy; pgvector 0.8.7. A read-only pre/post comparison found the same corpus fingerprint and counts.
- Corpus: 26 documents, 2 sections, 1,687 chunks, 1,687 embeddings; fingerprint unchanged at 5b975f4c3ea94c0524b2881d978d224df76c181ea8362851e61c441fc33c3093.
- Ollama and the dedicated Cloudflare Tunnel were not restarted. PostgreSQL and the Tunnel container IDs/start times remained unchanged across API integration.
- ONLINE_INFERENCE_ENABLED=false and EXTERNAL_EVIDENCE_TRANSFER_ENABLED=false after the pilot. Normal API limits were restored.
- No external model call, model download, Cloudflare Worker deployment, authenticated hosted request, or Cloudflare Access change occurred.

## Agent tool-governance proposal

The runtime exposes five bounded read-only operations: search_papers, list_papers, get_document, read_chunks, and get_page_context. AGENTS.md and the project Skill still specify a two-tool MVP. All five implementations use bounded database reads; they expose no arbitrary SQL, filesystem paths, writes, code execution, or solver operations. The tool session itself is not marked PostgreSQL READ ONLY, and per-user document authorization is absent.

The [tool-scope decision proposal](../../docs/architecture/RESEARCH_AGENT_TOOL_SCOPE_DECISION.md) compares retaining five operations, restoring two, and using a capability-controlled subset. No operation was added or removed. Project-owner approval remains required before changing the governing scope.

## Verification record

- Backend suite on the integrated source image with an isolated disposable pgvector test database: 203 passed. The temporary test database was removed; no persistent volume was used.
- Benchmark tooling unittest suite: 24 passed on 2026-12-15.
- Evaluation Python compile check: passed.
- Benchmark JSON schema and private plan validation: passed.
- Frontend/Worker/config: 10 tests, ESLint, Cloudflare preflight, and Cloudflare-mode build passed during this integration work; no Worker deploy was performed.
- Backend Ruff check passed in the isolated test environment.
- At the integration checkpoint, evaluation Ruff findings were unresolved because Ruff was unavailable in the host shell. A subsequent isolated Ruff 0.17.7 run passed the complete evaluation lint and format checks; see the [Phase 2 engineering closure report](PHASE_2_ENGINEERING_CLOSURE_REPORT.md).
- Git diff whitespace validation and Markdown checks are recorded in the final project-state update.

## Reviewer checklist and import workflow

### Project owner / domain expert

1. Verify the source PDF identity, edition, printed/physical page mapping, and claim-supporting passages. Record first publication (2021) separately from copyright (2022), based on the [publisher record](https://onlinelibrary.wiley.com/doi/book/10.1002/9781119693123).
2. Confirm physical versus printed page numbering and resolve the one reference with no physical page.
3. Independently check every cited page and record exact passages and actual chunk IDs; do not infer support from matching title or page alone.
4. Review formal definitions, formulas, constraints, theorem statements, and mathematical notation with a domain expert.
5. Decide which facts are required/optional and essential/nonessential, and verify answerability, source support, and the proposed split.
6. Approve the held-out protocol only after question/topic leakage review.

### Undergraduate research assistant

1. Start with Questions.csv and mark question clarity, category, difficulty, language, answerability, and review status.
2. For each candidate fact, verify the source and exact passage; enter supporting evidence IDs, human support status, and corrected fact where required.
3. Review candidate answers against the source without replacing or overwriting the original generated answer.
4. Independently review the blinded pilot answers for relevance, factual correctness, completeness, faithfulness, abstention, and citation support.
5. Mark retrieval relevance for every returned item needed to judge a top-five list; leave unknown or incomplete judgments blank.
6. Record reviewer comments and unresolved disagreements. Do not use the private system mapping during blind review.

Import completed primary annotations to a new private output, preserving the candidate dataset:

    python -X utf8 -m evaluation.benchmarks.annotation_import "evaluation/results/local-private/benchmark_v1/review_csv" --dataset "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json" --output "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json"

After the independent review is frozen, import the blinded pilot annotations to a second output:

    python -X utf8 -m evaluation.benchmarks.annotation_import "evaluation/results/local-private/benchmark_v1/pilot/blinded_review" --dataset "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json" --output "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_with_pilot_annotations.json"

Then calculate human metrics against the private pilot results:

    python -X utf8 -m evaluation.benchmarks.metrics --dataset "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_with_pilot_annotations.json" --results "evaluation/results/local-private/benchmark_v1/pilot/results.jsonl" --system-map "evaluation/results/local-private/benchmark_v1/pilot/system_id_map.json" --output "evaluation/results/local-private/benchmark_v1/pilot/metrics_after_review.json"

## GitHub release preparation

At the integration checkpoint, branch `main` and workspace HEAD were 67eb5752decfa27cd3bfd2a84801bae1c0a8c845; the pre-benchmark-v1 tag was c5c7cc5051999e492d579c90dc2ab16cf3811dae. The working tree then contained mixed Phase 2/backend/frontend changes plus Phase 2.1 evaluation and documentation files, none staged, committed, or pushed. The later synchronization is recorded in the root `PROJECT_STATE.md`.

The private local evaluation directory is Git-ignored. Do not stage raw results, review CSVs, system mappings, candidate answers, source excerpts, source PDFs, .env files, or database exports. Suggested commit boundaries after review:

1. Provider-neutral backend contracts, adapters, orchestration, and backend tests.
2. Benchmark importer, runner, annotation, metrics, and synthetic tests.
3. Public dataset audit, source-resolution summary, methodology, tool-governance proposal, and status documentation.
4. Frontend or infrastructure changes separately, after their own review.

No new release tag should be created until engineering acceptance and human review gates are satisfied.
