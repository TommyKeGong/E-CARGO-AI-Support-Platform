# E-CARGO AI Platform — Development Roadmap

> Canonical product roadmap, milestone status, acceptance criteria, and progress history.
>
> **Original roadmap audit date:** 2026-12-02
> **Original audit baseline:** branch `main`, commit `b6f78157ad71517f3641830ed5468f36eb5738e5` (before this roadmap)
> **Scope:** current repository implementation plus the two-module product direction supplied by the owner.

This roadmap records what exists, what was verified, and what remains planned. A source file or an earlier status report is not, by itself, proof that a feature works. Current-session checks and historical evidence are distinguished below.

## Latest pre-benchmark baseline — 2026-12-14

**Milestone:** local implementation synchronized for the planned human-annotated scientific benchmark; no product-completion percentage is assigned. This dated snapshot supersedes earlier test counts and runtime/corpus figures below when they conflict.

- **Git/runtime:** branch `main`; before synchronization, local and fetched `origin/main` both pointed to `2260f0794a5f0acd7e08b8137ef36f80ebc3a8a1`, with no divergence. The running API build ID and workspace source build ID both equal `54907cedcfb252a2`. `/health` returned HTTP 200. No API rebuild or deployment was performed in this task.
- **Corpus:** read-only fingerprint `26abd9812a08b81efc0d59da75d04880aba03c97a87b48848099c5119c164840`; 26 documents, 1,687 chunks, 1,687 embeddings, two section rows. Embeddings use `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, dimension 384. PostgreSQL reports 16.15, pgvector 0.8.7; migration revision `0005_document_retrieval_weight`.
- **Active generation settings:** API container selects `RAG_PROVIDER=ollama`, `OLLAMA_MODEL=qwen3:4b`, provider timeout 120 seconds, output cap 1,024 tokens, and Agent deadline 90 seconds. Agent call/step/evidence/context settings use code defaults (5 calls, 8 steps, 15 evidence items, 20,000 tool-result characters). The bounded Dec 10 Qwen evaluation overrode the per-case timeout/output budget to 30 seconds / 512 tokens.
- **Retrieval configuration:** ordinary searches remain dense pgvector, model/revision scoped. Explicit direct definitions use the existing bounded dense + PostgreSQL FTS rank-fusion path; a single dense fallback is permitted when target-bearing evidence is absent and request budget allows. Hybrid retrieval, hierarchical context expansion, and a definition index are not promoted production capabilities.
- **Latest tests (run Dec 14):** full backend suite **189 passed** in an ephemeral Python 3.12 container against a disposable pgvector database seeded only with synthetic API-list test records; evaluation runner **12 passed**; Ruff and compile checks passed; frontend Node tests **20 passed**, lint and Cloudflare-mode build passed; Worker/config tests **10 passed**, preflight passed. The temporary test DB had no persistent volume; the development database was read-only inspected only.
- **Latest real Qwen sample:** no inference on Dec 14. The latest seven serial local Agent attempts (Dec 10) used 30 seconds / 512 tokens; six answered, one abstained, and 16 citations passed structural validation with zero structural failures. This does not establish answer accuracy, relevance, or claim-level citation support.
- **Benchmark readiness:** the 30-question/two-mode candidate matrix passed validation as 60 `NOT_RUN` combinations, with zero inference requests. There are zero human-reviewed relevance labels and zero verified gold answers. Scientific evaluation must begin after evidence labels, answer criteria, and the holdout are reviewed.
- **Open gates:** the role-collaboration example query remains unresolved; the reported >20-minute request remains **NOT VERIFIED — request did not complete within the observation window**; authenticated hosted end-to-end verification remains incomplete. The Agent currently exposes five read-only operations despite the two-tool MVP instruction in `AGENTS.md`/Skill; this governance mismatch is recorded and remains for owner review.
- **Privacy boundary:** local PDF page renders and the machine-specific environment audit are ignored and excluded from proposed commits. No source PDFs, model weights, database dumps, local evaluation answers/evidence, secrets, or deployment changes are included.

See the [pre-benchmark baseline record](../evaluation/benchmarks/PRE_BENCHMARK_BASELINE.md), [adaptive RAG final report](../evaluation/adaptive_rag/ADAPTIVE_RAG_FINAL_REPORT.md), and [Research Agent reliability report](../evaluation/reliability/AGENT_RELIABILITY_FINAL_REPORT.md).

## Latest adaptive RAG optimization update — 2026-12-10

**Current milestone: reliability and evidence-quality validation; no overall completion percentage is assigned.** This update supersedes earlier local-source, dataset-count, and live-inference summaries below when they conflict with this dated snapshot.

- **Query understanding — IMPLEMENTED / VERIFIED — LOCAL:** a generic deterministic parser separates direct definitions from critical analysis, objectives, applications, constraints, math, comparisons, and general research. Baseline `What are the drawbacks of RBC?` entered a definition-only gate and abstained before Qwen; after the fix, the local Qwen run answered. The older goal-query citation failure was not reproduced. `What is an example of role collaboration?` still returned `insufficient_evidence` and is unresolved.
- **Book coverage — VERIFIED — LOCAL for page/chunk/vector coverage only:** read-only audit reports 389 physical pages, chunks on all pages, 675 book chunks and 675 embeddings. Text-overlap checks are proxies; formula, reading-order, and definition fidelity are unverified. The detected bibliography begins at physical page 365; printed page 341 cannot be mapped from current metadata.
- **Retrieval planning — IMPLEMENTED / VERIFIED — LOCAL for targeted execution:** dense pgvector remains the general path. Direct definitions use the existing bounded dense/lexical rank-fusion path. One budgeted dense fallback was added when initial direct-definition retrieval has no target-bearing passage. No general adaptive planner, definition index, neighbor-context expansion, or new reranker was enabled.
- **Hierarchical context — EVALUATION ONLY:** same-section ±1 neighbor probe found 45 available neighbors across the seven-case sample. Aggregate context grew from 39,653 to 129,275 characters; answer relevance was not tested on expanded context.
- **Qwen — VERIFIED — LOCAL for technical completion only:** seven serial post-fix local requests, 30-second deadline and 512-token cap; six answered, one abstained, no timeout, 16 structural citations and zero invalid citations. Semantic correctness and claim support are unverified. These were direct local pipeline runs, not protected Worker/Tunnel or browser tests.
- **Tests/runtime:** 100 focused backend tests passed using an isolated disposable PostgreSQL database; Ruff and `compileall` passed. Only the local API service was rebuilt. Runtime build ID `54907cedcfb252a2` matches workspace source and `/health` returned HTTP 200. No database rows/vectors, PostgreSQL, Ollama, Tunnel, Cloudflare resources, Worker, or Personal RAG were changed.
- **Scientific evaluation — BLOCKED ON REVIEW:** 30 candidate questions × two modes validated as 60 `NOT_RUN` entries; zero model requests in that validation run, zero human-reviewed evidence labels, and zero verified gold answers. Historical hybrid metrics remain lexical proxies and do not justify promotion.
- **Reliability issue:** the owner-reported request running over 20 minutes remains **NOT VERIFIED — request did not complete within the observation window**. Cause is unknown and is not attributed to any service.

Current reports: [baseline](../evaluation/adaptive_rag/BASELINE_REPORT.md), [query understanding](../evaluation/adaptive_rag/QUERY_UNDERSTANDING_REPORT.md), [book audit](../evaluation/corpus/BOOK_DEFINITION_COVERAGE_AUDIT.md), [hierarchical retrieval](../evaluation/retrieval/HIERARCHICAL_RETRIEVAL_REPORT.md), [definition index](../evaluation/retrieval/DEFINITION_INDEX_DESIGN_AND_EVALUATION.md), [reranking comparison](../evaluation/retrieval/ADAPTIVE_RERANKING_COMPARISON.md), and [final report](../evaluation/adaptive_rag/ADAPTIVE_RAG_FINAL_REPORT.md).

## Latest quality engineering update — 2026-12-03

This update supersedes earlier statements below where they say that no bounded local Qwen request completed. Two new, serial local pipeline checks completed with a 30-second deadline and 512-token cap: Literature A01 returned `answered` in 11.42 seconds (5 retrieved / 2 selected; one structurally valid citation); Research Agent R01 returned `answered` in 14.91 seconds (one tool call, five evidence items, five structurally valid citations). The answer bodies were not retained, so answer relevance, claim support, and topic drift remain unverified. The earlier owner-reported request exceeding 20 minutes remains **NOT VERIFIED — request did not complete within the observation window**; its cause is unknown.

Current verification: backend plus Phase 3 tests **143 passed** in an ephemeral Python 3.12 container using the mock provider; evaluation-runner tests **9 passed**; frontend **20 tests passed**, ESLint and Cloudflare build passed. Read-only state remained 25 papers / 1,012 chunks / 1,012 vectors; no corpus mutation occurred. PostgreSQL and Ollama were available locally. The Agent benchmark runner's incorrect timing-wrapper argument was corrected and regression-tested. No deployment or Cloudflare operation occurred.

Quality status remains **IN PROGRESS**: benchmark labels are unreviewed, bibliography links are absent from current legacy chunks, hybrid scores are proxy-only, and semantic citation support has not been reviewed. Dense pgvector remains the default for ordinary requests. The generic definition-aware Research Agent path was implemented, tested, and deployed to the local development API on 2026-12-09; no quality gain is claimed without reviewed relevance labels, and the authenticated Worker/browser route remains unverified. See the [quality engineering handoff](../evaluation/QUALITY_ENGINEERING_HANDOFF.md) and linked detailed reports. No completion percentage is inferred.

## Latest Research Agent reliability update - 2026-12-10

The API image was current with workspace source at the start of the reliability mission. After the new changes, only the local `api` service was rebuilt/recreated; the final runtime build ID `2055e5dd442a807c` matches workspace source. `/health` returned HTTP 200. PostgreSQL/pgvector remained healthy at 26 papers, 1,687 chunks, 1,687 embeddings, and pgvector 0.8.7. No PDF re-ingestion, re-embedding, migration, volume deletion, Worker deployment, or Cloudflare policy change occurred.

A real local Qwen3:4b sample made 15 serial Agent attempts with a 30-second per-case limit and 512-token cap (one direct API smoke used a 95-second client cap and completed in 3.3 seconds). Fourteen attempts answered; one pre-fix D04 action failed with `TOOL_ARGUMENT_ERROR` because Qwen supplied `document_ids: []`, allowed by the Agent schema but rejected by the search tool. The Agent now normalizes an empty optional filter to `None` and advertises a non-empty array when supplied. The same D04 case then answered. All answered cases had zero structurally invalid citations. Regression tests cover the empty-filter defect.

A second confirmed issue was that structured INFO diagnostics were suppressed by the container root logger. Diagnostics now write sanitized JSON lines to stdout; a deterministic API request produced a visible request-correlated event. Backend tests: 137 passed (excluding the intent-routing module with a missing `evaluation/intent-routing/cases.json` fixture); Ruff and compileall passed. Reliability-runner tests: 10 passed. Frontend lint/build and 10 Worker tests passed earlier in this mission.

This is **VERIFIED - LOCAL**, not hosted end-to-end verification. Matrix cases are unreviewed, so semantic answer relevance and claim-to-citation support remain **NEEDS HUMAN REVIEW**. The owner-reported request over 20 minutes remains **NOT VERIFIED ? request did not complete within the observation window**. No authenticated browser/Worker/Tunnel request was tested. Cloudflared was running at the final check but recent logs were empty; its edge connection is unverified. See [execution baseline](../evaluation/reliability/AGENT_EXECUTION_BASELINE.md), [timeout and cancellation report](../evaluation/reliability/TIMEOUT_AND_CANCELLATION_REPORT.md), and [final reliability report](../evaluation/reliability/AGENT_RELIABILITY_FINAL_REPORT.md).

## Generic definition retrieval investigation — 2026-12-09

**Diagnosis.** The generic definition detector recognized only selected domain terms, so `definition of GMRA`
did not use its intended branch. Dense pgvector still returned the Zhu book at rank 3, and Research Agent
passed its search results directly as evidence (the Literature Q&A evidence selector was not on this route).
The model's `P3` request-local source alias was then treated as a persisted document ID and failed lookup.
After alias mapping, `read_chunks(page=250)` used 250 as chunk-list pagination and returned a chunk from
physical PDF page 147. Bounded retries also showed unrelated model searches/page requests. These establish
separate intent, action-ID, pagination, and orchestration problems; a book ranking multiplier alone did not
address the complete failure.

**Local implementation and verification.** Direct single-target definitions now have generic English/Chinese
intent parsing without a concept whitelist. The local Research Agent source merges bounded pgvector and
PostgreSQL `simple` full-text candidates using reciprocal-rank fusion, exact normalized target presence, and
a same-sentence generic definition cue. It prefetches up to four supporting target-bearing passages from the
original question and disables follow-up retrieval tools for that turn. It does not infer source authority
from author or filename. Ordinary queries retain the existing dense path. Backend tests: **169 passed**;
Ruff passed. A bounded local-source Qwen `qwen3:4b` replay of `definition of GMRA` returned an answer in
14.073 seconds with one structurally valid Zhu-book citation to physical PDF page 201 and zero invalid
citations. The answer body and source passage were not retained, so claim-level semantic support remains
unreviewed.

**Comparative retrieval evidence and limits.** In a seven-query top-five comparison (GMRA, E-CARGO, GRA,
role, qualification, cooperation, conflict), the automatic count of passages containing both the target and
a same-sentence generic definition cue changed from dense baseline `1, 2, 0, 2, 0, 1, 3` to experiment
`5, 5, 5, 5, 5, 5, 5`. For GMRA, Zhu-book passages in the top five changed from 1 to 3. These are text-feature
proxy counts, not human-reviewed Recall@K/MRR/nDCG or evidence of answer-quality improvement. Retrieval
query time was about 17–49 ms dense and 298–449 ms experimental, excluding per-process encoder loading.
PostgreSQL full-text candidates currently use no dedicated GIN index. Review relevant passages and test
larger-corpus performance before treating this strategy as a quality improvement.

**Deployment boundary.** The running API image copies backend source and has no backend source bind mount.
At the initial investigation the image was stale. A follow-up rebuilt/recreated only the local `api` service
with the current source; PostgreSQL and `cloudflared-dev` remained running. `/health` returned `healthy`, the
definition module imported in the container, and the bounded Qwen result above was reproduced against this
rebuilt API. Anonymous frontend access still redirected to Cloudflare Access (HTTP 302), and anonymous
backend hostname access returned HTTP 401. The browser-control host was unavailable, so authenticated page
and Worker-to-API routing could not be checked. No Worker deployment or Cloudflare setting change was needed
for this backend-only code update. The generic definition route is **VERIFIED — LOCAL**; authenticated browser
routing and semantic support remain **UNVERIFIED**.

**Next:** human-review the definition passages and answer claims; measure the FTS path at representative scale;
then review the worktree before a separately authorized local API rebuild. No deploy, commit, or push was made.

### Data addition and ranking priority — 2026-12-03

After that evaluation snapshot, imported the user-provided Zhu E-CARGO/RBC PDF into the local corpus. It produced 675 chunks and 675 pinned 384-D embeddings from 389 physical pages. The database now holds 26 papers, 1,687 chunks, 1,687 embeddings, and 2 section records. The classifier labeled 11 chunks `MAIN_CONTENT` and 664 `BIBLIOGRAPHY`; ordinary research queries filter the bibliography section unless references are explicitly requested. This section classification has not been manually audited. The prior 1,012 chunks/vectors were preserved; their chunk-ID digest is unchanged. The added paper has `retrieval_weight=1.05`; all other papers remain at 1.0. Search uses this only to rerank a bounded pgvector candidate pool, while response cosine scores and evidence thresholds remain unchanged. Local semantic retrieval returned HTTP 200 and a global top-five query included the new paper at ranks 1 and 3. See [ADR-018](../DECISIONS.md) and [PROJECT_STATE.md](../PROJECT_STATE.md) for implementation details and test results.

## 1. Project Overview

E-CARGO AI Platform is intended to help two different user groups work with E-CARGO and Role-Based Collaboration (RBC): researchers who need literature-grounded research support, and practitioners who need help deciding whether and how E-CARGO can represent a real problem.

The product's intended distinction is domain-guided, constraint-aware, evidence-supported, and verifiable assistance. The platform should be able to say that E-CARGO is unsuitable or that evidence is insufficient. It must distinguish user-confirmed facts, AI-inferred assumptions, missing information, domain-model requirements, and independently verified conditions.

The current user-facing application is named **E-CARGO Research Copilot**. Some internal identifiers and historical records retain the legacy Knowledge Agent wording. The **Solution Advisor** is a future product direction, not an implemented feature set. Most existing development is shared knowledge infrastructure and Research Copilot work.

## 2. Product Modules and Shared Infrastructure

### Module 1 — E-CARGO Solution Advisor

**Audience:** enterprise users, industry researchers, developers, optimization practitioners, and people who may not know E-CARGO terminology.

**Objective:** understand a business problem, assess E-CARGO applicability, discover and validate requirements, then guide a user toward a structured and reviewable E-CARGO-based solution where appropriate.

The intended capabilities are business problem understanding; applicability assessment; requirement and constraint discovery; completeness and consistency checking; model selection; mathematical formulation; solver integration; independent solution verification; explainable proposals; and persistent, versioned workspaces. The first strategic priority is the **E-CARGO Constraint Discovery Engine**. Candidate categories such as agents, roles, qualifications, role demand, capacity, cooperation, conflict, availability, dependencies, and objectives must be selected based on the problem and reviewed domain evidence. They are not universal assumptions.

**Current status:** no Solution Advisor API, schema, workflow, or UI was found in the current repository. This module is planned work.

### Module 2 — E-CARGO Research Copilot

**Audience:** E-CARGO/RBC researchers, graduate students, research assistants, and academic researchers.

**Objective:** support learning and literature research with indexed academic sources, retrieval, cited answers, and bounded research tools.

The repository currently contains PDF-based academic data, local embeddings, lexical and semantic search, a grounded RAG route, a bounded research-agent route, and a React interface for chat, documents, and source chunks. It does not yet provide a complete research workspace, reliable multi-paper comparison, research-gap analysis, manuscript checking, or evidence-based academic-writing workflow.

### Shared infrastructure

FastAPI, PostgreSQL/pgvector, document extraction, model-scoped embeddings, source provenance, local Ollama inference, the React client, and deployment/security mechanisms are shared capabilities. They are counted once in this roadmap. Shared public research knowledge must remain separate from private user/project data; the current schema does not implement per-user or per-project data isolation.

The existing Research Copilot MVP constraints remain in force unless the owner approves a separate architectural decision: evidence-grounded academic RAG, no invented scholarship, no arbitrary code execution, and no GMRA solving, optimization, experiment execution, or automatic mathematical-model generation in the current MVP.

## 3. Current Implementation Snapshot

### Repository and audit boundary

- Canonical repository: [`TommyKeGong/E-CARGO-AI-Support-Platform`](https://github.com/TommyKeGong/E-CARGO-AI-Support-Platform); the requested `E-CARGOEnterpriseAISupportAgent` URL now redirects to it. Branch `main`.
- Audit baseline: `b6f78157ad71517f3641830ed5468f36eb5738e5`.
- The working tree was clean at the beginning of this audit. The audit changed documentation only.
- Source PDFs remain local and ignored; no PDF was staged or read into this roadmap.
- The current code and read-only environment checks were inspected. Historical `PROJECT_STATE.md`, evaluation documents, and README statements were treated as historical evidence, not automatic proof of current operation.

### Current environment observations

| Area | Current observation | Evidence and limit |
|---|---|---|
| Windows Python | Python 3.13.5 is installed; Python 3.12 is not available through the launcher. | The backend declares `requires-python = ">=3.12,<3.13"`, so the host Python is outside the supported range. No package was installed. |
| Backend container | Python 3.12.16; active API image copies source and is healthy. Final build ID `2055e5dd442a807c` matches workspace source. | `GET /health` returned HTTP 200 after the final API-only rebuild. No backend source bind mount is configured. |
| Frontend runtime | Node.js 26.13.0; npm 11.20.0 via `npm.cmd`. | PowerShell blocked the `npm.ps1` shim under the active execution policy; the existing `.cmd` shim worked. No policy was changed. |
| Docker | Docker client/server 29.9.2; Compose v5.6.1. | Current Compose status showed API and PostgreSQL healthy. The dedicated `cloudflared-dev` container was running when checked with both project Compose files. |
| PostgreSQL | PostgreSQL 16.15; pgvector 0.8.7. | Read-only SQL. Alembic version table reported `0004_embedding_revision`. |
| Academic corpus | 26 papers, 1,687 chunks, 1,687 model-scoped embeddings. | Read-only counts after bounded inference; no paper text or PDF content is included here. |
| Embeddings | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, 384 dimensions. | Confirmed from database rows and source configuration. The legacy `paper_chunks.embedding vector(512)` remains separate/reserved. |
| Ollama | Ollama 0.40.21; `qwen3:4b` and `qwen3:8b` listed; `qwen3:4b` observed on GPU. | Fifteen serial local Research Agent attempts used Qwen3:4b; see the reliability report. This is local functional evidence, not a quality benchmark. |
| Frontend checks | ESLint passed; Cloudflare-mode TypeScript/Vite build passed; 20 Node tests passed in the latest quality audit. | Latest commands/results are recorded in `PROJECT_STATE.md`; these verify local code/build contracts, not a deployed signed-in browser session. |
| Backend tests | 137 passed after the final code change; Ruff and Python compilation passed. | `tests/test_intent_routing.py` was excluded because `evaluation/intent-routing/cases.json` is missing. See the latest reliability report. |
| CI | No `.github/workflows` directory was found. | Automated GitHub Actions verification was not observed. |
| Private Worker | Wrangler read-only deployment listing showed `ecargo-rag-dev` version `a61771ca-03d2-4b4a-8452-4ce462fc71fa` at 100%. A read-only secret listing showed both required secret names; no values were read. | Deployment and secret presence verified via Wrangler. An authenticated browser chat was not repeated in this audit. |
| Access edge | Anonymous frontend request returned HTTP 302; anonymous API-host request returned HTTP 401. | These checks verify unauthenticated denial/redirect, not the authenticated user experience. Earlier authenticated checks are recorded in `PROJECT_STATE.md`. |
| Cloudflare Tunnel | Connector container was running. Its logs contained seven successful connection registrations and five remote QUIC stream-closure warnings; the affected connections were followed by new registrations. | The warning cause is not established. A current signed-in Worker-to-FastAPI request was not repeated. Do not infer a root cause from these logs alone. |

### Current source inventory

| Component | What the source implements | Current status |
|---|---|---|
| API and health | FastAPI routes for liveness, papers, document management, RAG, and Research Agent. `/health` is liveness-only; it does not query PostgreSQL or Ollama. | **VERIFIED — LOCAL** for the liveness route; API container is healthy. |
| Data model | `papers`, `paper_sections`, `paper_chunks`, and model/revision-scoped `chunk_embeddings`; four Alembic migrations. No session, user, or workspace tables. | **VERIFIED — INTEGRATED** for the existing schema/data snapshot. The legacy corpus has 0 section rows and 0 linked chunks; new-ingestion section recording is now locally verified by deterministic fixtures. |
| PDF ingestion | PyMuPDF text extraction; physical PDF page mapping; SHA-256 identity; deterministic page-bounded word chunking (350 target / 50 overlap); duplicate skip. Upload validation and transactional deletion are present. | **VERIFIED — INTEGRATED** by existing corpus and historical test records; current backend tests were not rerun. Scanned-document OCR is not implemented. |
| Embedding storage | Pinned 384-dimensional Sentence Transformers model; model/revision filtering; 1,012 persisted embeddings. | **VERIFIED — INTEGRATED** for the current corpus and schema. |
| Semantic retrieval path | pgvector cosine search remains the ordinary-query path; definition queries use the specialized dense/FTS path. | **VERIFIED - LOCAL** for bounded Qwen retrieval and generation. Relevance labels and semantic support remain unreviewed. |
| Keyword search | Bounded PostgreSQL `ILIKE` search. | **IMPLEMENTED — UNVERIFIED** in this audit; it is not full-text search. |
| Hybrid retrieval | Phase 3 evaluation has general candidates; direct single-target definition retrieval in the local Research Agent source merges bounded dense and PostgreSQL full-text ranks with RRF. | **IN PROGRESS**; definition route is deployed to the local API and tested, but labels are unreviewed and no quality improvement is claimed. |
| RAG generation | Evidence selection, Ollama structured output, request-scoped citation mapping, strict persisted provenance validation, and request diagnostics. | **VERIFIED ? LOCAL** for bounded Research Agent inference. Fourteen of fifteen attempts answered; one pre-fix tool argument failure was corrected and live-retested. Semantic answer quality remains **NEEDS HUMAN REVIEW**. |
| Ollama | **VERIFIED ? LOCAL** | The configured `qwen3:4b` model produced real local Research Agent responses. Model quality remains human-unreviewed. |
| Intent routing | Shared deterministic routing for standalone conversation/help, narrow optional general generation, research, and contextual follow-up. | **VERIFIED — LOCAL** by the historical 102-test run and frontend tests; a current backend test rerun was blocked by the missing test runner. |
| Research Agent | Request-scoped, bounded, read-only tool agent. Source exposes five tools: `search_papers`, `list_papers`, `get_document`, `read_chunks`, and `get_page_context`. | **VERIFIED - LOCAL** for one bounded pipeline completion and structural citation provenance. Live answer relevance/semantic support is **UNVERIFIED**. Tool count conflicts with the two-tool MVP rule in `AGENTS.md` and the Skill. |
| Frontend | React/Vite/Tailwind single-page UI with Research Chat, Document Library, Source Chunks, Literature QA and Research Agent modes, responsive layout, citations/evidence, loading/error states, and supplied avatar assets. | **VERIFIED — LOCAL** for lint, build, and 14 frontend tests. Full authenticated browser flow was not reverified in this audit. |
| Cloudflare Worker | Static Assets plus an explicit API route/method allowlist, Service Token injection from Worker Secrets, bounded request/response handling, time limit, and rate limiting. | **DEPLOYED — VERIFIED** for the deployed version listing and anonymous Access redirect; authenticated chat behavior was not repeated here. |
| Access and backend authorization | Cloudflare Access protects the development host; Worker-to-backend Service Auth protects the API hostname. FastAPI itself has no user authentication or per-user document authorization. | **IN PROGRESS**; appropriate only for the current private development boundary, not general enterprise multi-user release. |

### Repository evidence index

Links below identify the implementation surface. Test files are evidence of available coverage, not proof that every test passed in this audit.

| Area | Source and test evidence |
|---|---|
| FastAPI, health, request/response contracts | [`backend/app/main.py`](../backend/app/main.py), [`backend/app/schemas.py`](../backend/app/schemas.py), [`backend/tests/test_health.py`](../backend/tests/test_health.py) |
| Database models and schema | [`backend/app/models.py`](../backend/app/models.py), [`backend/app/db.py`](../backend/app/db.py), [`backend/alembic/versions/0001_academic_corpus.py`](../backend/alembic/versions/0001_academic_corpus.py), [`backend/alembic/versions/0003_chunk_embeddings.py`](../backend/alembic/versions/0003_chunk_embeddings.py), [`backend/alembic/versions/0004_embedding_revision.py`](../backend/alembic/versions/0004_embedding_revision.py) |
| PDF ingestion and batch entry point | [`backend/app/ingestion/pdf.py`](../backend/app/ingestion/pdf.py), [`backend/app/ingestion/service.py`](../backend/app/ingestion/service.py), [`backend/app/ingestion/cli.py`](../backend/app/ingestion/cli.py), [`backend/tests/test_pdf_ingestion.py`](../backend/tests/test_pdf_ingestion.py), [`backend/tests/test_database_ingestion.py`](../backend/tests/test_database_ingestion.py) |
| Embedding and semantic retrieval | [`backend/app/embeddings/local.py`](../backend/app/embeddings/local.py), [`backend/tests/test_embeddings.py`](../backend/tests/test_embeddings.py), [`backend/tests/test_papers_api.py`](../backend/tests/test_papers_api.py) |
| RAG, evidence, citation validation, and providers | [`backend/app/rag/orchestrator.py`](../backend/app/rag/orchestrator.py), [`backend/app/rag/evidence.py`](../backend/app/rag/evidence.py), [`backend/app/rag/citations.py`](../backend/app/rag/citations.py), [`backend/app/rag/providers.py`](../backend/app/rag/providers.py), [`backend/tests/test_rag.py`](../backend/tests/test_rag.py) |
| Agent tools and policy | [`backend/app/rag/agent.py`](../backend/app/rag/agent.py), [`backend/app/research_tools.py`](../backend/app/research_tools.py), [`backend/tests/test_agent.py`](../backend/tests/test_agent.py), [`backend/tests/test_research_tools.py`](../backend/tests/test_research_tools.py) |
| Intent routing | [`backend/app/rag/intent.py`](../backend/app/rag/intent.py), [`backend/tests/test_intent_routing.py`](../backend/tests/test_intent_routing.py) |
| Frontend and Worker | [`frontend/src/App.tsx`](../frontend/src/App.tsx), [`frontend/src/api.ts`](../frontend/src/api.ts), [`frontend/src/worker.ts`](../frontend/src/worker.ts), [`frontend/wrangler.dev.jsonc`](../frontend/wrangler.dev.jsonc), [`frontend/tests/assistant-avatar.test.mjs`](../frontend/tests/assistant-avatar.test.mjs), [`frontend/tests/cloudflare-config.test.mjs`](../frontend/tests/cloudflare-config.test.mjs), [`frontend/tests/worker.test.mjs`](../frontend/tests/worker.test.mjs) |
| Compose and private deployment | [`docker-compose.yml`](../docker-compose.yml), [`docker-compose.cloudflare-dev.yml`](../docker-compose.cloudflare-dev.yml), [`docs/cloudflare-dev.md`](cloudflare-dev.md) |
| Evaluation artifacts | [`evaluation/phase3/FINAL_REPORT.md`](../evaluation/phase3/FINAL_REPORT.md), [`evaluation/phase3/RETRIEVAL_COMPARISON.md`](../evaluation/phase3/RETRIEVAL_COMPARISON.md), [`evaluation/phase3/CITATION_EVALUATION.md`](../evaluation/phase3/CITATION_EVALUATION.md), [`evaluation/phase3/benchmark.jsonl`](../evaluation/phase3/benchmark.jsonl) |

### RAG request disposition (2026-12-02 baseline; see latest quality engineering update above)

The owner-reported request that exceeded 20 minutes remains **NOT VERIFIED ? request did not complete within the observation window**. On 2026-12-02, two separate bounded diagnostics were run; they did not retry that owner-reported request:

- Literature Q&A: same dense pgvector path as `/api/v1/ask`; 5 retrieved, 2 selected (cosine 0.5516 and 0.4755), three below the existing 0.45 selector floor. The selected texts did not show literal E-CARGO or simple definition/role/collaboration terms in a privacy-preserving diagnostic. The Qwen provider hit a 25-second hard deadline and returned `ProviderTimeoutError`; no answer, citation parsing, or validation occurred. The earlier user-observed "Insufficient" response was not reproduced.
- Research Agent: first Qwen planning step hit a 12-second deadline; 0 tool calls, 0 retrieved evidence, and no citation generation or validation. The earlier user-observed invalid citation was not reproduced.
- Read-only corpus counts found exact `E-CARGO` mentions in 163 chunks across 19 papers. The dense top five therefore missed a potentially relevant part of the corpus. This establishes a query-specific relevance gap, not that every matching chunk supports the definition.
- A more specific dense query changed the top results but did not put the benchmark's proposed E-CARGO definition chunk in the top ten. The Phase 3 hybrid/phrase ranking remains an experimental candidate: its labels are automatic, not human-reviewed, and its lexical stage used sequential scans. No production retrieval strategy was changed.

The source currently exposes Literature Q&A and Research Agent only; it does not contain a distinct E-CARGO mode. The owner's reported successful E-CARGO mode could not be traced or tested in this checkout and is not treated as a verified grounded answer.

## 4. Development Milestone Overview

The dashboard contains 12 stages. Statuses describe the stage as a whole, not every task within it. “Planned” means the roadmap defines future work; it does not mean code exists.

| Stage | Module | Objective | Status | Evidence | Dependencies | Priority |
|---|---|---|---|---|---|---|
| 0 | Shared governance | Maintain an evidence-based product and engineering baseline. | **VERIFIED — LOCAL** | This audit, current runtime checks, and this reviewed roadmap. | Ongoing state updates. | P0 |
| 1 | Shared infrastructure | Preserve and operate authorized paper ingestion and pgvector knowledge storage. | **VERIFIED ? INTEGRATED** | 26 papers, 1,687 chunks, 1,687 vectors; PostgreSQL/pgvector healthy. | Rights metadata and repeatable backend tests. | P0 |
| 2 | Shared / Research Copilot | Retrieve evidence and produce cited research answers with measured quality. | **IN PROGRESS** | Fifteen bounded local Agent attempts: fourteen answered, one pre-fix empty-filter tool error corrected; all citations structurally valid. Semantic support, human labels, the historical long request, and hosted path remain unverified. | Human-reviewed labels, semantic citation review, hosted route verification. | P0 |
| 3 | Research Copilot | Deliver a usable literature chat, paper library, source inspection, and bounded agent. | **IN PROGRESS** | Frontend checks pass; routes and components exist; user/session persistence and current authenticated end-to-end flow remain incomplete/unverified. | Stage 2 quality, tool-policy decision, identity/security boundary. | P1 |
| 4 | Research Copilot | Add persistent research workspaces, comparison, gap exploration, writing, and manuscript review. | **PLANNED** | No corresponding workspace or writing pipeline found. | Stage 3; evidence and citation evaluation. | P2 |
| 5 | Solution Advisor | Intake business problems and assess E-CARGO applicability. | **PLANNED** | No Advisor endpoints, schemas, or UI found. | Approved domain ontology and structured problem contract. | P1 |
| 6 | Solution Advisor | Discover relevant E-CARGO constraints and missing/contradictory requirements. | **PLANNED** | Strategic direction defined in the owner brief; no code found. | Stage 5; domain-reviewed constraint taxonomy. | P1 — strategic |
| 7 | Solution Advisor | Select a suitable E-CARGO model and generate a reviewable formulation. | **PLANNED** | No model catalog or formulation implementation found. | Stages 5–6; expert-reviewed formal rules. | P2 |
| 8 | Solution Advisor | Integrate bounded solvers and independently verify feasibility/results. | **PLANNED** | No solver implementation or solver dependency found. | Stage 7; sandbox, resource policy, independent validators. | P2 |
| 9 | Solution Advisor | Provide guided UX and versioned project workspaces. | **PLANNED** | No Advisor workflow/workspace found. | Stages 5–8; identity and data isolation. | P2 |
| 10 | Cross-module evaluation | Measure research quality and Advisor value against comparable baselines. | **IN PROGRESS** | Research retrieval benchmark exists but labels are automatic/provisional; no Advisor comparison exists. | Human-reviewed sets, baselines, evaluation protocols. | P1 |
| 11 | Security / deployment | Protect users, documents, projects, services, and operational data. | **IN PROGRESS** | Private Access/Service Auth Worker deployment; local-only API/DB ports; no app-level tenancy or recovery evidence. | Data classification, authorization design, backup/restore, monitoring. | P0 before broader access |

## 5. Detailed Development Roadmap

### Stage 0 — Architecture, audit, and progress baseline

- **Module:** Shared governance.
- **Objective / user problem:** Give maintainers a truthful view of what exists and a durable plan for the two products.
- **Scope and deliverables:** Product/module boundaries; evidence-backed status inventory; canonical milestone table; progress protocol; documentation ownership.
- **Implementation tasks:**
  - [x] Inspect repository, current source, tests, configuration, and safe runtime status.
  - [x] Define Research Copilot and future Solution Advisor boundaries without counting infrastructure twice.
  - [x] Create this roadmap and record the live RAG request as unresolved.
  - [ ] Resolve the mismatch between the fixed two-tool instruction and the five-tool Research Agent implementation.
- **Dependencies:** None for the baseline; future architecture changes require owner approval.
- **Acceptance criteria:** Each status has source or runtime evidence; historical and current results are separated; all stages have dependencies and measurable acceptance criteria; roadmap and handoff stay synchronized.
- **Current status / verification evidence:** **VERIFIED — LOCAL** for the audit and roadmap artifact. Frontend lint/build and 14 frontend tests passed in this session. Backend tests could not be rerun.
- **Risks:** Stale documents can overstate current functionality or deployment readiness.
- **Next tasks:** Keep the audit snapshot date, evidence, and decisions current after each milestone.

### Stage 1 — Shared academic knowledge infrastructure

- **Module:** Shared infrastructure, primarily supporting Research Copilot.
- **Objective / user problem:** Preserve authorized academic sources and trace indexed evidence back to stable document/page/chunk identities.
- **Scope and deliverables:** PDF extraction, page tracking, deterministic chunking, content-hash identity, PostgreSQL schema/migrations, model-scoped embedding storage, import diagnostics.
- **Implementation tasks:**
  - [x] Maintain the current PostgreSQL/pgvector corpus and pinned 384-dimensional embedding set.
  - [x] Preserve source PDFs outside Git and mount the local corpus read-only in Compose.
  - [ ] Add reviewed rights/provenance metadata for every source before redistribution or wider sharing.
  - [ ] Verify malformed, encrypted, scanned/image-only, unusually large, and partially extractable PDFs.
  - [x] Add conservative PDF bibliography/appendix section detection and section-linked chunks for newly ingested PDFs; keep ambiguous and layout-free text `UNKNOWN`.
  - [ ] Prepare and review a dry-run classification/backfill for the existing corpus; do not update rows until mixed boundaries and page mismatches are resolved and a rollback plan is approved.
  - [ ] Re-run idempotency, failed-file, rollback, and persistence checks in a supported Python test environment.
- **Dependencies:** Authorized source corpus; PostgreSQL/pgvector; supported backend runtime.
- **Acceptance criteria:** An approved fixture corpus can be ingested repeatedly without duplicate document/chunk/vector records; extraction failures are individually visible; page references are physical and accurate; model ID/revision/dimension are recorded and queried consistently; confirmed bibliography is excluded from normal retrieval; ambiguous chunks remain available as `UNKNOWN`; restart preserves counts.
- **Current status / verification evidence:** **VERIFIED — LOCAL** for synthetic PDF heading/layout classification, same-page section splitting, database section associations, and bibliography-filter query tests (138 backend/Phase 3 tests passed in Python 3.12). Existing integrated data remains 25 papers, 1,012 chunks, 1,012 vectors, and **0 sections / 0 linked chunks**. No existing data changed.
- **Risks:** Text extraction is not OCR; section detection is heuristic and does not cover every layout; rights status defaults to `unknown`; bibliographic fields are intentionally not inferred; the legacy bibliography inventory is a page-range estimate with three alignment mismatches.
- **Next tasks:** Review bibliography audit estimates and create a dry-run/backfill procedure only after human review and rollback planning.

### Stage 2 — Retrieval, evidence, and grounded RAG

- **Module:** Shared retrieval infrastructure and Research Copilot.
- **Objective / user problem:** Find relevant evidence and answer research questions without inventing sources or overstating support.
- **Scope and deliverables:** Dense pgvector retrieval; lexical search; candidate hybrid retrieval; query expansion/ranking experiments; evidence selection; prompt construction; answer generation; citations; abstention and reliability evaluation.
- **Implementation tasks:**
  - [x] Keep the current production ask path on revision-scoped dense pgvector retrieval.
  - [x] Keep bounded evidence selection and server-side structural citation validation.
  - [ ] Treat the user-reported >20-minute Qwen request as **NOT VERIFIED**; investigate timing by stage only in a separate, explicitly bounded diagnostic task.
  - [ ] Create human-reviewed relevance and claim/evidence labels, including unsupported and false-premise questions, with a held-out split.
  - [ ] Compare dense and hybrid approaches on the reviewed set before changing production retrieval.
  - [ ] Add repeatable timeout, provider failure, missing-model, malformed-output, and citation regression checks.
  - [x] Separate original user intent from follow-up retrieval context; isolate Agent tool results from final-answer instructions and map prompt-local citation aliases to verified evidence.
  - [x] Add a nine-query answer-relevance/topic-drift review set and deterministic output-leakage checks.
  - [ ] Measure false acceptance, false abstention, citation provenance, semantic support, and p50/p95 latency separately.
- **Dependencies:** Stage 1; supported Python test runner; reviewer-approved dataset; local model reliability.
- **Acceptance criteria:** Every returned citation resolves to a persisted source and request-selected evidence; unsupported citations are rejected; formal retrieval metrics use human-verified labels and explicit numerators/denominators; claim support and abstention results are separately reported; a hanging request has a bounded timeout and a diagnosable stage trace. Establish numeric quality/SLO thresholds after the human-reviewed baseline rather than copying proxy results.
- **Current status / verification evidence:** **IN PROGRESS**. pgvector extension and vectors are present, and the retrieval/RAG code exists. The current live RAG request is **NOT VERIFIED — request did not complete within the observation window** per owner report. Existing 32-question evaluation has 28 automatic supported-source proposals, 4 unsupported prompts, 27 target chunk IDs, and zero human-verified labels. Reported retrieval metrics are provisional only: dense p50/p95 21.81/50.78 ms; hybrid phrase p50/p95 285.73/353.30 ms; proxy Chunk Recall@3/MRR@5/nDCG@5 0.143/0.077/0.119 dense and 0.500/0.430/0.492 hybrid phrase. They do not establish real quality improvement.
- **Current status / verification evidence:** **IN PROGRESS**. pgvector extension and vectors are present, and the retrieval/RAG code exists. The current live RAG request is **NOT VERIFIED — request did not complete within the observation window** per owner report. The reliability matrix now has 63 candidates across ten categories, all unlabeled and requiring review. Existing 32-question evaluation has 28 automatic supported-source proposals, 4 unsupported prompts, 27 target chunk IDs, and zero human-verified labels. Reported retrieval metrics are provisional only: dense p50/p95 21.81/50.78 ms; hybrid phrase p50/p95 285.73/353.30 ms; proxy Chunk Recall@3/MRR@5/nDCG@5 0.143/0.077/0.119 dense and 0.500/0.430/0.492 hybrid phrase. They do not establish real quality improvement.
- **Risks:** Structurally valid citation provenance does not establish semantic entailment or answer relevance. The narrow internal-state guard is not a semantic validator; the owner-reported answers were not reproduced after the fix. One-off latency and automatically proposed labels cannot establish a performance or quality claim.
- **Next tasks:** Have reviewers label answer relevance, retrieval evidence, and claim support; then run one bounded end-to-end answer verification after the prompt/interface change is deployed through the approved development workflow.

### Stage 3 — Research Copilot core experience

- **Module:** Research Copilot.
- **Objective / user problem:** Help a researcher find and inspect academic evidence through a coherent interface.
- **Scope and deliverables:** Research chat; Paper Library; source-chunk/page-context view; Literature QA and bounded Research Agent modes; citations/evidence; loading/error feedback; browser-local chats.
- **Implementation tasks:**
  - [x] Provide Chat, Document Library, and Source Chunks UI views.
  - [x] Provide bounded PDF upload/list/detail/chunk/delete APIs and corresponding library actions for private use.
  - [x] Display citations, selected evidence, error states, and progress status without claiming to stream hidden model reasoning.
  - [ ] Decide whether to retain exactly two MVP business tools or formally approve/document the five current read-only Agent tools.
  - [ ] Define backend session persistence and request-history limits; current sessions exist only in browser memory.
  - [ ] Reverify the authenticated end-to-end UI flow against the current deployed Worker after the RAG reliability issue is resolved.
- **Dependencies:** Stages 1–2; identity/data policy; agreed Agent tool contract.
- **Acceptance criteria:** A signed-in researcher can ask an answerable question, see a bounded answer and provenance-matched citations, inspect source chunks, and receive a clear abstention/error when evidence/provider is unavailable; chat state behavior is documented and survives the intended lifecycle; all Agent actions remain read-only, allowlisted, validated, and capped.
- **Current status / verification evidence:** **IN PROGRESS**. Frontend ESLint, Cloudflare build, and 14 Node tests passed. Prior `PROJECT_STATE.md` records a signed-in browser session and Agent result; this audit did not replay authenticated chat. Frontend chats are not stored in PostgreSQL.
- **Risks:** The current API has no user/session identity or per-document authorization. The five-tool implementation conflicts with the repository's two-tool MVP rule.
- **Next tasks:** Resolve tool-policy mismatch and choose whether sessions are ephemeral or persisted before expanding the research workflow.

### Stage 4 — Advanced Research Copilot

- **Module:** Research Copilot.
- **Objective / user problem:** Move from individual Q&A to reproducible, source-linked research work.
- **Scope and deliverables:** Persistent research workspaces; multi-paper comparison matrix; research-gap exploration; evidence-backed Related Work drafting; citation verification; manuscript consistency checking; export.
- **Implementation tasks:**
  - [ ] Define a workspace/session/source schema with access-control and provenance requirements.
  - [ ] Define comparison dimensions and missing-evidence behavior before generating cross-paper claims.
  - [ ] Build claim-to-source review and citation export only after Stage 2 labels and citation policy are in place.
  - [ ] Add manuscript upload/retention controls and a documented export format if approved.
- **Dependencies:** Stages 2–3; Stage 11 identity and data isolation.
- **Acceptance criteria:** Every comparison row and drafted claim is traceable to reviewed source spans; missing sources remain explicit; generated bibliographic fields are never guessed; a user can reproduce an artifact from a saved workspace version.
- **Current status / verification evidence:** **PLANNED**. No persisted workspace, comparison, research-gap, manuscript, or writing workflow was found.
- **Risks:** Unsupported synthesis can look authoritative even when individual citations are structurally valid.
- **Next tasks:** Draft a minimal, citation-first multi-paper comparison contract after Stage 2 evaluation is usable.

### Stage 5 — Solution Advisor problem intake and applicability

- **Module:** Solution Advisor.
- **Objective / user problem:** Let a non-specialist describe a problem and learn whether E-CARGO is a suitable approach.
- **Scope and deliverables:** Business-problem intake; structured problem representation; agent/role candidates; clarifying questions; applicability assessment; alternatives or an explicit “not suitable / insufficient information” outcome.
- **Implementation tasks:**
  - [ ] Define a versioned problem schema that separates raw user statements from normalized fields.
  - [ ] Tag every field as user-confirmed, AI-inferred, missing, or independently validated.
  - [ ] Define applicability criteria from reviewed E-CARGO literature and domain experts.
  - [ ] Define a safe alternative/refer-out response for non-E-CARGO problems.
- **Dependencies:** A reviewed domain source set; Stage 6 taxonomy design; identity/workspace decision for saved problems.
- **Acceptance criteria:** For a reviewed problem set, the system identifies missing inputs and explains applicability with traceable domain support; it can abstain or recommend another method; no AI-inferred assumption is silently presented as user-confirmed.
- **Current status / verification evidence:** **PLANNED**. No Advisor route, problem schema, or intake UI was found.
- **Risks:** Generic LLM problem parsing may silently normalize away critical requirements.
- **Next tasks:** Specify the problem schema and create a small expert-reviewed intake set before implementing an agent.

### Stage 6 — E-CARGO Constraint Discovery Engine

- **Module:** Solution Advisor; first strategic priority.
- **Objective / user problem:** Identify which requirements matter for the described problem and surface omissions, assumptions, and contradictions.
- **Scope and deliverables:** Reviewed constraint taxonomy; agent/role/qualification/capacity/demand attributes; relevant cooperation/conflict/availability/dependency constraints; objective candidates; completeness and consistency checks; clarification workflow.
- **Implementation tasks:**
  - [ ] Build a versioned taxonomy grounded in authorized E-CARGO/GRA/GMRA sources and domain review.
  - [ ] For each candidate constraint, define applicability conditions, required inputs, units/types, and validation rules.
  - [ ] Preserve requirement provenance and confidence; keep assumptions and missing fields visible.
  - [ ] Add conflict detection and ask targeted follow-up questions rather than filling gaps silently.
  - [ ] Compare against a general-purpose LLM baseline using the same problem statements and tool/model budget.
- **Dependencies:** Stage 5; reviewed domain experts and source material; safe project-data model.
- **Acceptance criteria:** On a human-adjudicated problem set, report per-category precision/recall and exact denominators for required, irrelevant, missing, and contradictory constraints; 100% of unconfirmed assumptions remain explicitly labelled; reviewers can trace each domain rule to an approved source; numeric pass thresholds are approved after baseline measurement.
- **Current status / verification evidence:** **PLANNED**. The taxonomy is a product direction in the owner brief only; no constraint engine was found.
- **Risks:** Treating a candidate constraint category as universal would overconstrain or misrepresent a problem.
- **Next tasks:** Start with taxonomy and annotation protocol, not solver integration.

### Stage 7 — E-CARGO model selection and formulation

- **Module:** Solution Advisor.
- **Objective / user problem:** Convert validated requirements into a reviewable formal model with justified assumptions.
- **Scope and deliverables:** Model catalog; applicability rules; variable/parameter definitions; GRA/GMRA formulation assistance; constraint definitions; evidence links; consistency checks.
- **Implementation tasks:**
  - [ ] Define a formal, versioned model catalog with explicit preconditions and exclusions.
  - [ ] Map Stage 6 confirmed requirements to model variables and constraints.
  - [ ] Generate structured model representations before any solver-specific code.
  - [ ] Validate units, domains, indexes, assumptions, and constraint references independently.
  - [ ] Require domain review and a separately approved architecture/safety decision before exposing automatic formulation generation; current MVP rules prohibit it.
- **Dependencies:** Stages 5–6; reviewed formal definitions and example models.
- **Acceptance criteria:** For a reviewed formulation benchmark, report model-selection correctness, variable/constraint agreement, unresolved assumptions, and validator outcomes with denominators; syntactic validity alone never counts as correctness.
- **Current status / verification evidence:** **PLANNED**. No model catalog or formulation implementation was found.
- **Risks:** A plausible-looking equation may be mathematically or contextually wrong.
- **Next tasks:** Assemble expert-reviewed model definitions and gold formulations before selecting a generation approach.

### Stage 8 — Solver integration and solution verification

- **Module:** Solution Advisor.
- **Objective / user problem:** Produce bounded candidate solutions and independently determine whether they satisfy the confirmed specification.
- **Scope and deliverables:** Sandboxed solver adapter; resource and timeout limits; feasibility checks; objective recomputation; infeasible/invalid/timeout/error distinctions; scenario comparison; explanation.
- **Implementation tasks:**
  - [ ] Choose solver(s), license, deployment constraints, and approved problem-size limits.
  - [ ] Define a solver-neutral problem contract and validation layer.
  - [ ] Execute solvers in an isolated, resource-bounded environment only after a separate approval.
  - [ ] Independently check returned assignments against every confirmed constraint and recompute the objective.
  - [ ] Add deterministic fixtures for feasible, infeasible, invalid, timeout, and solver-error cases.
- **Dependencies:** Stage 7; explicit safety/architecture approval; solver licensing and isolated execution boundary.
- **Acceptance criteria:** Every returned solution is independently checked; invalid or unverified results are never labelled verified; all solver outcomes have bounded runtime and explicit status; fixture outputs match independently computed validation results.
- **Current status / verification evidence:** **PLANNED**. No solver dependency, execution service, or verification code was found. Solver execution is outside the current RAG MVP.
- **Risks:** Unbounded compute, unsafe execution, license constraints, and solver success being mistaken for model correctness.
- **Next tasks:** Define the solver boundary and validation contract only after Stage 7 review.

### Stage 9 — Solution Advisor product experience and workspaces

- **Module:** Solution Advisor.
- **Objective / user problem:** Guide a first-time user from problem description to a reviewable solution proposal.
- **Scope and deliverables:** Guided intake; clarification timeline; structured model/constraint editor; validation review; solution visualization; scenario comparison; persistent project versions; export.
- **Implementation tasks:**
  - [ ] Prototype the intake and constraint-review workflow without solver calls.
  - [ ] Make confirmed facts, assumptions, missing values, and validation status visually distinct.
  - [ ] Add workspace ownership, project access controls, audit history, and version restoration.
  - [ ] Add visualization/export only for validated and provenance-linked data.
- **Dependencies:** Stages 5–8; Stage 11 identity, authorization, and isolation.
- **Acceptance criteria:** A user without E-CARGO knowledge can complete the intended review flow; every field edit is versioned; the user can inspect and correct assumptions; no visual or export presentation overstates verification.
- **Current status / verification evidence:** **PLANNED**. No Solution Advisor UI or workspace persistence was found.
- **Risks:** UI polish may hide unresolved mathematical or data-quality issues.
- **Next tasks:** Validate the intake/clarification prototype with representative users before building a full workspace.

### Stage 10 — Comparative evaluation and research validation

- **Module:** Cross-module.
- **Objective / user problem:** Demonstrate measured benefits and limitations instead of assuming a specialized platform outperforms a general LLM.
- **Scope and deliverables:** Human-reviewed Research Copilot retrieval/answer sets; Solution Advisor problem/constraint/formulation/solver set; reproducible baselines and reports.
- **Implementation tasks:**
  - [ ] Review the current 32 retrieval questions, source relevance, required claims, and sufficient-evidence labels.
  - [ ] Create a held-out set and record reviewer/adjudication method.
  - [ ] Compare Research Copilot with a general model and a retrieval-augmented general model using comparable evidence/model budgets.
  - [ ] For Solution Advisor compare: general LLM alone; LLM plus E-CARGO literature; LLM plus literature and approved solver; Solution Advisor.
  - [ ] Measure constraint coverage, applicability, formulation correctness, feasibility, unsupported assumptions, human correction effort, and completion time.
- **Dependencies:** Stages 2, 5–8; reviewers; approved model and cost boundaries.
- **Acceptance criteria:** Every metric reports numerator, denominator, missing cases, and adjudication; train/development/holdout boundaries are documented; performance claims use only held-out human-verified results; compare models under stated comparable budgets; negative results are retained.
- **Current status / verification evidence:** **IN PROGRESS** for retrieval diagnostics only. Current labels are automatically proposed and there is no holdout set; Solution Advisor comparison has not started.
- **Risks:** Confirmation bias, data leakage, small samples, and conflating structural citations with semantic support.
- **Next tasks:** Human review and holdout design are prerequisites to a formal quality claim.

### Stage 11 — Security, deployment, and operations

- **Module:** Shared infrastructure and both products.
- **Objective / user problem:** Protect academic and enterprise data and keep the service reliable in its intended deployment audience.
- **Scope and deliverables:** Authentication/authorization; user/project/document isolation; upload safety; secret management; rate/resource limits; audit-safe logging; backups/restore; monitoring; deployment rollback and availability objectives.
- **Implementation tasks:**
  - [x] Keep the existing development Worker, Access, Service Auth, and Tunnel separate from Personal RAG and production portfolio resources.
  - [x] Keep local API and PostgreSQL ports bound to loopback in Compose.
  - [ ] Add application-level user/project authorization before supporting multiple users or private user corpora.
  - [ ] Define data retention, deletion recovery, backup, restore, and incident procedures.
  - [ ] Add CI, dependency-advisory review, and deploy/rollback checks.
  - [ ] Reconcile `SITE_ACCESS_READY` documentation with code: the current Worker does not read that variable when serving static assets; Cloudflare Access is the actual edge control.
  - [ ] Investigate the reported long-running RAG request with a strict time budget and stage-level timings in a separate task; do not diagnose from service presence alone.
- **Dependencies:** Product audience, data classification, identity provider, operational ownership, and approved hosting budget.
- **Acceptance criteria:** Anonymous requests are denied at the edge; backend requests require Service Auth; users can access only authorized documents/projects; no secret appears in source, logs, or responses; upload limits and content checks are tested; backup restore and rollback are exercised; SLOs are supported by repeated measurements.
- **Current status / verification evidence:** **IN PROGRESS**. Wrangler lists a deployed private Worker and both secret names. Anonymous homepage returned 302 and anonymous backend hostname returned 401. API/database are local and healthy. FastAPI has no user auth; no per-user/project data isolation or backup/restore verification was found. The Cloudflare Tunnel container was running and has registration logs, with transient reconnect warnings; this audit did not run an authenticated end-to-end health probe.
- **Risks:** The local machine, Docker, network, API, database, and Ollama must remain available. Worker-level Service Auth authenticates the Worker, not an end user to the FastAPI database. The private allowlist is not a multi-tenant authorization model.
- **Next tasks:** Keep the current deployment private; design identity/data isolation and operational recovery before broader access.

## 6. Current Feature Inventory

### Shared infrastructure

| Feature | Status | Evidence / limitation |
|---|---|---|
| FastAPI API and liveness | **VERIFIED — LOCAL** | `/health` returned HTTP 200; it is liveness-only. |
| PostgreSQL/pgvector | **VERIFIED — INTEGRATED** | PostgreSQL 16.15, pgvector 0.8.7, schema `0004`, read-only counts. |
| PDF text ingestion | **VERIFIED — INTEGRATED** | Current corpus and historical ingestion tests; OCR/section population remain absent. |
| Pinned local embedding set | **VERIFIED — INTEGRATED** | 1,012 persisted 384-d vectors with model revision. |
| Ollama endpoint/model discovery | **VERIFIED — INTEGRATED** | API container received HTTP 200 from configured tags endpoint and found configured model. Generation for current reported request remains unverified. |
| Authentication and isolation | **IN PROGRESS** | Private Cloudflare edge and Service Auth exist; no app-level user/project auth. |
| Persistent sessions/workspaces | **NOT STARTED** | UI sessions are client memory; no session/workspace tables. |
| CI, backup/restore, operational SLOs | **NOT STARTED** | No workflow or restore evidence found. |

### Research Copilot

| Feature | Status | Evidence / limitation |
|---|---|---|
| Knowledge Base / Paper Library | **VERIFIED — INTEGRATED** | 25 documents and document management APIs/UI; uploaded originals are not retained. |
| Dense semantic retrieval | **IMPLEMENTED — UNVERIFIED** for user relevance | pgvector extension and vectors exist. Read-only top-k snapshots were collected; relevance labels and claim support remain unreviewed. |
| Bibliography-aware ingestion/retrieval | **VERIFIED — LOCAL** for fixture behavior; existing corpus **IN PROGRESS** | New PDFs receive conservative section records; confirmed bibliography sections are excluded by default and included for explicit bibliography questions. Existing 25-paper corpus has 0 section rows / 0 linked chunks and remains unchanged; dry-run review/backfill is pending. |
| Hybrid retrieval | **IN PROGRESS** | Evaluation-only query expansion/RRF/phrase strategies; not production path. |
| Research RAG generation | **VERIFIED ? LOCAL** | Bounded real Qwen Research Agent requests completed against local PostgreSQL/pgvector; semantic support, unsupported-query handling, and hosted integration are unverified. |
| Citation provenance | **VERIFIED — INTEGRATED** | Server checks request evidence/database identity structurally. Claim support is not established. |
| Bounded Research Agent | **VERIFIED — LOCAL** for provider/API execution; answer quality **IN PROGRESS** | After rebuilding the stale API image, three bounded live Qwen HTTP requests completed with structurally valid citations. A 512-token truncation failure was reproduced and fixed with `think:false` plus an explicit 90-second Agent deadline. Role-assignment output retained tangential logistics details; broad conflict retrieval also returned tangential papers. Semantic claim support and authenticated Worker/browser flow remain unverified. |
| Academic Paper Management | **VERIFIED — LOCAL** | List/upload/detail/chunks/delete; frontend build/tests passed, while API integration evidence is historical. It remains unauthenticated at FastAPI. |
| Multi-Paper Comparison | **PLANNED** | No comparison workflow found. |
| Mathematical Explanation | **IN PROGRESS** | The RAG system can answer evidence-based conceptual questions; no separately evaluated mathematical explanation contract exists. |
| Academic Writing / Research Gap | **PLANNED** | No supported drafting or gap-analysis workflow found. |
| Semantic citation support | **IN PROGRESS** | Human review/claim-level evaluation is absent; current evaluation reports this as unmeasured. |

### Solution Advisor

| Feature | Status | Evidence / limitation |
|---|---|---|
| Business Problem Understanding | **PLANNED** | No intake route/schema/UI. |
| E-CARGO Applicability Assessment | **PLANNED** | No applicability rules or evaluated outcomes. |
| Constraint Discovery Engine | **PLANNED** | First strategic priority; no taxonomy/engine exists and candidate categories require domain review. |
| Requirement Completeness Checking | **PLANNED** | No completeness or contradiction validator. |
| E-CARGO Model Selection | **PLANNED** | No model catalog or rules. |
| Mathematical Formulation | **PLANNED** | No formulation generator/validator; explicitly outside current MVP. |
| Solver Integration | **PLANNED** | No solver dependency or bounded execution service. |
| Solution Verification | **PLANNED** | No independent constraint/objective verification. |
| Project Workspace | **PLANNED** | No user/project persistence or versioning. |

## 7. Development Progress Dashboard

The stage denominator is the 12 stages in Section 4. Counts describe stage status only; they are not a percentage of product completion.

| Area | Current status |
|---|---|
| Overall platform | 2 of 12 stages verified; 4 in progress; 6 planned. No completion percentage is assigned. |
| Shared infrastructure | Database, current corpus, and pinned vectors are integrated locally. Backend test reproducibility, user isolation, and recovery remain open. |
| Research Copilot | Functional UI/data infrastructure exists; current live RAG request is not verified; semantic answer quality is unmeasured. |
| Solution Advisor | Planned; no implementation verified. Constraint Discovery Engine is the first strategic milestone. |
| Testing | **VERIFIED — LOCAL (2026-12-14):** backend 189 passed in isolated Python 3.12/PostgreSQL; runner 12 passed; Ruff/compile passed; frontend 20 Node tests, lint, Cloudflare build, 10 Worker tests, and preflight passed. |
| Deployment | Private Cloudflare Worker is deployed and Access-protected at the edge. It is not a public multi-user or production-ready platform. |
| RAG reliability | **IN PROGRESS**. Local bounded Qwen path is verified for this sample; the owner-reported >20-minute request remains **NOT VERIFIED ? request did not complete within the observation window**. One empty-list tool argument defect was reproduced, corrected, regression-tested, and live-retested. Hosted route and semantic quality are unverified. |

## 8. Current Blockers

| Blocker | Status | Impact | Owner / action |
|---|---|---|---|
| Backend test environment | **VERIFIED — LOCAL; reproducibility work remains** | Full 189-test suite passed in a disposable Python 3.12 container with an isolated temporary pgvector database. Host Python is 3.13 and the test container installs dev tools ephemerally; no pinned test image/lockfile exists. | Add a documented, version-pinned test environment in a separate maintenance task. |
| Long-running RAG request | **BLOCKED**; current bounded path works | The owner-reported request did not complete within the observation window. Fifteen separate bounded attempts completed without timeout, but do not establish the historical cause. | Preserve as unresolved; investigate later with request correlation and a strict bounded test, without assigning an unsupported cause. |
| Agent answer relevance and state leakage | **IN PROGRESS**; one tool-argument defect fixed locally | R01 and R09 returned answers and structurally valid citations, but answer relevance/topic drift has not been human-reviewed. The historical user report lacks a matching retained trace. | Human-review the private answer/evidence samples and collect reviewed benchmark labels; do not claim the leakage issue is globally resolved. |
| Legacy bibliography metadata | **IN PROGRESS**; corpus now 26 papers / 1,687 chunks | The older 25-paper/1,012-chunk estimate is historical; newer Zhu-book section coverage was repaired. A full human-reviewed audit of remaining legacy section metadata is still open. | Review remaining documents and plan any backfill separately; no data backfill in this mission. |
| Human-verified research benchmark | **BLOCKED** | Existing retrieval metrics are proxy-only and cannot establish relevance or answer quality. | Research/domain reviewers (not individually assigned): label relevance, required claims, and evidence sufficiency; adjudicate and hold out cases. |
| Agent tool policy mismatch | **BLOCKED** | `AGENTS.md`/Skill specify a two-tool MVP; current Agent source exposes five tools. | Project owner: decide whether to reduce tools or approve and document the extension before additional Agent features. |
| Per-user/project authorization | **BLOCKED** | Cloudflare Access currently protects a small private site, but FastAPI has no user-level document or project authorization. | Project owner/security design: define identity propagation, document ownership, tenant boundaries, and deletion rights. |
| Rights and corpus scope | **IN PROGRESS** | `rights_status` defaults to `unknown`; publication/reuse rights are not encoded as verified for all 26 documents. | Corpus owner/research reviewer: confirm source rights and record provenance before sharing or exporting content. |
| Current deployment documentation | **IN PROGRESS** | README and Cloudflare runbook contain stale 503/`API_ACCESS_READY` claims relative to current Worker source and deployment. | This audit corrects the user-facing current-state passages; retain dated historical entries as history. |
| CI and recovery evidence | **NOT STARTED** | No GitHub Actions workflow, backup/restore drill, or service SLO evidence was found. | Project maintainer: establish CI and operational ownership before broader release. |

No missing external approval was inferred for AWS: Bedrock/Titan/Strands are not part of the verified local path and were not called.

## 9. Technical Debt and Known Risks

1. **RAG reliability:** the historical user request over 20 minutes remains unresolved and unverified. A separate current sample of 15 bounded local Agent calls had no timeout; one pre-fix invalid empty tool filter was corrected. Do not assign the historical cause from this sample.
2. **Test reproducibility:** 189 backend tests passed on 2026-12-14 with the intent-routing fixture mounted and a disposable database. A pinned, repeatable Python 3.12 test image/lockfile is still absent; do not repeat the stale “missing intent-routing fixture” claim.
3. **Research quality:** the 63-case evaluation matrix remains unlabelled for human relevance and claim support; successful citation provenance is not semantic support.
4. **Citation meaning:** server validation establishes provenance and request scope, not whether a source semantically supports each answer claim.
5. **Retrieval strategy:** production RAG uses dense search. Hybrid RRF/phrase evaluation had higher automatic proxy scores but roughly 13× dense p50 latency and sequential-scan lexical search; it must not be promoted from those labels alone.
6. **Agent policy:** five read-only tools conflict with the two-tool MVP instruction. This is a governance decision, not a reason to silently change code.
7. **Ingestion fidelity:** PyMuPDF extraction has no OCR; new PDFs now receive high-confidence section rows, but existing data remains unclassified (0 section rows, 0 linked chunks); bibliography classification is heuristic; bibliographic fields and printed page labels remain null unless authorized metadata is supplied.
8. **Authorization:** upload/delete endpoints have no FastAPI authentication. Current loopback binding and private Cloudflare Access reduce exposure but do not implement per-user data isolation.
9. **Session lifecycle:** chat sessions and history are held in browser memory and are not persisted or isolated by backend identity.
10. **Local availability:** Cloudflare serves the frontend, but API, PostgreSQL, corpus, and Ollama depend on the Windows workstation, Docker, network, and local services remaining available.
11. **Cloudflare configuration drift:** the code serves static assets through `ASSETS.fetch` without consulting `SITE_ACCESS_READY`; actual frontend protection is the Cloudflare Access edge policy. Keep the Access policy active and verify config behavior with tests.
12. **Tunnel observations:** logs show remote QUIC stream closures followed by reconnections. The cause and impact on user-visible latency are not established.
13. **Dependency security:** no npm or Python advisory audit was run in this session. This is an unknown, not evidence that dependencies are vulnerable.
14. **Operations:** no backup/restore drill, multi-user authorization test, load test, or production monitoring evidence was found.

## 10. Next Development Priorities

### Immediate — next three tasks

1. **Review the answer-relevance and bibliography audit artifacts.** Label source relevance and claim support; review the estimated legacy bibliography/mixed chunks before proposing any data update.
2. **Reproduce the Agent prompt change in a bounded development run.** Use an explicit request timeout and capture only sanitized stage counts; do not use a live answer as proof of claim support.
3. **Resolve evidence and architecture gates.** Have reviewers label the current benchmark and decide the two-tool/five-tool policy. Until then, do not publish retrieval-quality claims or expand Agent permissions.

### Medium-term — next three milestones

1. **Research Copilot quality gate:** create a reviewed, held-out retrieval/answer evaluation set and report retrieval, citation provenance, semantic support, abstention, and latency separately.
2. **Research Copilot product gap:** decide/pilot persistent sessions and multi-paper comparison with source-linked claims; keep research-gap drafting and academic writing behind the evaluation gate.
3. **Solution Advisor foundation:** specify the business problem schema and applicability assessment, then prototype the Constraint Discovery Engine taxonomy with domain review before any solver work.

### Long-term priorities

- Validate the Constraint Discovery Engine against a general-purpose LLM baseline.
- Add formal model selection/formulation only with expert-reviewed definitions and independent validators.
- Add solver execution only after a separate bounded-execution, license, and safety decision.
- Provide isolated workspaces, versioned projects, and role-based access before enterprise/private user data is accepted.
- Compare end-to-end outcomes transparently, including cases where E-CARGO is not suitable.

## 11. Evaluation Framework

### Research Copilot

Report each metric with its numerator, denominator, query split, annotator method, and uncertainty where appropriate.

- **Retrieval relevance:** document and chunk Recall@K, MRR@K, nDCG@K, plus p50/p95 retrieval latency on human-reviewed judgments.
- **RAG grounding:** claim-level support precision/coverage; unsupported-claim rate; answerability/abstention false-accept and false-abstain rates.
- **Citation provenance:** percentage of returned citations that match a persisted document/chunk/page and request-selected evidence; invalid citations exposed to the user must remain zero under the validator contract.
- **Citation semantics:** expert judgment that each cited source span supports its associated claim; do not substitute source existence for support.
- **Multi-paper comparison:** source coverage, attributed claim correctness, omitted contradictions, and reviewer correction count.
- **Research task completion:** task success on pre-defined literature tasks, completion time, and evidence inspection usability.
- **Reliability/performance:** timeouts and error rate; stage p50/p95; model load and token timings where available. A single request is diagnostic only, not an SLO.

### Solution Advisor

- **Applicability assessment:** accuracy and calibrated abstention on an expert-reviewed mix of suitable, unsuitable, and underspecified problems.
- **Constraint discovery/completeness:** precision/recall per applicable constraint category; omitted required constraints; irrelevant constraints; contradiction detection; all denominators from adjudicated cases.
- **Assumptions:** rate of unsupported assumptions; fraction correctly labelled and confirmed before use.
- **Model selection/formulation:** expert agreement on model class, variable/constraint correctness, and independent validator failures.
- **Solver verification:** feasible/infeasible classification; independently checked constraint satisfaction; objective recomputation agreement; timeout/error rate.
- **User effort:** number and type of user corrections, unresolved clarification turns, task completion time, and successful completion rate.
- **Comparative study:** compare general-purpose LLM alone, LLM plus authorized E-CARGO literature, LLM plus literature and approved solver, and Solution Advisor using comparable models/evidence/tool budgets. Include failures and cases where E-CARGO is inappropriate.

Numeric release thresholds for quality should be set after the first human-reviewed baseline and approved by the project owner/domain reviewers. Do not treat current automatic proxy values as targets or results.

## 12. Progress Update Protocol

1. Begin each session with `AGENTS.md`, the project Skill and applicable references, this roadmap, `PROJECT_STATE.md`, `DECISIONS.md`, and `git status`.
2. Use the exact status vocabulary: **NOT STARTED**, **PLANNED**, **IN PROGRESS**, **IMPLEMENTED — UNVERIFIED**, **VERIFIED — LOCAL**, **VERIFIED — INTEGRATED**, **DEPLOYED — VERIFIED**, **BLOCKED**. For blocked work, state the underlying implementation status separately.
3. Require executable evidence for verified statuses. Distinguish current-session checks from dated historical test records. Do not use file existence, build success, service discovery, or a prior report as proof of end-to-end behavior.
4. Record commands, result counts, limitations, timeouts, and the exact component boundary. Never include credentials, private document contents, or unnecessary absolute workstation paths.
5. Keep this roadmap canonical for product modules, milestones, acceptance criteria, and progress dashboard. Keep [`PROJECT_STATE.md`](../PROJECT_STATE.md) for detailed engineering chronology, runtime observations, test commands/results, blockers, and next-session handoff. Keep [`DECISIONS.md`](../DECISIONS.md) for approved architectural decisions and rationale. Keep [`AGENTS.md`](../AGENTS.md) for repository operating instructions. Keep [`README.md`](../README.md) as the public project introduction and short current-status entry point.
6. Update stage checkboxes only when delivered; update stage status only when acceptance evidence supports it. Do not overwrite earlier changelog entries.
7. For deployment, identify exact environment/version and distinguish deployment from authenticated functional verification.
8. For evaluation, preserve failures, unsupported questions, label status, and numerator/denominator. Separate structural citation provenance from semantic support.
9. Add one dated changelog entry per meaningful roadmap milestone. Add or update a DECISIONS entry only after an architecture decision is approved.

## 13. Progress Changelog

### 2026-12-02 — Comprehensive platform audit and roadmap

**Completed**
- Defined the two intended modules and separated their future functionality from the current Research Copilot repository implementation.
- Inspected source, documentation, configuration, tests, Git state, and available non-mutating runtime evidence.
- Created this 12-stage roadmap and updated the project entry documents to point to their canonical responsibilities.

**Verified**
- PostgreSQL 16.15 and pgvector 0.8.7; 25 papers, 1,012 chunks, and 1,012 pinned embeddings.
- API and database containers healthy; Ollama endpoint/model discovery succeeded; `qwen3:4b` was present on the RTX 4060.
- Frontend ESLint, Cloudflare build, and 14 Node tests passed.
- Wrangler read-only listing showed the private Worker deployed; secret names were present without reading values; anonymous frontend/API requests were denied/redirected.

**In Progress**
- Research Copilot product completeness, retrieval evaluation, security, and private deployment verification.
- The reported long-running Qwen/Ollama RAG request remains **NOT VERIFIED** and is recorded as a reliability investigation. No cause is assigned.

**Blocked**
- Backend tests could not be rerun: Windows only had Python 3.13.5, outside the declared range, while the Python 3.12 API image had no pytest. No installation was performed.
- Formal research-quality claims are blocked by zero human-verified benchmark labels.

**Next**
- Restore a supported backend test environment; bound and instrument one future RAG diagnostic; review benchmark labels and resolve the Agent tool-policy mismatch.

### 2026-12-02 - Cross-mode RAG reliability diagnosis

**Confirmed and corrected locally**
- The Research Agent prompt's final-action example contradicted its required `citation_refs` contract by showing arbitrary citation objects. Updated the prompt example and unsupported-answer instructions to use the implemented schema.
- Citation references remain restricted to chunk IDs present in current retrieved tool results; the server resolves them to stored document/page records and runs the existing strict validator. No citation validation or evidence threshold was weakened.
- Separated "answer has no citations" from "citation failed validation" in the Agent response, preserving abstention while making the reason accurate.

**Verification and unresolved findings**
- Added regression coverage for the three named research queries staying on the shared research route, multiple cited Agent sources, uncited output, prompt/schema consistency, exact chunk-reference mapping, and fabricated references. Targeted backend plus Phase 3 tests passed: 71. Ruff check and targeted format check passed.
- Bounded local diagnostics: Literature retrieved 5/selected 2 and timed out in Qwen generation at the 25-second overall deadline; Research Agent timed out during its first planning call at 12 seconds before retrieval. No long-running request was retried. Earlier user-observed status/citation failures were not reproduced.
- "What is E-CARGO?" dense top five missed literal E-CARGO/domain-definition terms even though the corpus contains exact E-CARGO mentions in 163 chunks / 19 papers. This is a confirmed query-specific retrieval-relevance gap. The experimental hybrid strategy is not promoted because labels are unreviewed and query-time lexical scans were substantially slower.
- No distinct E-CARGO mode exists in the current source; only Literature Q&A and Research Agent are selectable. No claim is made about the user-observed third mode.
- The >20-minute user-reported request remains **NOT VERIFIED ? request did not complete within the observation window**. No root cause for that historical request is assigned.

**Next**
1. Human-review the definition and unsupported-query evidence labels.
2. Compare a narrowly scoped lexical/hybrid candidate on a held-out reviewed set before any production ranking change.
3. Diagnose model/Agent latency with bounded per-stage timing and review claim-to-citation support.

### 2026-12-02 — Reliability matrix, bounded evaluation, and timeout controls

**Implemented locally**
- Added a separate 54-case, nine-category cross-mode candidate matrix (43 development / 11 provisional held-out). All cases remain `UNLABELED` and `NEEDS REVIEW`; the split is not a verified quality holdout because source overlap has not been reviewed.
- Added a standard-library runner with mode/category/split filters, serial capped requests, hard local worker deadlines, output-token limits, structured sanitized results, and safe provider-error codes. It does not save answers, prompts, evidence text, or credentials.
- Added configurable `OLLAMA_MAX_OUTPUT_TOKENS` (default 1,024) to both Ollama paths and propagated the Agent's remaining execution budget to each provider step. No retrieval ranking or citation validation threshold was changed.
- Added deterministic tests for token limits, Agent budget propagation, citation reference behavior, routing, matrix structure, filtering, and safe error classification.

**Verification and limits**
- Backend plus Phase 3 suite: 114 passed in a disposable Python 3.12 container using the mock provider. Reliability runner tests: 4 passed. Ruff checks and formatting checks passed; no live inference was part of those test suites.
- Three serial post-change live requests (30-second per-request limit, 256 output tokens) ended in `ProviderOutputError`: Literature Group Role Assignment (7,701.82 ms; 5 retrieved / 2 selected), Agent same query (3,609.62 ms; 0 tools / 0 evidence), and Literature Group Multi-Role Assignment (3,840.71 ms; 5 / 2). No answer reached citation validation. A fourth request was not run due to the cap. No retries were made.
- The specific provider-output cause is **NOT ESTABLISHED** because those sanitized results contain the exception type but no safe reason code. No model answer, citation quality, or RAG reliability improvement is claimed. The earlier >20-minute owner-reported request remains **NOT VERIFIED — request did not complete within the observation window**.
- No academic data was changed, no services were restarted, and no Cloudflare deployment/configuration or Personal RAG resource was changed.

**Next**
1. Review matrix labels, relevant passages, and source overlap; establish a genuinely held-out human-reviewed subset.
2. Run a future bounded diagnostic only after fixed safe error-code instrumentation is available, then investigate the failing provider boundary without repeating these queries.
3. Resolve the documented Agent two-tool/five-tool policy mismatch before changing the registry, and assess claim-to-citation semantic support with reviewers.

### 2026-12-02 — Research Agent answer boundaries and bibliography-aware retrieval

**Implemented locally**
- Replaced the Agent's flattened `/api/generate` request with Ollama `/api/chat` messages: system instructions, the original user question, prior assistant tool-call messages, and tool-role observations. The exact original question remains primary; follow-up retrieval context is separate.
- Removed raw serialized tool-result objects and database chunk IDs from model-facing evidence. Passage refs use request-local aliases and resolve only to text visible in the tool messages before the existing citation provenance validator runs.
- Added a narrow final-answer guard for internal tool/candidate/ID narration. It does not score semantic relevance or claim support.
- Added conservative PDF section classification for new ingestion, section-linked chunks, default exclusion of confirmed bibliography chunks, explicit reference-query retrieval, and UNKNOWN handling for unlinked legacy content.
- Added an answer-relevance rubric and nine development candidate queries. Read-only corpus estimate: 25 papers, 1,012 chunks, 1,012 vectors, 0 section rows, 0 linked chunks; estimated legacy class counts are 767 MAIN, 185 BIBLIOGRAPHY, 26 MIXED, 34 UNKNOWN, with three page/chunk alignment mismatches.

**Verified locally**
- Backend plus Phase 3 suite: 138 passed in an ephemeral Python 3.12 container using `RAG_PROVIDER=mock`; database-backed fixtures ran in rollback transactions. Reliability runner tests: 5 passed. Ruff check passed and all 19 changed Python files are formatted. No live inference, deployment, or corpus update occurred.
- The owner-reported Agent outputs were not reproduced. The prompt/orchestration defect is confirmed from source, but its exact causal contribution to those responses is not established because no matching request trace was retained.

**Open at that milestone (updated by the runtime verification below)**
- Markdown/Git and Compose checks were pending at that point and were later completed; see the follow-up below.
- The existing corpus requires human-reviewed classification before any backfill; all relevance cases remain unlabeled; citation provenance does not establish semantic support.
- The earlier owner-reported RAG request remains **NOT VERIFIED — request did not complete within the observation window**; the separate live requests below do not identify its historical cause.

### 2026-12-02 — Runtime alignment and live Qwen verification

**Confirmed causes**
- The active API image initially differed from the updated workspace source and had no backend bind mount. It still called Ollama `/api/generate`; the previous `/api/chat` role separation, original-query preservation, evidence aliases, and contamination guard were not active in the running service. This stale runtime is the confirmed reason those source fixes had not changed the user's site behavior.
- After updating the local API image, a real Qwen call could still fail: the tool-planning response succeeded, then the final-stage response ended with Ollama `done_reason=length`, exactly 512 generated tokens, and empty `message.content`. With Qwen thinking enabled by default, the structured action could exhaust the generation budget before emitting JSON. This was a token-budget/output failure, not a broken Ollama connection.

**Changes and live verification**
- Rebuilt/recreated only the local `api` Compose service, with no database/Tunnel restart and no volume or corpus changes. Added `think:false`, explicit truncation error handling, and a 90-second Agent deadline in Compose. The API uses a 512-token output cap for the bounded checks.
- Ollama 0.40.16 listed `qwen3:4b` with `thinking` capability. A short direct chat request through the configured container route returned HTTP 200 and `OLLAMA_CONNECTION_OK` in 0.6 seconds.
- Real local API requests after the fix: `What is E-CARGO?` answered in 24.7 s (5 evidence / 1 valid citation); `Why is role-based assignment important?` answered in 3.0 s (3 / 1); `How does the literature address conflict in collaboration?` answered in 4.1 s (5 / 5). Each returned HTTP 200, `status=answered`, and 0 invalid citations. These citation checks establish provenance only.
- A sanitized prompt diagnostic for the conflict question captured roles `[system,user]` and `[system,user,assistant,tool]`; the original query remained in the user message, and final `message.content` was structured JSON with evidence aliases. Passage contents and hidden thinking output were not logged. The local API response did not narrate JSON/tool metadata.
- The sanitized per-question capture, including evidence IDs/pages and raw structured model responses, is in [`LIVE_AGENT_RUNTIME_CHECK.md`](../evaluation/reliability/LIVE_AGENT_RUNTIME_CHECK.md).
- Post-change regression suite: **139 backend/Phase 3 tests passed**, reliability runner **5/5**, Ruff check passed. PostgreSQL stayed healthy at 25 papers / 1,012 chunks / 1,012 vectors; pgvector 0.8.7. Existing academic data was unchanged.

**Still open**
- Role-assignment output included specific logistics details not found verbatim in the cited passage; the conflict top-five included tangential source topics. The answers passed citation provenance, not semantic support or relevance review. Do not claim full semantic end-to-end success.
- The three tests exercised the local FastAPI endpoint, not the authenticated Worker/browser/Cloudflare path. Cloudflare resources and policies were not changed or reconfigured. Conflict retrieval included a globalization paper and an AI staff-assessment paper; their claim-level relevance remains unreviewed.
- Review claim-to-source support and measure retrieval relevance on human-labeled cases before adjusting ranking; then test one authenticated Worker/Tunnel request. The old owner-reported request remains **NOT VERIFIED**.

### 2026-12-03 - Quality engineering baseline and evaluation framework

**Completed locally**
- Audited current FastAPI/PostgreSQL/pgvector/Ollama state and recorded a read-only corpus snapshot. Counts and chunk fingerprint matched before/after the bounded Literature request.
- Ran one serial, 30-second-bounded Literature Q&A case and one Research Agent case, with 512-token output caps. Both returned `answered` and structurally valid citations; answer bodies were not retained, so semantic relevance and claim support remain unverified.
- Corrected the Research Agent evaluation runner's timed-search parameter mismatch; added regression coverage. Added matrix validation, safe metrics CSV, fine-tuning candidate schema/rights gate, and quality reports.
- Backend plus Phase 3 suite: 143 passed in Python 3.12 with mock provider; reliability runner: 9 passed; frontend: 20 tests, ESLint, and Cloudflare build passed.

**Still unresolved**
- The owner-reported request exceeding 20 minutes remains **NOT VERIFIED ? request did not complete within the observation window**. No root cause is assigned.
- Current legacy chunks have no linked section metadata. Bibliography class counts are estimates only; no corpus backfill was performed.
- Retrieval and cross-mode cases are unreviewed/proxy labels. Hybrid retrieval is not promoted. Citation provenance is structural and does not establish semantic support.
- The implementation exposes five read-only Agent tools while repository MVP instructions specify two. This governance mismatch remains for owner/product review.

**Boundaries**
- No Cloudflare operation, deployment, corpus/data mutation, training, commit, or push was performed. Existing uncommitted branding/avatar/theme work was preserved.
- See [`../evaluation/QUALITY_ENGINEERING_HANDOFF.md`](../evaluation/QUALITY_ENGINEERING_HANDOFF.md) for the A?P handoff and scoped evidence.
