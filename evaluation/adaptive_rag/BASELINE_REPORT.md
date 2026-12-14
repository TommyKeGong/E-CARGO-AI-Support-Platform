# Adaptive RAG Baseline Report

**Run date:** 2026-12-10
**Scope:** local Literature Q&A and Research Agent pipelines; bounded Qwen3:4b requests
**Status:** `VERIFIED — LOCAL`; semantic relevance and hosted integration are unverified

## Runtime and route

At baseline, the local FastAPI image and workspace source had the same build ID, `2055e5dd442a807c`. The backend Dockerfile copies source into the image; backend source is not bind-mounted. The baseline was therefore not explained by a stale container. The current UI/evaluation runner expose Literature Q&A and Research Agent paths; the `ecargo` matrix label has no separate endpoint or distinct mode implementation and is skipped by the runner.

The baseline was exercised through the local application pipeline against the existing PostgreSQL/pgvector corpus and local Ollama. It was not an HTTP test through the authenticated Cloudflare Worker/Tunnel route.

## Bounded baseline results

Each request had a 30-second client deadline and 512-token output cap. Requests were serial. The local private artifacts retain request-level diagnostics and limited source excerpts; this public report contains no document passages or generated answer bodies.

| Case | Mode | Status | Retrieved / selected | Structural citations / invalid | Latency |
|---|---|---:|---:|---:|---:|
| What is E-CARGO? | Literature | answered | 5 / 3 | 1 / 0 | 15.63 s |
| Definition of GMRA | Literature | answered | 5 / 3 | 1 / 0 | 7.29 s |
| What are the drawbacks of RBC? | Literature | answered | 5 / 3 | 2 / 0 | 7.31 s |
| Tell me about the goal of RBC | Literature | answered | 5 / 2 | 1 / 0 | 7.08 s |
| What is E-CARGO? | Research Agent | answered | 4 / 4 | 1 / 0 | 8.67 s |
| Definition of GMRA | Research Agent | answered | 4 / 4 | 1 / 0 | 7.90 s |
| What are the drawbacks of RBC? | Research Agent | insufficient_evidence | 4 / 4 | 0 / 0 | 5.29 s |
| Tell me about the goal of RBC | Research Agent | answered | 3 / 3 | 2 / 0 | 8.96 s |

The Agent failure entered the direct-definition retrieval/gate path and returned the fixed definition-specific abstention before an Ollama generation exchange. This is evidence of an incorrect task route/evidence gate for that query, not evidence that the model or database caused the failure. The goal query's previously reported citation failure was not reproduced in this baseline; the actual request answered with two structurally accepted citations. Its historical cause remains unestablished.

## Pipeline trace boundaries

- Direct single-target definitions used the definition-aware dense plus lexical retrieval route; ordinary aspect questions should use general dense retrieval.
- The Agent supplies selected persisted passages to Qwen through structured chat messages, then resolves and validates citation references against request-scoped evidence and database provenance.
- The captured private artifacts include retrieval IDs/ranks, selected IDs, prompt-role sequence, raw model response envelope, processed status/answer, citation IDs, and timings. Source text and answer text are not reproduced here.
- Structural citation validity confirms provenance and selection only. It does not establish relevance, claim support, or completeness.
- These baseline metrics are completion diagnostics for eight requests, not a representative latency or quality benchmark.

## Verification evidence

Read-only runtime snapshot: 26 documents, 1,687 chunks, 1,687 embeddings, two section records, pgvector 0.8.7; Ollama served `qwen3:4b`. The baseline runtime was healthy and matched the inspected source build. Corpus fingerprints before/after the evaluation matched.

## Status and next work

- **Implemented:** local Literature and bounded Research Agent pipelines; query-aware definition retrieval; structural citation validation.
- **Verified — Local:** the eight baseline requests and their observed statuses/latencies above.
- **Unverified:** human relevance judgments, claim-to-citation entailment, extraction/formula fidelity, a distinct E-CARGO mode, and Worker/Tunnel/browser integration.
- **Next:** annotate candidate evidence and required answer facts; review the fixed abstention case and citation support; use a disjoint holdout for any quality claim.

Detailed outputs are private and Git-ignored under `evaluation/results/local-private/`. See the [query understanding report](QUERY_UNDERSTANDING_REPORT.md) and [final report](ADAPTIVE_RAG_FINAL_REPORT.md).
