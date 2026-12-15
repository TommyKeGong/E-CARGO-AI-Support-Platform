# Scientific benchmark workflow

This directory contains benchmark tooling and schemas. Candidate answers, source excerpts, local result records, review spreadsheets, and system mappings remain under the Git-ignored `evaluation/results/local-private/` directory.

## Current Phase 2.1 status — 2026-12-15

- The external candidate dataset contains 30 structurally valid questions: 15 development, 5 pilot, and 10 held-out. All 30 generated reference answers remain unverified candidate data; no candidate answer is sent to a model.
- Read-only mapping located all 39 candidate references in one local book-file record. 38 candidate physical pages have indexed chunks; one reference has no physical page. All 39 mappings still require human source and claim review.
- The five pilot questions were run through Literature RAG and Research Agent with local `ollama/qwen3:4b`: 10/10 completed and returned `answered`, 4.2 s mean and 15.4 s maximum end-to-end latency. The pilot captured 14 structurally valid citations and zero structurally invalid citations. These are technical outcomes only; no academic correctness or semantic citation support is claimed.
- The active API contains the model-agnostic implementation (build ID `efe7f6baf2f66260`). The pilot used 45-second server deadlines and a 256-token cap; normal local runtime settings were restored afterward (120-second Ollama timeout, 1,024-token output cap, 90-second Agent timeout). Online inference and external evidence transfer remain disabled.
- The actual closed-book input was prepared but not executed. Oracle preparation correctly fails until human-verified passages exist. No held-out requests were sent.
- The populated review materials are an 11-table CSV equivalent because `openpyxl` is not installed. Open `evaluation/results/local-private/benchmark_v1/review_csv/` in Excel. The actual pilot outputs are separately blinded under `evaluation/results/local-private/benchmark_v1/pilot/blinded_review/`.

See the public [dataset audit](../benchmark_v1/DATASET_IMPORT_AUDIT.md), [source-resolution report](../benchmark_v1/SOURCE_RESOLUTION_REPORT.md), [human review guide](../benchmark_v1/HUMAN_REVIEW_GUIDE.md), and [Phase 2.1 integration report](../benchmark_v1/PHASE_2_1_BENCHMARK_INTEGRATION_REPORT.md).

## Import and independent review

The original external files are preserved byte-for-byte in the private workspace. Re-import into a new normalized output only when intentionally refreshing the candidate dataset:

```powershell
python -X utf8 -m evaluation.benchmarks.dataset_import `
  "evaluation/results/local-private/benchmark_v1/source_original/ecargo_benchmark.json" `
  --reference-markdown "evaluation/results/local-private/benchmark_v1/source_original/ecargo_benchmark_reference.md" `
  --output "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json"
```

Open the primary review package:

```powershell
Invoke-Item "evaluation/results/local-private/benchmark_v1/review_csv"
```

Review `Questions.csv` first. Independently inspect the authorized PDF before opening candidate facts, source mappings, or generated reference answers. In `Gold_Facts.csv`, keep candidate classification separate from human `required/optional` and `essential/nonessential` decisions. Verify document, physical page, printed page, exact passage, and fact support. Mathematical claims need domain-expert review. Leave incomplete fields blank.

After completing the primary evidence/answer review, import those annotations without replacing the candidate data:

```powershell
python -X utf8 -m evaluation.benchmarks.annotation_import `
  "evaluation/results/local-private/benchmark_v1/review_csv" `
  --dataset "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json" `
  --output "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json"
```

Only after independent evidence review is frozen, open the blinded pilot package and complete its answer, retrieval, citation, and failure-review tables. The local system-name mapping is in the parent `pilot/system_id_map.json`; do not provide it to blind reviewers.

```powershell
Invoke-Item "evaluation/results/local-private/benchmark_v1/pilot/blinded_review"

python -X utf8 -m evaluation.benchmarks.annotation_import `
  "evaluation/results/local-private/benchmark_v1/pilot/blinded_review" `
  --dataset "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json" `
  --output "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_with_pilot_annotations.json"

python -X utf8 -m evaluation.benchmarks.metrics `
  --dataset "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_with_pilot_annotations.json" `
  --results "evaluation/results/local-private/benchmark_v1/pilot/results.jsonl" `
  --system-map "evaluation/results/local-private/benchmark_v1/pilot/system_id_map.json" `
  --output "evaluation/results/local-private/benchmark_v1/pilot/metrics_after_review.json"
```

The metrics command counts only explicit human labels. It reports denominators and coverage; blank labels are not zero. Precision@K, MRR, and nDCG include only fully judged returned top-K lists. Recall@K is exact chunk-ID recall against the human-verified evidence pool. Citation support and unsupported-claim rates use claim-level human labels. Structural citation validity is reported separately.

## Execute or resume a local development experiment

The runner has `validate`, `plan`, `execute`, `resume`, `retry`, `export`, and `summarize` commands. It accepts only loopback HTTP, local-reference profiles, one request at a time, and private result paths. Attempts append to JSONL. Failed attempts are retained; retry requires naming one failed question and system. Held-out execution is blocked unless `--allow-heldout` is present.

The validated development template selects 15 cases × 2 modes (30 requests) and is **NOT RUN**. To keep it bounded, set the service-side timeout/output caps before recreating only the API service, run the requested development matrix, then remove those temporary process variables and recreate only the API again to restore the root `.env` settings:

```powershell
$env:OLLAMA_TIMEOUT_SECONDS = "45"
$env:OLLAMA_MAX_OUTPUT_TOKENS = "256"
$env:LLM_MAX_OUTPUT_TOKENS = "256"
$env:AGENT_TIMEOUT_SECONDS = "45"
docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml up -d --no-deps --force-recreate --no-build api

python -X utf8 -m evaluation.benchmarks.experiment_runner validate `
  --manifest "evaluation/results/local-private/benchmark_v1/development/development_manifest.template.json" `
  --dataset "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json"

python -X utf8 -m evaluation.benchmarks.experiment_runner plan `
  --manifest "evaluation/results/local-private/benchmark_v1/development/development_manifest.template.json" `
  --dataset "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json" `
  --output "evaluation/results/local-private/benchmark_v1/development/plan.json"

python -X utf8 -m evaluation.benchmarks.experiment_runner execute `
  --manifest "evaluation/results/local-private/benchmark_v1/development/development_manifest.template.json" `
  --dataset "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json" `
  --results "evaluation/results/local-private/benchmark_v1/development/results.jsonl" `
  --api-url "http://127.0.0.1:8000"

Remove-Item Env:OLLAMA_TIMEOUT_SECONDS, Env:OLLAMA_MAX_OUTPUT_TOKENS, Env:LLM_MAX_OUTPUT_TOKENS, Env:AGENT_TIMEOUT_SECONDS -ErrorAction SilentlyContinue
docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml up -d --no-deps --force-recreate --no-build api
```

Use `resume` instead of `execute` to preserve completed work and failures. To retry one previously failed case only:

```powershell
python -X utf8 -m evaluation.benchmarks.experiment_runner retry `
  --manifest "evaluation/results/local-private/benchmark_v1/development/development_manifest.template.json" `
  --dataset "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json" `
  --results "evaluation/results/local-private/benchmark_v1/development/results.jsonl" `
  --api-url "http://127.0.0.1:8000" `
  --question-id ECARGO-Q001 --system-id literature-rag-qwen3-4b
```

Summarize technical outcomes and export an Excel-compatible private response table:

```powershell
python -X utf8 -m evaluation.benchmarks.experiment_runner summarize `
  --results "evaluation/results/local-private/benchmark_v1/development/results.jsonl" `
  --output "evaluation/results/local-private/benchmark_v1/development/summary.json"

python -X utf8 -m evaluation.benchmarks.experiment_runner export `
  --results "evaluation/results/local-private/benchmark_v1/development/results.jsonl" `
  --output "evaluation/results/local-private/benchmark_v1/development/responses.csv"

python -X utf8 -m evaluation.benchmarks.metrics `
  --dataset "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json" `
  --results "evaluation/results/local-private/benchmark_v1/development/results.jsonl" `
  --system-map "evaluation/results/local-private/benchmark_v1/pilot/system_id_map.json" `
  --output "evaluation/results/local-private/benchmark_v1/development/metrics.json"
```

## Closed-book and oracle-evidence conditions

The pilot closed-book input was prepared without a model request. Run it only as a separate diagnostic after planning its request budget:

```powershell
python -X utf8 -m evaluation.benchmarks.local_condition_runner run `
  --input "evaluation/results/local-private/benchmark_v1/pilot/closed_book_input.json" `
  --output "evaluation/results/local-private/benchmark_v1/pilot/closed_book_results.jsonl" `
  --container e-cargorag-api-1
```

Oracle execution is blocked until reviewers provide human-verified original-source passages. The harness rechecks each passage against the persisted document, chunk, and physical page; it does not accept candidate GPT passages or answers.

```powershell
python -X utf8 -m evaluation.benchmarks.local_condition_runner prepare `
  --dataset "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json" `
  --condition oracle_evidence --split pilot `
  --request-deadline-seconds 45 --total-budget-seconds 300 --output-token-budget 256 `
  --output "evaluation/results/local-private/benchmark_v1/pilot/oracle_input.json"

python -X utf8 -m evaluation.benchmarks.local_condition_runner run `
  --input "evaluation/results/local-private/benchmark_v1/pilot/oracle_input.json" `
  --output "evaluation/results/local-private/benchmark_v1/pilot/oracle_results.jsonl" `
  --container e-cargorag-api-1
```

## Held-out evaluation gate

No held-out request was executed. The 10-question held-out manifest and 20-request plan are private templates only. Do not run them during development. After independent question, answer, fact, citation, and split review, and after separate project-owner authorization, use the reviewed dataset and the explicit gate:

```powershell
python -X utf8 -m evaluation.benchmarks.experiment_runner execute `
  --manifest "evaluation/results/local-private/benchmark_v1/held_out/heldout_manifest.template.json" `
  --dataset "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json" `
  --results "evaluation/results/local-private/benchmark_v1/held_out/results.jsonl" `
  --api-url "http://127.0.0.1:8000" --allow-heldout
```

The `--allow-heldout` option is an explicit safety gate; it does not itself establish that the benchmark labels are valid. The project owner must review and authorize the held-out protocol first.

## Interpretation limits

- Technical metrics include completion, answer/abstention outcomes, timeouts, provider failures, structural citations, calls, usage, cost when configured, and latency.
- Human metrics include judged Precision@K, MRR, nDCG, exact Recall@K against the reviewed evidence pool, answer relevance/correctness/completeness/faithfulness, required/essential fact coverage, semantic citation support, unsupported claims, and abstention quality.
- Unjudged retrieval items are not treated as irrelevant. Missing human labels are not scored zero. Answered rate is not academic accuracy; structural citation validity is not semantic support.
- Online-provider adapters remain mock-tested only. No external model call, model fine-tuning, held-out execution, or hosted Worker/browser verification was performed.
