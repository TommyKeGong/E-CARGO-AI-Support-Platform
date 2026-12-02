# E-CARGO AI Platform — Development Roadmap

> Canonical product roadmap, milestone status, acceptance criteria, and progress history.
>
> **Audit date:** 2026-12-02
> **Audit baseline:** branch `main`, commit `b6f78157ad71517f3641830ed5468f36eb5738e5` (before this roadmap)
> **Scope:** current repository implementation plus the two-module product direction supplied by the owner.

This roadmap records what exists, what was verified, and what remains planned. A source file or an earlier status report is not, by itself, proof that a feature works. Current-session checks and historical evidence are distinguished below.

## 1. Project Overview

E-CARGO AI Platform is intended to help two different user groups work with E-CARGO and Role-Based Collaboration (RBC): researchers who need literature-grounded research support, and practitioners who need help deciding whether and how E-CARGO can represent a real problem.

The product's intended distinction is domain-guided, constraint-aware, evidence-supported, and verifiable assistance. The platform should be able to say that E-CARGO is unsuitable or that evidence is insufficient. It must distinguish user-confirmed facts, AI-inferred assumptions, missing information, domain-model requirements, and independently verified conditions.

The repository still calls its existing application **E-CARGO Knowledge Agent**. That application is the current **Research Copilot** module. The **Solution Advisor** is a future product direction, not an implemented feature set. Most existing development is shared knowledge infrastructure and Research Copilot work.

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

The existing Knowledge Agent MVP constraints remain in force unless the owner approves a separate architectural decision: evidence-grounded academic RAG, no invented scholarship, no arbitrary code execution, and no GMRA solving, optimization, experiment execution, or automatic mathematical-model generation in the current MVP.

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
| Backend container | Python 3.12.16. | The API container is running, but `pytest` is not installed in that image. The backend test suite was not rerun in this audit. |
| Frontend runtime | Node.js 26.13.0; npm 11.20.0 via `npm.cmd`. | PowerShell blocked the `npm.ps1` shim under the active execution policy; the existing `.cmd` shim worked. No policy was changed. |
| Docker | Docker client/server 29.9.2; Compose v5.6.1. | Current Compose status showed API and PostgreSQL healthy. The dedicated `cloudflared-dev` container was running when checked with both project Compose files. |
| PostgreSQL | PostgreSQL 16.15; pgvector 0.8.7. | Read-only SQL. Alembic version table reported `0004_embedding_revision`. |
| Academic corpus | 25 papers, 1,012 chunks, 1,012 model-scoped embeddings. | Read-only counts; no title, source text, or PDF contents are included here. |
| Embeddings | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, 384 dimensions. | Confirmed from database rows and source configuration. The legacy `paper_chunks.embedding vector(512)` remains separate/reserved. |
| Ollama | Ollama 0.40.16; `qwen3:4b` and `qwen3:8b` listed. `qwen3:4b` was loaded on an RTX 4060 8 GiB GPU. | The API container reached the configured Ollama tags endpoint with HTTP 200 and found the configured model. This verifies connectivity/model availability, not successful RAG answer quality. |
| Frontend checks | ESLint passed; Cloudflare-mode TypeScript/Vite build passed; 14 Node tests passed. | Commands are recorded in `PROJECT_STATE.md` and the audit changelog below. These verify frontend code/build contracts, not a signed-in browser session. |
| Backend tests | 10 test files, 66 top-level test functions are present. | A previous `PROJECT_STATE.md` entry records 102 backend plus Phase 3 tests passing. That run was not reproduced here: host Python is unsupported and the running API image lacks pytest. |
| CI | No `.github/workflows` directory was found. | Automated GitHub Actions verification was not observed. |
| Private Worker | Wrangler read-only deployment listing showed `ecargo-rag-dev` version `a61771ca-03d2-4b4a-8452-4ce462fc71fa` at 100%. A read-only secret listing showed both required secret names; no values were read. | Deployment and secret presence verified via Wrangler. An authenticated browser chat was not repeated in this audit. |
| Access edge | Anonymous frontend request returned HTTP 302; anonymous API-host request returned HTTP 401. | These checks verify unauthenticated denial/redirect, not the authenticated user experience. Earlier authenticated checks are recorded in `PROJECT_STATE.md`. |
| Cloudflare Tunnel | Connector container was running. Its logs contained seven successful connection registrations and five remote QUIC stream-closure warnings; the affected connections were followed by new registrations. | The warning cause is not established. A current signed-in Worker-to-FastAPI request was not repeated. Do not infer a root cause from these logs alone. |

### Current source inventory

| Component | What the source implements | Current status |
|---|---|---|
| API and health | FastAPI routes for liveness, papers, document management, RAG, and Research Agent. `/health` is liveness-only; it does not query PostgreSQL or Ollama. | **VERIFIED — LOCAL** for the liveness route; API container is healthy. |
| Data model | `papers`, `paper_sections`, `paper_chunks`, and model/revision-scoped `chunk_embeddings`; four Alembic migrations. No session, user, or workspace tables. | **VERIFIED — INTEGRATED** for the current schema/data snapshot. Sections are modeled but the current PDF ingestion path does not populate section records. |
| PDF ingestion | PyMuPDF text extraction; physical PDF page mapping; SHA-256 identity; deterministic page-bounded word chunking (350 target / 50 overlap); duplicate skip. Upload validation and transactional deletion are present. | **VERIFIED — INTEGRATED** by existing corpus and historical test records; current backend tests were not rerun. Scanned-document OCR is not implemented. |
| Embedding storage | Pinned 384-dimensional Sentence Transformers model; model/revision filtering; 1,012 persisted embeddings. | **VERIFIED — INTEGRATED** for the current corpus and schema. |
| Semantic retrieval path | pgvector cosine search with model/revision filtering. | **IMPLEMENTED — UNVERIFIED** in this audit; pgvector/vector presence alone does not verify result behavior or relevance, and the current reported RAG request is not accepted as verification. |
| Keyword search | Bounded PostgreSQL `ILIKE` search. | **IMPLEMENTED — UNVERIFIED** in this audit; it is not full-text search. |
| Hybrid retrieval | Query expansion, lexical signals, source diversity, and RRF/phrase strategies exist in Phase 3 evaluation code. The production ask orchestrator calls dense semantic retrieval, not these experimental hybrid strategies. | **IN PROGRESS**; evaluation candidates only, not selected for production. |
| RAG generation | Evidence selection, bounded prompt, provider abstraction, Ollama structured output, and request/database-scoped structural citation validation. `mock` remains the Compose default; the current local `.env` configures Ollama. | **IMPLEMENTED — UNVERIFIED** for the request currently reported as hanging. Do not mark the current RAG request integrated/verified. Structural citation provenance does not prove semantic support. |
| Ollama | Configured local provider path, model setting, bounded requests, and explicit trust gate for non-loopback endpoints. | **VERIFIED — INTEGRATED** for API-to-Ollama endpoint/model discovery only. Current RAG generation is not considered verified. |
| Intent routing | Shared deterministic routing for standalone conversation/help, narrow optional general generation, research, and contextual follow-up. | **VERIFIED — LOCAL** by the historical 102-test run and frontend tests; a current backend test rerun was blocked by the missing test runner. |
| Research Agent | Request-scoped, bounded, read-only tool agent. Source exposes five tools: `search_papers`, `list_papers`, `get_document`, `read_chunks`, and `get_page_context`. | **IMPLEMENTED — UNVERIFIED**; prior end-to-end results are historical. Tool count conflicts with the two-tool MVP rule in `AGENTS.md` and the Skill. |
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

### RAG request disposition

The owner reports that the current live Qwen/Ollama RAG request remained pending for more than 20 minutes. Per instruction, its status is **NOT VERIFIED — request did not complete within the observation window**. No further live inference was attempted, and no cause is assigned to Ollama, PostgreSQL, GPU, networking, or the Worker.

A separate local tool call earlier in this audit displayed HTTP 200 after 52.58 seconds, with five retrieved items, three selected, one structural citation, and zero invalid citations. That call did not assess answer semantics and does not resolve the owner's separately reported hanging request. It is not used to mark RAG as **VERIFIED — INTEGRATED**.

## 4. Development Milestone Overview

The dashboard contains 12 stages. Statuses describe the stage as a whole, not every task within it. “Planned” means the roadmap defines future work; it does not mean code exists.

| Stage | Module | Objective | Status | Evidence | Dependencies | Priority |
|---|---|---|---|---|---|---|
| 0 | Shared governance | Maintain an evidence-based product and engineering baseline. | **VERIFIED — LOCAL** | This audit, current runtime checks, and this reviewed roadmap. | Ongoing state updates. | P0 |
| 1 | Shared infrastructure | Preserve and operate authorized paper ingestion and pgvector knowledge storage. | **VERIFIED — INTEGRATED** | 25 papers, 1,012 chunks, 1,012 pinned vectors; PostgreSQL/pgvector live. | Rights metadata and repeatable backend tests. | P0 |
| 2 | Shared / Research Copilot | Retrieve evidence and produce cited research answers with measured quality. | **IN PROGRESS** | Dense pgvector path exists; 32-question proxy evaluation has zero human-verified labels; current live RAG request unverified. | Python test environment, human labels, reliability investigation. | P0 |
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
  - [ ] Decide whether section extraction and Markdown ingestion are in scope; current ingestion accepts PDFs and does not populate `paper_sections`.
  - [ ] Re-run idempotency, failed-file, rollback, and persistence checks in a supported Python test environment.
- **Dependencies:** Authorized source corpus; PostgreSQL/pgvector; supported backend runtime.
- **Acceptance criteria:** An approved fixture corpus can be ingested repeatedly without duplicate document/chunk/vector records; extraction failures are individually visible; page references are physical and accurate; model ID/revision/dimension are recorded and queried consistently; restart preserves counts.
- **Current status / verification evidence:** **VERIFIED — INTEGRATED** for current persisted data/schema: 25 papers, 1,012 chunks, 1,012 vectors, PostgreSQL 16.15, pgvector 0.8.7, Alembic `0004_embedding_revision`. Test records exist in `PROJECT_STATE.md`; pytest was unavailable in this audit.
- **Risks:** Text extraction is not OCR; rights status defaults to `unknown`; bibliographic fields are intentionally not inferred; batch CLI transaction boundaries may make error recovery coarse.
- **Next tasks:** Rights review and a supported, repeatable ingestion test environment.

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
  - [ ] Measure false acceptance, false abstention, citation provenance, semantic support, and p50/p95 latency separately.
- **Dependencies:** Stage 1; supported Python test runner; reviewer-approved dataset; local model reliability.
- **Acceptance criteria:** Every returned citation resolves to a persisted source and request-selected evidence; unsupported citations are rejected; formal retrieval metrics use human-verified labels and explicit numerators/denominators; claim support and abstention results are separately reported; a hanging request has a bounded timeout and a diagnosable stage trace. Establish numeric quality/SLO thresholds after the human-reviewed baseline rather than copying proxy results.
- **Current status / verification evidence:** **IN PROGRESS**. pgvector extension and vectors are present, and the retrieval/RAG code exists. The current live RAG request is **NOT VERIFIED — request did not complete within the observation window** per owner report. Existing 32-question evaluation has 28 automatic supported-source proposals, 4 unsupported prompts, 27 target chunk IDs, and zero human-verified labels. Reported retrieval metrics are provisional only: dense p50/p95 21.81/50.78 ms; hybrid phrase p50/p95 285.73/353.30 ms; proxy Chunk Recall@3/MRR@5/nDCG@5 0.143/0.077/0.119 dense and 0.500/0.430/0.492 hybrid phrase. They do not establish real quality improvement.
- **Risks:** Structurally valid citation provenance does not establish semantic entailment. One-off latency and automatically proposed labels cannot establish a performance or quality claim.
- **Next tasks:** First make backend tests reproducible, then obtain reviewed labels, then investigate bounded RAG latency with one instrumented request.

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
| Dense semantic retrieval | **IMPLEMENTED — UNVERIFIED** in this audit | pgvector extension and vectors exist; this audit does not count dependency availability or the reported pending request as a verified retrieval result. |
| Hybrid retrieval | **IN PROGRESS** | Evaluation-only query expansion/RRF/phrase strategies; not production path. |
| Research RAG generation | **IMPLEMENTED — UNVERIFIED** | Code and provider exist; the current user-reported request did not complete within observation window. |
| Citation provenance | **VERIFIED — INTEGRATED** | Server checks request evidence/database identity structurally. Claim support is not established. |
| Bounded Research Agent | **IMPLEMENTED — UNVERIFIED** | Five read-only tools exist; current backend tests and live user request were not rerun. Prior browser evidence is historical. |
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
| Testing | Frontend: 14 Node tests, lint, and Cloudflare build passed in this audit. Backend: historical record says 102 passed; not rerun because host Python is 3.13 and the Python 3.12 API image lacks pytest. |
| Deployment | Private Cloudflare Worker is deployed and Access-protected at the edge. It is not a public multi-user or production-ready platform. |
| RAG reliability | **BLOCKED** for verification. **NOT VERIFIED — request did not complete within the observation window** per owner report. Treat as a performance/reliability investigation, with no assigned cause. |

## 8. Current Blockers

| Blocker | Status | Impact | Owner / action |
|---|---|---|---|
| Backend test environment | **BLOCKED** | Backend regression suite cannot be rerun in this audit. Windows has Python 3.13.5 (outside project range); API image has Python 3.12.16 but no pytest. | Project maintainer: provide an approved Python 3.12 development environment with declared dev dependencies; then run tests and Ruff. No software was installed in this audit. |
| Long-running RAG request | **BLOCKED**; implementation exists | Current user-reported Qwen/Ollama request did not complete within the observation window; answer, citations, and stage latencies are not verified for that request. | Project maintainer/developer: investigate later with a strict ≤30-second diagnostic budget per optional check, stage timing, and no speculative root-cause assignment. |
| Human-verified research benchmark | **BLOCKED** | Existing retrieval metrics are proxy-only and cannot establish relevance or answer quality. | Research/domain reviewers (not individually assigned): label relevance, required claims, and evidence sufficiency; adjudicate and hold out cases. |
| Agent tool policy mismatch | **BLOCKED** | `AGENTS.md`/Skill specify a two-tool MVP; current Agent source exposes five tools. | Project owner: decide whether to reduce tools or approve and document the extension before additional Agent features. |
| Per-user/project authorization | **BLOCKED** | Cloudflare Access currently protects a small private site, but FastAPI has no user-level document or project authorization. | Project owner/security design: define identity propagation, document ownership, tenant boundaries, and deletion rights. |
| Rights and corpus scope | **IN PROGRESS** | `rights_status` defaults to `unknown`; publication/reuse rights are not encoded as verified for all 25 documents. | Corpus owner/research reviewer: confirm source rights and record provenance before sharing or exporting content. |
| Current deployment documentation | **IN PROGRESS** | README and Cloudflare runbook contain stale 503/`API_ACCESS_READY` claims relative to current Worker source and deployment. | This audit corrects the user-facing current-state passages; retain dated historical entries as history. |
| CI and recovery evidence | **NOT STARTED** | No GitHub Actions workflow, backup/restore drill, or service SLO evidence was found. | Project maintainer: establish CI and operational ownership before broader release. |

No missing external approval was inferred for AWS: Bedrock/Titan/Strands are not part of the verified local path and were not called.

## 9. Technical Debt and Known Risks

1. **RAG reliability:** a user-reported request exceeded 20 minutes without a usable result. This is unresolved; no component is assigned as cause. The current audit did not run another inference.
2. **Test reproducibility:** supported Python 3.12 is available only inside the running API container, where pytest is absent. No local backend virtual environment or Ruff executable is present. The 102-test result is historical, not rerun.
3. **Research quality:** the 32-question evaluation has no human-verified labels or holdout set. Retrieval scores are explicitly proxy metrics.
4. **Citation meaning:** server validation establishes provenance and request scope, not whether a source semantically supports each answer claim.
5. **Retrieval strategy:** production RAG uses dense search. Hybrid RRF/phrase evaluation had higher automatic proxy scores but roughly 13× dense p50 latency and sequential-scan lexical search; it must not be promoted from those labels alone.
6. **Agent policy:** five read-only tools conflict with the two-tool MVP instruction. This is a governance decision, not a reason to silently change code.
7. **Ingestion fidelity:** PyMuPDF extraction has no OCR; section records exist in schema but are not populated by the current importer; bibliographic fields and printed page labels remain null unless authorized metadata is supplied.
8. **Authorization:** upload/delete endpoints have no FastAPI authentication. Current loopback binding and private Cloudflare Access reduce exposure but do not implement per-user data isolation.
9. **Session lifecycle:** chat sessions and history are held in browser memory and are not persisted or isolated by backend identity.
10. **Local availability:** Cloudflare serves the frontend, but API, PostgreSQL, corpus, and Ollama depend on the Windows workstation, Docker, network, and local services remaining available.
11. **Cloudflare configuration drift:** the code serves static assets through `ASSETS.fetch` without consulting `SITE_ACCESS_READY`; actual frontend protection is the Cloudflare Access edge policy. Keep the Access policy active and verify config behavior with tests.
12. **Tunnel observations:** logs show remote QUIC stream closures followed by reconnections. The cause and impact on user-visible latency are not established.
13. **Dependency security:** no npm or Python advisory audit was run in this session. This is an unknown, not evidence that dependencies are vulnerable.
14. **Operations:** no backup/restore drill, multi-user authorization test, load test, or production monitoring evidence was found.

## 10. Next Development Priorities

### Immediate — next three tasks

1. **Restore backend test reproducibility.** Use an approved Python 3.12 development environment with pytest and Ruff; rerun backend and Phase 3 suites. This is the foundation for safely changing the live research pipeline.
2. **Investigate bounded RAG reliability.** After the test environment is ready, run one explicitly approved diagnostic request with a strict timeout and per-stage timing. Distinguish retrieval, evidence selection, provider wait, parse, and citation validation; do not assume the service responsible before observing it.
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
