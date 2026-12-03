# Performance and Reliability Baseline

Audit date: 2026-12-03. Measurements are single-run local diagnostics and should not be treated as percentiles or service-level objectives.

## Current bounded samples

| Path | End-to-end | Provider | Retrieval | Other observed stages |
|---|---:|---:|---:|---|
| Literature A01 | 11,423.51 ms | 1,852.34 ms | 137.73 ms | selection 0.11 ms; structural citation validation 3.35 ms |
| Research Agent R01 | 14,909.23 ms | 7,461.99 ms | 249.37 ms | citation validation 3.63 ms; one tool call |

Both requests had a 30-second worker deadline and 512-token output cap, ran serially, and returned `answered`. No response body or private evidence was saved. The Agent runtime has model planning/tool/final stages; the single provider total is not broken into a stable per-step performance distribution.

## Dependency checks

- FastAPI `/health`: HTTP 200 locally (liveness only).
- PostgreSQL: healthy; pgvector 0.8.7.
- Ollama: configured local endpoint responded to tags; `qwen3:4b` was available.
- GPU: RTX 4060, 8,188 MiB reported capacity; no inference GPU-utilization comparison was performed in this mission.
- Corpus read-only snapshot: 25 papers, 1,012 chunks and vectors; fingerprint unchanged across the bounded Literature request.

Service availability does not prove per-request dependency health or RAG correctness.

## Unresolved reliability report

The earlier owner-reported Qwen/Ollama request that ran for more than 20 minutes remains **NOT VERIFIED — request did not complete within the observation window**. It is recorded as a performance/reliability investigation. This audit does not infer that Ollama, PostgreSQL, GPU, networking, or any particular layer caused it. No new long-running request was started and no container/service was restarted.

## Follow-up measurements

Collect multiple serial runs over reviewed, identical cases and report cold/warm state, request-level p50/p95, provider step count, retrieval and selection latency, timeouts, token limits, response status, and dependency state. Keep hard request deadlines and stop after a timeout; never use corpus/private text in exported telemetry. Define an SLO only after enough comparable measurements exist.
