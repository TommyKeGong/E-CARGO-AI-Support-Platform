# E-CARGO AI Platform

The platform is intended to provide an **E-CARGO Research Copilot** and a future **E-CARGO Solution Advisor**. This repository currently implements the Research Copilot / E-CARGO Knowledge Agent; the Solution Advisor has not been implemented. See the [canonical development roadmap](docs/DEVELOPMENT_ROADMAP.md) for audited status, milestones, evidence, and blockers.

## Scope

The intended corpus covers RBC, E-CARGO, GRA, GMRA, mathematical formulations, role-assignment algorithms, and documented applications including immigration policy simulation, clinical therapy planning, and scheduling. Sources must be user-provided, authorised, or publicly usable. This repository neither automatically downloads papers nor publishes restricted documents.

The MVP excludes GMRA solving, optimisation, experiment execution, arbitrary code execution, and automatic mathematical-model generation.

## Current status

As of 2026-12-02, the local API and PostgreSQL/pgvector containers are healthy; the corpus contains 25 papers, 1,012 chunks, and 1,012 pinned 384-dimensional embeddings. The configured Ollama endpoint and Qwen model are available. Frontend lint, Cloudflare build, and 14 frontend tests passed in the audit. Backend tests were not rerun because the host has Python 3.13 (the project requires Python 3.12) and the running Python 3.12 API image has no pytest.

The current user-reported live RAG request exceeded its observation window and is **not verified**; no cause is assigned. The private Cloudflare development deployment is separate from production. Source PDFs remain local and ignored by Git; bibliographic metadata is not inferred from filenames or paper contents.

## Local commands

```bash
cd backend
set -a; source ../.env; set +a
export DATABASE_URL="postgresql+psycopg://enterprise_support:${POSTGRES_PASSWORD}@127.0.0.1:5432/enterprise_support"
.venv/bin/python -m pytest
.venv/bin/ruff check .

# Generate only missing local baseline embeddings; repeat runs skip existing rows.
.venv/bin/python -m app.embeddings.cli
```

Create ignored local `.env` from [.env.example](.env.example), set a private password, and start the local services:

```bash
docker compose up --build -d
docker compose exec api alembic -c alembic.ini upgrade head
docker compose exec api sh -lc 'python -m app.ingestion.cli /app/kb/*.pdf'
docker compose exec api python -m app.embeddings.cli
curl http://127.0.0.1:8000/health
```

Compose mounts the user-provided `papers/papers/` directory read-only at `/app/kb`; source PDFs stay outside Git.
The PostgreSQL and Hugging Face model caches use persistent Docker volumes. Compose binds the API and database
only to loopback. The default provider is `mock`; it retrieves evidence without generating an answer. To use an
already-installed local Ollama model, configure its model and explicitly trusted endpoint in the ignored `.env`.

Then open [Swagger UI](http://127.0.0.1:8000/docs). Under the **papers** group, use **Try it out** on:

- `GET /api/v1/papers` to see imported records and chunk counts.
- `GET /api/v1/papers/{document_id}` after copying an ID from the list.
- `GET /api/v1/papers/{document_id}/chunks` with `limit` and `offset` to inspect bounded source text.
- `GET /api/v1/papers/search` with `q=E-CARGO`; this is explicitly a bounded keyword search, not semantic retrieval.
- `GET /api/v1/papers/semantic-search` with `q=What is the E-CARGO model?` and optional `top_k` (1..20) or `document_id`. This is a pgvector cosine search over the local 384-dimensional model, not an answer or answer-confidence API.
- `POST /api/v1/ask` with `{ "question": "What is E-CARGO?", "top_k": 5, "debug_retrieval": true }`. With the current `mock` provider, it returns `status: "evidence_retrieved"` and `answer: null`, never a simulated scholarly answer. `evidence` contains the complete selected local chunk text, source, physical page, and retrieval `similarity_score`. Debug mode additionally returns every ranked Top-K candidate with `rank`, `selected`, and its actual `selection_reason`; it is for local inspection only.

To opt into Ollama, configure `RAG_PROVIDER=ollama`, `OLLAMA_MODEL`, and optionally `OLLAMA_BASE_URL` and
`OLLAMA_TIMEOUT_SECONDS`. No model name or endpoint is built into the application. For a non-loopback private
endpoint, `OLLAMA_TRUSTED_BASE_URL` must exactly equal `OLLAMA_BASE_URL`; this is an explicit acknowledgement
that selected evidence will be transmitted to that host. Do not configure an untrusted endpoint. An unavailable
service, timeout, missing model, or invalid model JSON becomes `provider_error`; an explicit empty-answer/
no-citation model abstention becomes `insufficient_evidence`.

```bash
RAG_PROVIDER=ollama
OLLAMA_MODEL=your-installed-model
OLLAMA_BASE_URL=http://your-approved-private-ollama-host:11434
OLLAMA_TRUSTED_BASE_URL=http://your-approved-private-ollama-host:11434
OLLAMA_TIMEOUT_SECONDS=120
```

## Local web interface (Phase 5A)

The frontend is a separate local development process. It does not start Docker, create a database, or configure
Ollama. Start the existing private backend first, then in a second terminal:

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev -- --host 127.0.0.1 --port 5174
```

`VITE_API_BASE_URL` defaults to `http://127.0.0.1:8000`; set it in ignored `frontend/.env.local` when the local
backend uses another origin. This workspace uses port 5174 because another local app occupies 5173. The backend
permits only explicit loopback origins from `FRONTEND_ORIGINS` and does not use wildcard CORS or browser credentials.

The Chat view calls `POST /api/v1/ask` or `POST /api/v1/agent/ask` according to the selected mode and renders
the returned evidence, citations, status, and safe agent trace. The Library view calls the existing document
list/upload/detail/chunk/delete endpoints. The Sources view calls the existing indexed page-context endpoint; it
labels that text as incomplete indexed extraction rather than an original PDF page. The frontend must remain
local/private until the API has authentication, authorisation, rights-aware content exposure, and a deployment
security review.

## Cloudflare development deployment

The isolated development deployment is documented in [docs/cloudflare-dev.md](docs/cloudflare-dev.md). The current Worker is deployed behind the existing Cloudflare Access application; an anonymous homepage request returned HTTP 302 to Access, while an anonymous API-host request returned HTTP 401. `SITE_ACCESS_READY=false` remains in Wrangler configuration, but the current Worker does not read that value when serving static assets. Cloudflare Access is the frontend edge control; API readiness and Service Auth are handled separately. Do not weaken or remove the Access policy.

## Document management

`POST /api/v1/documents` accepts one `file` multipart field with an `application/pdf` PDF. It validates the
filename, type, PDF signature, parser result, and `DOCUMENT_UPLOAD_MAX_BYTES` (25 MiB by default), then uses the
same deterministic ingestion and pinned local embedding model as the command-line flow. A duplicate SHA-256 is
reported without regenerating embeddings. No upload path or temporary filename is returned.

```bash
curl --request POST http://127.0.0.1:8000/api/v1/documents \
  --form 'file=@/absolute/path/to/authorised-paper.pdf;type=application/pdf'

curl 'http://127.0.0.1:8000/api/v1/documents?limit=20&offset=0'
curl 'http://127.0.0.1:8000/api/v1/documents/DOC-example/chunks?pdf_page_number=4'
curl --request DELETE http://127.0.0.1:8000/api/v1/documents/DOC-example
```

Deletion removes exactly one document and its dependent embeddings/chunks/sections in a database transaction.
It cannot restore the source because upload originals are intentionally not retained. Do not expose upload or
delete endpoints beyond a local/private authenticated environment.

For a negative-path check, use a non-existent `document_id` and expect `404`, or submit an empty `q` and expect `422`.

Ports bind only to `127.0.0.1`; the literature corpus mount is read-only. These endpoints have no authentication and are for local acceptance only. AWS/Bedrock needs explicit approval because calls may incur cost.

## Research tools

`app.research_tools.ResearchTools` is the reusable, database-backed interface for future supervised agent work:

- `search_papers(query, top_k=5, document_ids=None)` returns at most 20 pgvector-ranked chunks with document,
  chunk, source filename, physical page, full indexed text, and similarity-score provenance.
- `list_papers(page=1, page_size=20)`, `get_document(document_id)`, and
  `read_chunks(document_id, page=1, page_size=20)` expose bounded persisted metadata and chunks.
- `get_page_context(document_id, pdf_page_number)` aggregates only persisted indexed chunks for one physical page.
  Its `is_complete_original_pdf_page` value is always `false`: an empty response can mean that the source page
  had no extractable/indexed text, and the API never recreates the original PDF page.

All tool results are Pydantic-validated and citation-compatible where they contain chunk provenance. Inputs are
bounded (`top_k` 1..20, `page_size` 1..100); unknown document IDs raise a typed not-found result in Python and
produce a 404 through the HTTP adapter. The only new HTTP capability is
`GET /api/v1/documents/{document_id}/pages/{pdf_page_number}/context`, because listing, detail, chunks, and
semantic search are already available through existing endpoints. Tools do not accept file paths, SQL, or shell
commands and remain local/private read-only functionality.

## Bounded research agent

`POST /api/v1/agent/ask` preserves the existing `/api/v1/ask` behaviour and adds a separate request-scoped
orchestrator. Its fixed registry is `search_papers`, `list_papers`, `get_document`, `read_chunks`, and
`get_page_context`; no filesystem, shell, SQL, network, write, or arbitrary tool is available. The defaults and
hard ceilings are five calls, eight steps, fifteen evidence items, 20,000 tool-result characters, and 180 seconds.
Optional environment settings beginning with `AGENT_` may only tighten those limits.

```bash
curl --request POST http://127.0.0.1:8000/api/v1/agent/ask \
  --header 'content-type: application/json' \
  --data '{"question":"Explain the E-CARGO role assignment mechanism.","max_tool_calls":5}'
```

With `RAG_PROVIDER=mock`, the endpoint retrieves auditable evidence but intentionally returns no generated
academic answer. With an explicitly trusted Ollama configuration, tool actions and final citations are strict JSON
and every citation is checked against evidence retrieved during the same request. That structural check does not
prove the answer is semantically supported. `debug_trace` contains only tool-event metadata, never prompts,
credentials, or provider payloads.

## Retrieval boundary

`/search` is lexical PostgreSQL `ILIKE` matching. `/semantic-search` embeds the query with the same local Sentence Transformers model used for corpus vectors and asks PostgreSQL/pgvector to rank one model family by cosine distance. Neither endpoint is an Agentic RAG answer service, and `similarity_score` is not a probability that a claim is correct.

The first local-model use downloads only public model artifacts from Hugging Face into the local cache. It does not send PDF or chunk text to Hugging Face. The current Compose configuration has no host-mounted model cache, so rebuilding the API container can require this download again. The local baseline has its own `chunk_embeddings` table, so it cannot mix its 384-dimensional vectors with the existing nullable Titan-reserved `paper_chunks.embedding vector(512)` column. Before an eventual Titan run, obtain explicit AWS cost/permission approval and keep model families separate.

## Grounded ask boundary

`POST /api/v1/ask` performs revision-scoped semantic retrieval, bounds/deduplicates selected evidence, and
structurally validates every provider citation against both the request's evidence and the PostgreSQL chunk/page
record. This prevents a provider from citing an un-retrieved or nonexistent chunk. It does not prove that an
answer's claim is semantically supported; that requires separate evaluation and human review.

The default `mock` provider intentionally produces no answer (`answer: null`). It makes no external request
and is only an end-to-end retrieval/evidence contract harness. The local `evidence.text` and debug fields expose
full authorised chunk text only for local development; production requires rights-aware access control and
content-exposure policy. A real Bedrock/Strands provider is future work requiring your
explicit permission, credentials, model/region selection, and cost review. See
[Phase 3A design](docs/phase3a_grounded_rag_design.md).
