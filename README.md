# E-CARGO AI Platform

**Evidence-grounded AI for E-CARGO research and real-world problem solving.**

The E-CARGO AI Platform aims to connect E-CARGO and Role-Based Collaboration (RBC) knowledge with language-model assistance and, over time, verifiable problem-solving workflows. This repository currently develops the **E-CARGO Research Copilot**. The **E-CARGO Solution Advisor** is a planned product module.

## Project vision

The platform is intended to support E-CARGO learning and academic research, help new users explore where E-CARGO may fit real problems, and connect domain knowledge with LLM reasoning. Its long-term goal is to make research assistance and problem formulation more transparent, evidence-based, and verifiable. The system must be able to identify missing evidence or requirements instead of presenting unsupported conclusions.

## Product modules

### E-CARGO Solution Advisor — PLANNED

For enterprise users, developers, and researchers who may not have prior E-CARGO knowledge. The Advisor is intended to guide users from a business problem toward a structured, reviewable solution when E-CARGO is applicable.

Planned capabilities include:

- Business problem understanding and E-CARGO applicability assessment
- Requirement completeness and consistency checking
- E-CARGO model selection and mathematical formulation
- Solver integration and independent solution verification
- Explainable solution proposals and project workspaces

The **Constraint Discovery Engine** is the first strategic priority. Its design must distinguish user-confirmed facts, inferred assumptions, missing information, and validated constraints. No Solution Advisor implementation was found in this repository.

### E-CARGO Research Copilot — IN PROGRESS

For E-CARGO and RBC researchers, graduate students, and academic researchers. The **E-CARGO Research Copilot** provides an indexed literature workspace for evidence-grounded Q&A, paper discovery, and source inspection.

**Implemented foundations** include an academic knowledge base, paper-management APIs and UI, PDF text ingestion, lexical and pgvector semantic search, an evidence-bounded RAG path, structural citation-provenance checks, a bounded read-only Research Agent, and a React chat/library/source-inspection interface.

**Verification and planned work:** the current live RAG request did not complete within its observation window, so end-to-end generation reliability is under investigation. Citation provenance checks confirm source identity and request scope; they do not establish that a citation semantically supports every claim. A distinct mathematical-explanation workflow is still in progress. Multi-paper comparison, research-gap analysis, and academic writing assistance are planned and are not represented as completed features.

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

    Advisor[E-CARGO Solution Advisor<br/>PLANNED] -. future module .-> API
```

The diagram shows the current shared knowledge path and the planned Advisor boundary. Availability of PostgreSQL, embeddings, and a local Qwen model does not by itself verify a successful or grounded RAG answer.

## Pre-benchmark status — 2026-12-14

This snapshot records local verification before human-annotated scientific evaluation. The latest real Qwen sample is from 2026-12-10; no model inference was run on 2026-12-14. HTTP success and structurally valid citation provenance do not establish academic correctness.

Status and evidence below reflect the repository audit on **2026-12-02**. The canonical roadmap contains detailed acceptance criteria and blockers.

| Area | Status | Current evidence and limits |
|---|---|---|
| PostgreSQL and pgvector | **VERIFIED — LOCAL** | Read-only snapshot: PostgreSQL 16.15, pgvector 0.8.7; 26 documents, 1,687 chunks, and 1,687 pinned 384-D embeddings. Corpus fingerprint: `26abd9812a08b81efc0d59da75d04880aba03c97a87b48848099c5119c164840`. |
| PDF coverage | **VERIFIED — LOCAL, coverage only** | The 389-page Zhu book has chunks on every physical page and 675/675 embeddings. Text-overlap metrics do not verify formula, reading-order, or definition fidelity. Source PDFs and rendered pages remain outside Git. |
| Ollama / Qwen | **VERIFIED — LOCAL SAMPLE** | Active API configuration selects `qwen3:4b`. The latest seven bounded Research Agent calls (Dec 10) had six `answered`, one `insufficient_evidence`, 16 structural citations, and zero structurally invalid citations. Relevance and claim support remain unreviewed. |
| React frontend | **VERIFIED — LOCAL** | On Dec 14, all 20 Node tests passed; ESLint, Cloudflare-mode build, and 10 Worker/config tests passed. No Worker was deployed in this synchronization task. |
| Research Agent | **IMPLEMENTED — VERIFIED — LOCAL SAMPLE** | Bounded read-only orchestration was exercised locally. The implementation currently exposes five tool operations while AGENTS.md/Skill specify a two-tool MVP; resolve this governance mismatch before benchmark conclusions. |
| Research RAG answer generation | **VERIFIED — LOCAL SAMPLE; NOT SCIENTIFICALLY EVALUATED** | Six of seven latest bounded Agent requests answered; one abstained. The owner-reported request exceeding 20 minutes remains **NOT VERIFIED — request did not complete within the observation window**; its cause is unknown. |
| Citation support | **IN PROGRESS** | Server-side structural provenance validation is active. Claim-level semantic support has not been established by human review. |
| E-CARGO Solution Advisor | **PLANNED** | No Advisor API, schemas, workflow, or UI were found. |

On Dec 14, the full backend suite passed **189 tests** in a disposable Python 3.12 container and isolated temporary pgvector database. The evaluation runner passed **12 tests**; Ruff, Python compilation, frontend tests/lint/build, and Cloudflare preflight passed. The 30-question/two-mode matrix has 60 candidate combinations; they were validation-only (`NOT_RUN`) in this snapshot. Human relevance labels, verified gold answers, and a held-out scientific evaluation are still absent. See the [development roadmap](docs/DEVELOPMENT_ROADMAP.md) and [quality engineering handoff](evaluation/QUALITY_ENGINEERING_HANDOFF.md).

## Development roadmap

| Milestone | Status |
|---|---|
| Shared knowledge infrastructure | **VERIFIED — INTEGRATED** |
| Reliable RAG and Research Copilot | **IN PROGRESS** |
| Advanced research features | **PLANNED** |
| Solution Advisor foundation | **PLANNED** |
| Constraint Discovery Engine | **PLANNED — STRATEGIC PRIORITY** |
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

- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md) — canonical product milestones and progress
- [Project State](PROJECT_STATE.md) — detailed engineering status and handoff
- [Architecture decisions](DECISIONS.md) — accepted design decisions
- [Architecture reference](.agents/skills/enterprise-ai-support-agent/references/architecture.md) — Research Copilot data flow and boundaries
- [Local development setup](#local-development) — quick local setup in this README
- [Private Cloudflare development setup](docs/cloudflare-dev.md)
- [Repository instructions](AGENTS.md)

## Project status and limitations

E-CARGO AI Platform is an active research and development project, not an enterprise production-ready product. The Research Copilot is the current development focus; answer reliability, semantic citation support, and evaluation remain active work. The Solution Advisor is a future direction, with constraint discovery as its first strategic priority. Broader access requires stronger application-level authorization, data isolation, backup/recovery, and operational verification.
