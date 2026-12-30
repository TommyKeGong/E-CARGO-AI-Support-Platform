# E-CARGO AI Platform

**Evidence-grounded AI for E-CARGO research and real-world problem solving.**

The E-CARGO AI Platform aims to connect E-CARGO and Role-Based Collaboration (RBC) knowledge with language-model assistance and, over time, verifiable problem-solving workflows. This repository currently develops the **E-CARGO Research Copilot** and an isolated **Solution Advisor foundation prototype**.

## Current development priority: an evidence MCP server for your own AI

The next development track exposes authorized E-CARGO literature through a read-only Model Context Protocol (MCP) service. Users of compatible AI clients, such as ChatGPT or Claude where custom connections are available, will be able to search and fetch citable evidence from the shared index while their own AI handles conversation and answer generation. This path will not invoke the platform's Qwen or require the platform to collect the user's model API key. Client eligibility, access policies and usage limits still apply.

**Current status: a runnable, protected local candidate, not a public connector.** The [standalone service](docs/mcp-candidate-runtime.md) lets an authorized MCP client search approved excerpts and fetch their exact text, edition, page and attribution. No platform-side generative model is called. The BM25-only profile needs no embedding weights; dense/hybrid optionally use a local encoder. The existing Research Copilot website is unchanged.

- **Start here (earlier minimal local trial):** [中文：三步试用 73cf201](docs/mcp-start-here.zh.md). [Verify or rebuild that exact ZIP from the reviewed source](docs/mcp-reproduce-local-trial.md). [What foundational questions the approved excerpts actually support](docs/mcp-foundation-coverage.zh.md).
- **December 30 combined review candidate (not deployed):** [中文：今晚实际成果、版本与下一步](docs/mcp-integrated-handoff-20261230.zh.md). It combines the independently tested local/educational source branch and protected remote-review source branch while preserving the frozen package versions. [Reviewed fictional own-host setup](docs/mcp-reviewed-fictional-host.md), [explicit source-only UI setup preview](docs/mcp-onboarding-preview.md), [actual account/issuer/domain checklist](docs/mcp-actual-connection-checklist.zh.md). Real hosted AI connectivity and real academic source rights remain separate gates.

- **Use your own AI:** [中文：本机试用 / 自有 AI / 网页远程接入，两条路径](docs/mcp-two-paths.zh.md); [reviewed fixture-only Codex/Copilot configuration fragments](evaluation/mcp_local_host_config/README.md). A genuine local Codex CLI fictional-only test has passed; other host and remote deployments remain unverified.
- **Installed vs candidate vs not yet connected:** [中文：三层版本状态表](docs/mcp-release-status.zh.md). Installed snapshots are distinct from subsequent source improvements; neither long-run attempt completed.
- **Earlier local acceptance snapshots:** [short Windows guide and exact tested snapshot](evaluation/mcp_local_distribution/START-HERE.zh.md), [installable local wheel](docs/mcp-local-wheel.md), [portable source kit](docs/mcp-local-kit.md) and [stdio quick start](docs/mcp-local-stdio.md) run two tools without a web server, database, Qwen or API key. The included sample is fictional; an [offline trial with two real licensed excerpts](evaluation/mcp_local_paper_trial/README.md) is separate. This option is for clients that can launch local processes, not ChatGPT on the web.
- **Try and operate it:** [中文：本机试用与真实 AI 首次接入的四个决定](docs/mcp-pilot-decision.zh.md) ·  [First connection: what works today](docs/mcp-first-connection.md), [how to run it](docs/mcp-candidate-runtime.md), [what the two citation links mean](docs/mcp-evidence-receipt.md).
- **Managed issuer local operator candidate (Linux):** [new independently installed 09e46d7 wheel](packaging/mcp_server/MRAdmissionWheel1.md) includes the tested bounded admission guard, real HTTPS loopback, current token introspection and recipient-bound PostgreSQL grants with a local synthetic authority. [Earlier e407699 wheel](packaging/mcp_server/MRRuntime1.md) remains immutable. They do not open a public endpoint, connect a real identity provider/AI, or replace the separate beginner trial. [Remote metadata review](docs/mcp-remote-pilot-audit.zh.md).
- **What was tested:** [three official client generations](docs/mcp-host-compatibility.md), [local OAuth grant/refresh/revocation](docs/mcp-oauth-flow.md), [two-paper](evaluation/mcp_licensed_retrieval/README.md) and [four-paper retrieval evaluations](evaluation/mcp_multisource_retrieval/README.md). The [evidence scorecard](docs/mcp-evidence-scorecard.md) distinguishes the five-paper evaluation from a [sixth-paper transfer test](evaluation/mcp_external_source_pairs/scoring/README.md): finding the right paper was easier than collecting the evidence needed to answer. The historical five-paper scores can be reproduced without Docker or a model. Neither protocol success nor a retrieved citation proves answer quality. The live academic index was not exposed or migrated.
- **What's next:** [architecture and release gates](docs/mcp-roadmap.md). Connecting ChatGPT or Claude to the real site requires an approved HTTPS endpoint, a real issuer, an eligible client/account, and approved external-transfer rights to the selected material. No public connection URL has been issued.
- **Professor-facing evaluation:** [中文：现实宿主同模型的三条件对照与首次批准](docs/mcp-faculty-host-pilot.zh.md). The approval worksheet and balanced run-order helper record a plan only; no real remote AI assessment has been run.

- **New experimental offline workflow:** [fictional starter, reviewed manifest, explicit grant planning and manual search/fetch](evaluation/mcp_local_paper_manual/README.md). A separate scripted-model-double QA candidate uses actual in-process MCP tools, same-turn source checks and citation receipts. This is a tested fictional-only local development path, not a real model or installed/remote corpus connection; the existing two-excerpt offline launcher and website are unchanged.

- **December 30 independent development candidate:** [integrated verification, source versus artifact, and remote readiness](docs/mcp-nightly-candidate-20261230.md). A prior genuine signed-in Codex CLI test is verified with three fictional sources only; public ChatGPT web connectivity and real corpus approval remain unverified. The 32-source SQL profile is opt-in and is not deployed.

- **Independent remote pilot review branch:** [recovered original remote runtime and native requalification](evaluation/mcp_remote_runtime/NATIVE_REQUALIFICATION_REPORT.md). Linux native synthetic SQL and actual loopback TLS/official SDK passed; the gateway, real issuer and commercial host remain unverified. The two-excerpt pilot is not a deployed or packaged general-corpus service.

- **New protected remote operator kit:** [MRRemote1 frozen wheel and manual Linux package](packaging/mcp_server/MRRemotePilotWheel1.md). Fresh offline install and actual protected two-fictional-source native SQL/TLS/official SDK passed; independent eligibility, issuer and public gateway remain unverified. No website deployment.

- **Installed OAuth end-to-end:** [official SDK through the protected remote package](evaluation/mcp_remote_runtime/OAUTH_INSTALLED_REPORT.md) verifies fictional discovery, PKCE, consent, recipient SQL search/fetch, token rotation/revoke and exact receipt. Real host remains unverified; [next actual connection decisions (中文)](docs/mcp-actual-connection-checklist.zh.md).

## Project vision

The platform is intended to support E-CARGO learning and academic research, help new users explore where E-CARGO may fit real problems, and connect domain knowledge with LLM reasoning. Its long-term goal is to make research assistance and problem formulation more transparent, evidence-based, and verifiable. The system must be able to identify missing evidence or requirements instead of presenting unsupported conclusions.

## Product modules

### E-CARGO Solution Advisor — FOUNDATION PROTOTYPE

For enterprise users, developers, and researchers who may not have prior E-CARGO knowledge. The Advisor is intended to guide users from a business problem toward a structured, reviewable solution when E-CARGO is applicable.

Planned capabilities include:

- Business problem understanding and E-CARGO applicability assessment
- Requirement completeness and consistency checking
- E-CARGO model selection and mathematical formulation
- Solver integration and independent solution verification
- Explainable solution proposals and project workspaces

The **Constraint Discovery Engine** remains the first technical milestone within the Advisor track; that track is deferred in favor of Research Copilot and MCP. The current CLI prototype explores problem intake, typed candidate extraction, source-span provenance, unknown-value preservation, deterministic readiness checks, and clarification prompts. The repository also contains opt-in, synthetic browser examples. They do not expose a live Advisor API, run a model or solver, or store user data. The earlier bounded CLI Qwen smoke extracted none of the expected agents or roles; that historical result does not verify real chat quality. See the [MVP guide](docs/solution-advisor/MVP_GUIDE.md) and [synthetic smoke report](evaluation/solution_advisor/PHASE_3_SYNTHETIC_SMOKE_REPORT.md).

### E-CARGO Research Copilot — IN PROGRESS

For E-CARGO and RBC researchers, graduate students, and academic researchers. The **E-CARGO Research Copilot** provides an indexed literature workspace for evidence-grounded Q&A, paper discovery, and source inspection.

**Implemented foundations** include an academic knowledge base, paper-management APIs and UI, PDF text ingestion, lexical and pgvector semantic search, an evidence-bounded RAG path, structural citation-provenance checks, a bounded read-only Research Agent, and a React chat/library/source-inspection interface.

**Historical source checkpoint:** a live RAG request at the earlier source checkpoint did not complete within its observation window. The separate runtime progress below records later observations; semantic answer reliability remains under investigation. Citation provenance checks confirm source identity and request scope; they do not establish that a citation semantically supports every claim. A distinct mathematical-explanation workflow is still in progress. Multi-paper comparison, research-gap analysis, and academic writing assistance are planned and are not represented as completed features.

## Research Copilot development and research checkpoint - 2026-12-23

**Documentation-only status update.** The currently running development service and this review branch are separate artifacts. v15 below is an observed backend runtime release label, not a Git tag or a claim that its implementation is present in this branch. This checkpoint preserves the existing source history and does not deploy the site.

### Runtime status and evaluation

- The development backend has completed 15 bounded release iterations since the December 22 checkpoint. Verified additions include explicit DOI/title/ISBN source resolution, source-specific follow-up handling, retrieval/citation-failure guidance, verified bibliographic metadata, and request-local exact embedding reuse. These are engineering improvements; they are not 15 demonstrations of better academic answer accuracy.
- The newest v15 change corrects a source-resolution boundary for substantive short questions with an explicit identifier. In an authenticated local-Qwen test, all three selected evidence items were from the requested book. This verifies source routing, not that the returned answer was a complete or semantically correct definition.
- Full frontend conversation-state and source-navigation candidates remain offline. Current backend release status is not evidence that those frontend features were deployed.
- Controlled, small, same-model diagnostics compare Qwen3:4B with no RAG, retrieved evidence, and manually source-verified evidence:

  | Development diagnostic | No RAG | RAG | Verified evidence |
  |---|---:|---:|---:|
  | 12 answerable non-formula questions (33 required points) | 4/33 | 19/33 | 22/33 |
  | 6 additional book questions (17 required points) | 1/17 | 10/17 | 14/17 |

  The first diagnostic also included two separate insufficiency controls (42 actual local calls in total); the second comprised 18 actual calls. These are manual point-level diagnostic scores, not question-level accuracy or independent expert validation. They do not establish statistical superiority or future GPT results.
- A separate earlier v12 browser exercise with 12 turns produced only 3/26 required points across its nine technical questions, with 0/9 strictly complete, error-free, supported answers. The later v13-v15 individual source-routing tests did not rerun or supersede that whole quality exercise. Citation provenance and semantic support remain distinct.

### Research direction: role-based adaptive evidence verification and recovery

The proposed research investigation treats source retrieval, constraint verification, and semantic evidence checking as distinct responsibilities, and asks whether genuinely complementary qualified executors can recover a verified failure under an equal resource budget. This is an isolated feasibility study, not an implemented production feature or an E-CARGO advantage claim. Existing research such as [RARR](https://aclanthology.org/2023.acl-long.910/) and [Chain-of-Verification](https://aclanthology.org/2024.findings-acl.212/) already provides verification/revision precedents; ordinary targeted retrieval and same-constraint exact allocation are necessary comparison baselines.

The first local feasibility attempt froze two previously observed development failure questions. The actual v15 request was captured before its first provider call, but the host memory gate prevented generation. **Status: RESOURCE_BLOCKED; 0 new model calls, no observed model failure or paired recovery outcome.** A subsequent actual retrieval matrix used two known development questions and six query views: 12 real retrieval runs and six actual query embeddings, with no generation. Dense and source-local lexical retrieval returned 8/24 and 16/24 candidate anchors, respectively; only 8/24 and 10/24 survived packing. These are repeated known-case views, not independent accuracy observations, and filter behavior differed. A separate recapture made one real Qwen call and one search, then stopped at the memory gate before the second call; no final failure/recovery outcome or A/B/C comparison was produced. A fixed-candidate, common-filter offline comparison then replayed 60 packs. On four source-disjoint previously recorded validation questions, whole-rank, balanced and rank-coverage methods retained 18/24, 18/24 and 15/24 anchors, respectively. Neither candidate was released. The next step is a frozen fresh source-disjoint study of real packing loss and genuinely complementary qualified tools, retaining existing valid evidence and comparing against strong ordinary baselines. These findings are negative or preliminary evidence, not an E-CARGO-specific algorithm advantage. No corpus passages, raw answers, or private system records are published with this checkpoint.


## System architecture

```mermaid
flowchart LR
    User[Researchers and users] --> UI[React frontend<br/>Research Copilot UI]
    UI --> API[Shared FastAPI backend]

    subgraph Current[Current shared Research Copilot infrastructure]
        API --> Ingest[PDF text ingestion]
        Ingest --> Embed[Local Sentence Transformers embeddings]
        Embed --> DB[(PostgreSQL 16<br/>pgvector)]
        API --> Retrieve[Evidence retrieval and selection]
        Retrieve <--> DB
        API --> LLM[Ollama local LLM<br/>Qwen configured; live RAG reliability under investigation]
    end

    Advisor[E-CARGO Solution Advisor<br/>isolated CLI and synthetic UI] -. no live Advisor route .-> API
```

The diagram shows the current shared knowledge path and isolated Advisor boundary. Availability of PostgreSQL, embeddings, or local Qwen does not by itself verify a successful or grounded RAG answer.

## Phase 2.1 benchmark and runtime status — 2026-12-15

The model-agnostic Phase 2 implementation is integrated into the local development API. The five-question pilot verifies bounded execution through the local Literature RAG and Research Agent paths; it does not establish academic accuracy or semantic citation support.

| Area | Status | Current evidence and limits |
|---|---|---|
| Candidate benchmark | VERIFIED — LOCAL STRUCTURE | 30/30 records passed structural validation. All 30 generated reference answers remain unverified candidate data. |
| Source resolution | CANDIDATE MATCH — HUMAN REVIEW REQUIRED | 39 references map to one local book-file record; 38 physical pages have indexed chunks and one has no physical page. No supplied passage was verified as supporting a claim. |
| Local API / provider architecture | VERIFIED — INTEGRATED LOCAL | Running API build ID efe7f6baf2f66260 includes app.llm; /health returned HTTP 200. Local Ollama qwen3:4b completed the bounded pilot. |
| Pilot execution | VERIFIED — TECHNICAL ONLY | 10/10 requests completed and returned answered. Mean latency 4.19 seconds; maximum 15.43 seconds; 14 structurally valid and 0 structurally invalid citations. Human quality review is pending. |
| Human evaluation | BLOCKED ON REVIEW | No answer, evidence, fact, citation-support, or relevance labels have been verified. Academic metrics remain pending. |
| Online providers | MOCK-TESTED ONLY — SECURITY REVIEW REQUIRED | OpenAI-compatible adapter has mock transport coverage. The current policy does not classify/redact sensitive user prompts or enforce network-layer egress restrictions, and provider privacy/retention terms are unreviewed. Online inference and external evidence transfer remain disabled. |
| Research Agent tools | IMPLEMENTED — OWNER DECISION PENDING | Runtime has five bounded read-only operations; AGENTS.md and the project Skill still specify a two-tool MVP. No tool scope was changed. |
| Hosted development site | NOT VERIFIED IN THIS MISSION | No Worker deployment or authenticated browser request was performed. |

Post-integration checks: the full backend suite passed **218 tests** against an isolated disposable pgvector database; benchmark tooling passed **24 tests**; Solution Advisor evaluation/demo tests passed **4 tests**. Frontend ESLint passed, Worker/config tests passed **10/10**, and the Cloudflare-mode build passed. Ruff lint passed for all backend and evaluation code, and all changed Python files passed Ruff formatting checks. No live provider call or deployment was part of this synchronization. These checks do not establish academic answer quality or real external-provider security.

The original benchmark files, populated review tables, raw pilot answers, retrieved passages, full source/chunk mappings, and system-ID mapping remain in the Git-ignored local-private workspace. See the [Phase 2.1 integration report](evaluation/benchmark_v1/PHASE_2_1_BENCHMARK_INTEGRATION_REPORT.md), [benchmark review index](evaluation/benchmark_v1/README.md), and [canonical roadmap](docs/DEVELOPMENT_ROADMAP.md).

**Evaluation limitations:** five pilot questions overlap historical regression cases, so pilot results are not independent confirmatory evidence. Candidate book identity and claim support remain human-review items; all candidate answers are unverified. The blinded system mapping is kept outside the reviewer package, but the identity/split review is not complete.

## Solution Advisor development checkpoint — 2026-12-16

For the separately tested multi-turn candidate and its limits, see the [Stage 1 review](docs/solution-advisor/STAGE1_MULTITURN_REVIEW.md). Planned GPT integration for both features is covered in the [OpenAI API readiness checklist](docs/architecture/OPENAI_API_READINESS.md); neither feature enables GPT in this branch.

This source checkpoint covers the constraint-discovery foundation: typed drafts, source evidence, clarification, deterministic review, and synthetic regression tooling. A separate opt-in synthetic workspace illustrates how a draft can develop through conversation. It is not the hosted Stage 1 beta and does not establish live-provider quality.

- **Stage 1 (in progress):** a user describes a problem in their own words. The Advisor identifies applicable modeling candidates, asks for decision-relevant missing inputs, and shows collected, unconfirmed, missing, or conflicting values with their sources. It should say when an appropriate model is not yet known or is unsupported.
- **Stage 2 (planned):** agent/role assessment, qualification matrix construction, and solver-backed optimization with independent checking. Completing a Stage 1 draft never means that the problem was solved.
- **Release boundary:** private development deployments have their own access, real-chat, and rollback checks. Publishing this repository checkpoint does not deploy or verify a hosted service. Semantic Research Copilot citation review is still pending.

## Development roadmap

| Milestone | Status |
|---|---|
| Shared knowledge infrastructure | **VERIFIED — INTEGRATED** |
| Reliable RAG and Research Copilot | **IN PROGRESS** |
| E-CARGO MCP Server (current development priority) | **RUNNABLE LOCAL CANDIDATE — no public connector or commercial-host acceptance** |
| Advanced research features | **PLANNED** |
| Solution Advisor intake/readiness foundation | **FOUNDATION IMPLEMENTED — LOCAL CLI AND SYNTHETIC UI; REAL CHAT UNVERIFIED** |
| Constraint Discovery Engine | **PARTIAL PROTOTYPE — SYNTHETIC FIXTURE VERIFIED; QWEN EXTRACTION QUALITY FAILED SMOKE** |
| Mathematical modeling and solution verification | **PLANNED** |
| Evaluation, security, and deployment | **IN PROGRESS** |

See the [canonical Development Roadmap](docs/DEVELOPMENT_ROADMAP.md) for stage objectives, implementation status, evidence, dependencies, acceptance criteria, and next tasks. It is the source of truth for milestone progress.

## Future research directions

The following are research and development directions, not claims of current capability:

- **Domain-specific RAG:** evaluate retrieval and answer quality for E-CARGO/RBC literature.
- **Evidence-grounded academic research:** assess claim-to-source support, abstention, and citation reliability with human-reviewed data.
- **E-CARGO constraint discovery:** identify relevant, missing, and conflicting requirements with domain review.
- **Domain-specific LLM fine-tuning:** investigate only after suitable data, evaluation criteria, and model-governance requirements are established.
- **Solver-verified problem formulation:** explore bounded solver integration and independent verification after formulation rules are validated.

## Technology stack

Current project technologies include:

- **Backend:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Psycopg, and Alembic
- **Knowledge storage:** PostgreSQL 16 and pgvector
- **Document and embedding pipeline:** PyMuPDF and Sentence Transformers with a pinned local 384-dimensional embedding model
- **Local inference:** Ollama provider with Qwen model support
- **Frontend:** React, TypeScript, Vite, and Tailwind CSS
- **Local services:** Docker Compose
- **Private development deployment:** Cloudflare Workers and Cloudflare Access

Amazon Bedrock, Titan embeddings, and Strands Agents are not listed as integrated technologies; they remain unimplemented or approval-gated directions in the project documentation.

## Local development

The development environment uses Python 3.12, Docker Compose, and Node.js/npm for the web interface. Research PDFs are not included in this repository; provide only material you are authorized to use in the configured local corpus directory. Keep `.env` and credentials private.

```bash
cp .env.example .env
# Set a private POSTGRES_PASSWORD in .env before starting Compose.
docker compose up --build -d
docker compose exec api alembic -c alembic.ini upgrade head
curl http://127.0.0.1:8000/health
```

To run the web client in a separate terminal:

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev -- --host 127.0.0.1 --port 5174
```

The default RAG provider is `mock`, which exercises retrieval/evidence contracts without generating an academic answer. Ollama use requires an explicitly configured, trusted local endpoint and installed model. See the [Cloudflare development deployment guide](docs/cloudflare-dev.md) for the private Worker setup.

## Documentation

- [MCP Server roadmap](docs/mcp-roadmap.md): implemented local retrieval service, client contracts and remaining pilot gates.

- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md) — canonical product milestones and progress
- [Project State](PROJECT_STATE.md) — detailed engineering status and handoff
- [Architecture decisions](DECISIONS.md) — accepted design decisions
- [Architecture reference](.agents/skills/enterprise-ai-support-agent/references/architecture.md) — Research Copilot data flow and boundaries
- [Local development setup](#local-development) — quick local setup in this README
- [Private Cloudflare development setup](docs/cloudflare-dev.md)
- [Repository instructions](AGENTS.md)

## Project status and limitations

E-CARGO AI Platform is an active research and development project, not an enterprise production-ready product. The Research Copilot is the current hosted development focus; answer reliability, semantic citation support, and evaluation remain active work. The Solution Advisor is an isolated foundation with a local CLI and opt-in synthetic browser examples, not a live hosted modeling or solving service in this checkpoint. Real chat quality and deployment readiness are not established. Constraint discovery remains the first technical milestone of the deferred Advisor track. The immediate development priority is retrieval-only MCP, without replacing the existing web path. Broader access requires stronger application-level authorization, data isolation, backup/recovery, and operational verification.
