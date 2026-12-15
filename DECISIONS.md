# Architecture Decision Log

## ADR-024 - 2026-12-15 - Isolated local Solution Advisor prototype boundary

Status: Accepted for local experimentation only; product integration and domain mapping remain pending review.

Decision: Implement the first problem-understanding-to-readiness slice as a separate backend package and CLI using the shared provider contract. Keep extraction candidates typed, preserve unknown values, require exact user-source spans for explicit claims, and retain unconfirmed human review status. Use only bundled synthetic examples and a bounded local Ollama option. Do not add an API route, UI, database persistence, academic-corpus access, formal E-CARGO/GRA/GMRA formulation, solver, automatic decisions, or hosted deployment in this phase.

Consequences: Synthetic fixture tests establish schema and fail-closed behavior only. The one Qwen smoke completed technically but missed all expected agents and roles, so extraction quality is not verified. Formal E-CARGO mappings require domain-expert review. Research Copilot behavior and corpus remain separate. See `docs/solution-advisor/DOMAIN_CONTRACT.md` and `evaluation/solution_advisor/PHASE_3_SYNTHETIC_SMOKE_REPORT.md`.

## ADR-023 - 2026-12-15 - Candidate benchmark data and evidence-gated evaluation

Status: Accepted for local benchmark v1.

Decision: Preserve the externally generated benchmark source files byte-for-byte with recorded hashes. Treat all imported answers, evidence references, source labels, fact essentiality, and answerability as candidate claims until independent human review. Do not send candidate answers to any model, do not insert benchmark answers into the production corpus, and do not treat title/page/chunk matches as proof of claim support. Keep populated review artifacts, source passages, aliases, and model outputs in Git-ignored local storage. Permit an initial serial local Qwen pilot only for execution-pipeline validation; keep closed-book and retrieved-evidence conditions separate, require human-verified persisted passages for oracle evidence, and hold out questions from iterative execution until separately reviewed and authorized.

Consequences: Pilot completion, retrieval counts, structural citations, and latency are technical metrics, not academic accuracy. Human metrics use only explicit judgments and exclude missing labels from their denominators. Online inference remains disabled; no model fine-tuning, held-out run, corpus write, or hosted Worker deployment is part of this benchmark integration.

## ADR-022 - 2026-12-14 - Provider-neutral generation and fail-closed external inference

Status: Accepted; integrated into the local development API on 2026-12-15. The Cloudflare Worker was not deployed or changed.

Decision: Define a synchronous normalized `GenerationRequest` / `GenerationResult` protocol used by shared
grounded RAG and Research Agent orchestration. Resolve provider/model choices only from server-side profiles.
Keep the existing Ollama path as the local reference adapter and confine Ollama request/response details and
Qwen reasoning controls to that adapter. Expose an optional OpenAI-compatible Chat Completions adapter only
for an operator-allowlisted HTTPS URL; do not claim compatibility with native Responses API or every service
that calls itself OpenAI-compatible.

Disable online inference and external evidence transfer by default. External requests require both explicit
gates, an allowlisted provider and exact base URL, server-side credentials, an explicitly allowed persisted
rights status for every passage, and evidence/item/request character bounds. Unknown rights are denied. Include
tool schemas, tool-call history, and structured response schema in the prompt-character budget; separately
bound output tokens and never present character counts as tokenizer usage.

Keep citation parsing and validation provider-independent and request-scoped. Structural provenance remains
separate from human-reviewed semantic claim support. Do not add automatic paid fallback or send academic
content externally without a separately reviewed provider/data policy.

Consequences: Mock tests can verify protocol normalization and egress guards but cannot establish real remote
service compatibility or academic answer quality. Model context limits are not inferred from model names;
the current prompt budget uses characters, not tokens. The local development API now runs this implementation;
the Worker and authenticated hosted route were not deployed or verified. Online provider integration remains
mock-tested and benchmark labels remain pending human review.

## ADR-021 - 2026-12-10 - Conservative query-task routing and bounded definition fallback

Status: Accepted for the local Research Agent implementation; the route fix was regression-tested and the
local API was rebuilt. Hosted Worker/Tunnel verification was not performed.

Decision: Preserve the original user question and use the shared deterministic, concept-agnostic query
understanding parser to distinguish direct single-target definitions from aspects such as limitations,
objectives, applications, constraints, comparisons, and general research. A task label is a retrieval-planning
signal, not proof of answerability. Keep dense pgvector retrieval as the general path and retain the existing
dense/lexical rank-fusion path only for explicit direct definitions. If that definition path has no
target-bearing passage, allow at most one bounded dense search for the extracted target when the request's
tool/deadline budget permits. Filter off-topic initial passages from model-facing observations for that
fallback. Continue to use request-scoped persisted evidence and the existing structural citation validator.

Consequences: This fixes a reproduced Research Agent false-abstention route for a limitations query without
weakening evidence or citation gates. A bounded post-fix local Qwen request answered that case. It does not
establish general semantic relevance, citation entailment, or answer accuracy. The phrasing “an example of
role collaboration” still abstained and remains unresolved. No definition index, hierarchy expansion, new
reranker, corpus write, Cloudflare change, or hosted deployment was made. Human-labeled evidence and
semantic claim review are required before claiming quality improvement or promoting broader adaptive
retrieval.

## ADR-020 - 2026-12-09 - Generic evidence-first retrieval for direct definitions

Status: Accepted; local development API rebuilt with this implementation on 2026-12-09. Authenticated browser/Worker routing was not verified in that deployment check.

Decision: Detect direct, single-target definition questions with conservative generic English and Chinese
patterns; extract the target without a concept whitelist. For those questions, combine bounded pgvector
candidates with PostgreSQL `simple` full-text candidates, retain passages containing the exact normalized
target, favor a same-sentence generic definition cue, and fuse dense/lexical ranks with reciprocal-rank
fusion. Do not add source authority from author names, filenames, or inferred document types. Honor explicit
document filters. The bounded Agent performs this retrieval from the original question before generation,
provides up to four complete passages to Qwen, and exposes no follow-up search or pagination tools for that
turn. It abstains if no passage contains the target. Citations remain limited to those passages and retain
the existing structural validator.

Consequences: Ordinary non-definition retrieval remains on the existing pgvector path. No PDF, chunk,
embedding, source metadata, or database row is changed or reindexed. The current corpus has no reviewed
source-type/authority field, and the Zhu book's bibliographic fields remain null with rights status unknown;
the book is selected only when its retrieved passage ranks by the same evidence signals as other sources.
The current full-text candidate query has no dedicated GIN index, so its latency must be checked as the
corpus grows. The definition-cue signal is a retrieval heuristic, not proof of semantic relevance or claim
entailment. A bounded Qwen replay against the rebuilt local development API answered the original GMRA query
with a structural citation to the Zhu book, physical PDF page 201; human claim-to-passage review and the
authenticated browser/Worker route remain unverified.

## ADR-018 - 2026-12-03 - Bounded per-document retrieval priority

Status: Accepted (explicit user direction for one user-provided paper)

Decision: Persist a bounded `retrieval_weight` on each paper, defaulting to 1.0. For
`E-CARGO and Role-Based Collaboration - 2021 - Zhu.pdf`, use 1.05 so its chunks receive a small
retrieval-order preference. Retrieve up to four times the requested top-k (maximum 80) using the
existing pgvector cosine index, then rerank only that candidate pool by `raw cosine similarity *
retrieval_weight`. Keep `similarity_score` and the evidence eligibility threshold based on raw cosine
similarity. Bound accepted weights to 0.75..1.25.

Consequences: Existing papers retain weight 1.0; vectors are not rewritten or rescaled, and citations
continue to report the original source and raw cosine score. The boost can affect rank only among the
bounded dense candidates and does not increase semantic confidence or weaken citation validation.

## ADR-019 - 2026-12-03 - Query-conditioned priority for foundational theory

Status: Accepted for broad non-definition theory queries (explicit user direction). Direct definitions use
ADR-020.

Decision: For broad, non-definition E-CARGO/RBC theory questions, the Research Agent identifies the imported
`E-CARGO and Role-Based Collaboration - 2021 - Zhu.pdf` from its persisted source filename and applies a
temporary 2.0 multiplier to that document's rank score. The detector excludes explicitly applied or
empirical scopes such as applications, case studies, experiments, algorithms, methods, and results. The
boost is applied only to the Research Agent's bounded pgvector candidate reranking; when active, candidate
retrieval expands from 4x to 8x requested top-k (maximum 160).

Consequences: The database's existing 1.05 `retrieval_weight`, vectors, raw cosine similarity, evidence
eligibility, citations, and non-matching queries remain unchanged. This is a ranking preference rather than
a claim that the selected paper is sufficient or that its passages semantically support every answer claim.

## ADR-017 — 2026-12-02 — Conservative query intent routing before retrieval
Status: Accepted (explicit user direction)

Decision: Run one shared deterministic intent router before both chat endpoints. Exact standalone
greetings, thanks, farewells, and assistant-help requests return short responses without embedding,
pgvector retrieval, evidence selection, citation validation, or Ollama inference. Only narrowly matched
creative small-talk requests may use the configured Ollama provider, with a 15-second ceiling, 128-token
output bound, and Qwen3 non-thinking mode when supported; these responses have no citations or evidence.
Factual, academic, ambiguous, and unmatched messages continue through the existing research path. A
follow-up becomes contextual only when bounded history includes a preceding research question; history
questions may shape retrieval but assistant messages never serve as evidence.

Consequences: Existing `POST /api/v1/ask` fields remain valid; request history and response intent metadata
are additive. No evidence selection, citation validation, academic corpus, database, Ollama deployment,
Cloudflare configuration, or research-agent tools are weakened or replaced. The frontend shows neutral
pending text until the route is known and labels non-research replies separately.

## ADR-016 — 2026-12-01 — Isolated, fail-closed Cloudflare development deployment
Status: Accepted (explicit user authorization)

Decision: Add a dedicated `ecargo-rag-dev` Worker and static frontend, with the new host
`ecargoragdev.kegong.dev`. Keep the API, PostgreSQL/pgvector, corpus, embeddings, and local Ollama on the user's
Windows machine. Route only an allowlisted set of existing frontend API paths through the Worker to a separate
`ecargo-api-dev.kegong.dev` hostname protected by a dedicated Cloudflare Access Service Auth token and Tunnel.
Disable `workers.dev` and preview/version URLs. Keep the Worker closed until the frontend email allowlist, API
Service Auth policy, token, and Tunnel have been configured and checked.

Consequences: The first Worker deployment is a 503 placeholder, not an enabled website. The Cloudflare hostname,
Access apps, API Service Token, and Tunnel must remain independent of the Personal RAG/portfolio resources. The
local workstation and services must be on for RAG requests. No backend/data migration or changes to the existing
local Compose stack are required. Approved frontend Access email addresses and Dashboard-created credentials are
still required before activation.

## ADR-015 — 2026-11-10 — Local frontend foundation with explicit development CORS
Status: Accepted (explicit user direction)

Decision: Add a separate React, TypeScript, Vite, and Tailwind browser client for the existing local FastAPI
contracts. Keep it presentation-only: no fabricated research data, no direct database/model access, and no
new backend capability. Permit only an explicit comma-separated local `FRONTEND_ORIGINS` CORS allowlist, with
Vite loopback origins as the default; do not use wildcard origins or browser credentials.

Consequences: The frontend can call the existing RAG, bounded Agent, document-management, and indexed
page-context APIs in local development. It does not make unauthenticated upload/delete endpoints safe for
public exposure, and it must preserve the backend's caveat that structural citation validity is not semantic
entailment and page context is not an original PDF-page reconstruction.

## ADR-014 — 2026-11-06 — Bounded local research-agent orchestration
Status: Accepted (explicit user direction)

Decision: Add a request-scoped `BoundedResearchAgent` over the fixed Phase 4B `ResearchTools` registry. An
Ollama model selects one strictly validated JSON action per step or returns a final JSON answer/citation set;
the backend owns execution, limits, evidence collection, and citation validation. The offline Mock provider
retrieves evidence but intentionally returns no scholarly synthesis.

Consequences: The agent cannot execute model-generated code, SQL, shell, network, filesystem, or unregistered
tools. Defaults/hard ceilings are five tool calls, eight steps, fifteen evidence items, 20,000 tool-result
characters, and 180 seconds. Retrieved text is untrusted data. Citation validation is request-scoped and
structural only; semantic support still requires evaluation and human review.

## ADR-013 — 2026-11-06 — Deterministic read-only research-tool foundation
Status: Accepted (explicit user direction)

Decision: Add a small, route-independent `ResearchTools` Python interface backed by the existing SQLAlchemy
models and pinned local pgvector retrieval. Its operations are bounded paper search, paper listing/detail,
chunk paging, and physical-page indexed context. Reuse existing document endpoints rather than duplicate them;
only expose a read-only page-context HTTP adapter. Page context consists solely of persisted mapped chunks and
always states that it is not a reconstructed original PDF page.

Consequences: No autonomous orchestration, LLM tool calling, schema change, filesystem access, arbitrary SQL,
shell execution, network capability, corpus re-ingestion, or write operation is introduced. Tool source
identifiers are citation-compatible provenance, but structural provenance remains insufficient to prove a future
answer is semantically supported.

## ADR-012 — 2026-11-06 — Local transactional document-management API
Status: Accepted (explicit user direction)

Decision: Add local/private multipart PDF upload, indexed document inspection, chunk inspection, and document
deletion routes. Reuse existing SHA-256 ingestion and the pinned local embedding pipeline; stage uploads only in
an OS temporary file, then remove it. Reject an incomplete embedding run and roll back the entire insertion.
Reuse the existing schema; manually delete dependent embeddings, chunks, and sections before the paper row in
one transaction.

Consequences: The API stores corpus text/chunks/vectors but does not retain upload originals. Upload and delete
routes remain unauthenticated and must never be publicly exposed without ownership, rights, and authorisation
controls. A duplicate SHA-256 is idempotent and does not regenerate embeddings.

## ADR-011 — 2026-11-05 — Optional local Ollama grounded-generation provider
Status: Accepted (explicit user direction)

Decision: Retain the offline `mock` provider as the default and add an optional `ollama` provider selected by
`RAG_PROVIDER`. The selected model name, URL, and timeout come only from environment variables; no model name
or endpoint is embedded in the business logic. Loopback URLs are allowed by default. A non-loopback endpoint
must exactly match `OLLAMA_TRUSTED_BASE_URL`, explicitly acknowledging that selected evidence is transmitted to
that host. The provider requests strict JSON answer/citation output and passes every claimed citation through
the existing request-scoped/database structural validator. No schema change, cloud client, model download, or
remote fallback is introduced.

Consequences: A model's empty answer with no citations is an insufficient-evidence abstention. Timeout,
unavailable service, missing model, and malformed output are provider errors. Structural citation validation
prevents unselected or mismatched source identifiers but does not establish semantic entailment or eliminate
hallucination; evaluation and human review remain necessary.

## ADR-010 — 2026-11-05 — Local evidence transparency and Mock status semantics
Status: Accepted

Decision: `POST /api/v1/ask` returns `evidence_retrieved` and `answer: null` for the non-generative Mock
provider. It returns full persisted selected chunk text, source/page provenance, and pgvector similarity score
for local inspection. An explicit `debug_retrieval` flag returns ranked Top-K candidates and factual selection
reasons. Scores remain ranking signals, not answer confidence or semantic-support proof.

Consequences: Local reviewers can inspect the exact material presented to a future real provider and spot
threshold/budget exclusions. Full text and debug data must not be logged or exposed in a production deployment
without authorisation, rights review, and access controls. Exact duplicate removal remains implemented; a
near-duplicate heuristic is deferred until evaluation can show it will not suppress useful evidence.

## ADR-001 — 2026-11-02 — Local-first MVP
Status: Accepted (from user discussion)
Decision: Develop on own computer with Docker Compose; postpone lab/VPS/AWS hosting. Use Bedrock as remote model service if access is verified.
Reason: Reduce infrastructure complexity and cost while developing core Agent/RAG backend.

## ADR-002 — 2026-11-02 — Single agent and four tools
Status: Superseded by ADR-005
Decision: Strands single agent with `search_kb`, `get_kb_doc`, `search_tickets`, `create_ticket_draft`; no multi-agent or external ticket submission.

## ADR-003 — 2026-11-02 — Data and retrieval
Status: Superseded by ADR-005
Decision: 15 synthetic Markdown KB docs; 60 historical tickets; Titan V2 512-d embeddings for KB; PostgreSQL pgvector cosine search; historical ticket search starts with SQL keyword/full-text search.
Note: Ticket search implementation is a design choice; adjust only after evaluation.

## ADR-004 — 2026-11-02 — Citation and write safety
Status: Partially superseded by ADR-005 (citation provenance and untrusted-retrieval rules remain applicable; ticket-draft rules do not)
Decision: Validate citation provenance in server code; require explicit intent for ticket draft writes; retrieved text is untrusted.

## ADR-005 — 2026-11-02 — E-CARGO Knowledge Agent scope migration
Status: Accepted (explicit user direction)
Decision: Supersede the Enterprise IT Helpdesk MVP with **E-CARGO Knowledge Agent**, an academic RAG assistant for authorised E-CARGO and Role-Based Collaboration literature. Retain the local Python/FastAPI/Bedrock/Titan/PostgreSQL/pgvector stack and Phase 0 infrastructure. Replace the Helpdesk business model, four tools, ticket drafts, and historical ticket retrieval with a two-tool literature MVP: `search_papers` and `get_paper_section`.
Reason: The portfolio project is now intended to answer research questions from reliable E-CARGO literature rather than provide enterprise IT support.
Consequences: ADR-002, ADR-003, and ADR-004 remain historical records but their Helpdesk-specific tool, ticket, and citation-write provisions are superseded for new implementation. No GMRA solving, optimisation, experiments, arbitrary code execution, or automatic model generation is permitted in the MVP. Existing Phase 0 infrastructure is retained; no database data or Docker volume is deleted.

## ADR-006 — 2026-11-02 — Truth-preserving Phase 1 metadata and page mapping
Status: Accepted (implementation decision)
Decision: Import user-provided PDFs by SHA-256 with physical PDF page index/number tracking. Do not infer bibliographic metadata from filenames, PDF body text, or unreliable PDF metadata: title, authors, year, venue, and DOI may remain null; `rights_status` defaults to `unknown`. Chunking is deterministic, page-bounded, and word-count approximate (350 words with 50-word overlap), not exact tokenisation. `printed_page_label` remains null until a reliable extractor is chosen.
Reason: Preserve source truth and citation integrity while allowing authorised sources whose embedded metadata is incomplete.

## ADR-007 — 2026-11-02 — Model-scoped local embedding baseline
Status: Accepted (Phase 2A implementation decision)
Decision: Use `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` as a local, 384-dimensional semantic-retrieval baseline. Store vectors in a new `chunk_embeddings` table keyed by `(chunk_id, model_id)`, with a persisted dimension, pgvector dimension constraint, and a partial HNSW cosine index for the local model. Keep the existing nullable `paper_chunks.embedding vector(512)` column untouched for a future, separately approved Titan Text Embeddings V2 configuration.
Reason: A 384-dimensional vector cannot safely be written to, padded into, or compared with the 512-dimensional Titan contract. Model-scoped persistence supports side-by-side evaluation without dimensional mixing.
Consequences: Query and corpus vectors must use the same `model_id`; semantic scores are cosine-derived ranking signals, not answer probabilities. Existing vectors for the same `(chunk_id, model_id)` are skipped on repeat runs. The Sentence Transformers package was verified at version 6.2.0; the Hugging Face model revision is not yet pinned, so reproducibility requires pinning a revision before production evaluation.

## ADR-008 — 2026-11-02 — Revision-scoped local embeddings
Status: Accepted (Phase 2A provenance correction)
Decision: Pin the local model to Hugging Face commit `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, verified from the local cache ref and Hugging Face model metadata. Add `model_revision` to `chunk_embeddings` and identify an embedding by `(chunk_id, model_id, model_revision)`. Preserve the earlier 178 rows with `model_revision = unknown`; generate a distinct 178-row pinned set rather than relabelling or overwriting legacy data.
Reason: Earlier rows did not record the resolved commit at generation time, so their exact model provenance cannot be proved retrospectively.
Consequences: Query retrieval filters by both model ID and revision. Legacy and pinned vectors cannot mix. Titan's future 512-dimensional vectors remain a separate model family.

## ADR-009 — 2026-11-02 — Offline structural grounding before a real LLM
Status: Accepted (Phase 3A implementation decision)
Decision: Implement evidence selection, provider abstraction, RAG orchestration, and structural citation validation using an explicitly non-generative local Mock provider. Citation validation accepts a citation only when its document/chunk/page agrees with both the request-scoped evidence and PostgreSQL.
Reason: This proves local contracts and prevents citation provenance failures without AWS access, paid services, or transmitting research text to a third party.
Consequences: `POST /api/v1/ask` is not a claim of real LLM quality or semantic grounding. A real provider requires separate user approval, and claim-level evidence support still requires evaluation/human review.

## ADR-011 — 2026-12-09 — Final bibliography boundary for book-length PDFs
Status: Accepted

Decision: For book-length PDFs, classify only the final structurally supported References heading as the
document-wide bibliography boundary. Treat table-of-contents references as navigation and chapter-level
reference lists as main content. Apply the same classification when repairing already indexed sections.

Reason: The Zhu book's contents page listed “References 341”. The prior classifier accepted that row as a
boundary and labelled nearly the entire book as bibliography, excluding its content from ordinary retrieval.

Consequences: The classifier scans for structural support and selects the last valid heading. Tests cover the
contents-page false positive and chapter-level lists. Existing chunk identities and vectors are preserved when
possible; only page-boundary chunks may be split to retain accurate section membership and citations.
