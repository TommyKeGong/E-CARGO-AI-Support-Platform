# Local MCP evidence preview

This branch contains a working **local, synthetic-data prototype**, separate from the website.
It is a developer entry point, not a public connector. No account, model key, Qwen, Docker,
published book, private corpus or model download is needed.

## Try it locally

From the repository root, create a fresh Python 3.12 virtual environment and activate it:

```sh
python -m venv .venv
# POSIX: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-mcp-local.txt
cd backend
python -m app.evidence.local_preview --port 8765
```

In a local MCP client that supports Streamable HTTP, connect to
`http://127.0.0.1:8765/mcp`. Run `search({"query":"amber"})`, then `fetch({"id":"<returned id>"})`.
The local sample link opens the same evidence text. Stop the preview with Ctrl+C. Its URL
is intentionally **not** a connector for a remote ChatGPT or Claude host.

Run the automated acceptance (from `backend/`, server need not already be running):

```sh
python -m unittest discover -s tests_mcp -p test_wire.py -v
# The full suite includes the optional SQL bridge (no running DB required):
python -m pip install -r requirements-mcp-sql.txt
python -m unittest discover -s tests_mcp -v
```

Set `ECARGO_MCP_SYNTHETIC_TRACE` to a writable JSON file path to capture the synthetic
wire-test receipts. The trace records tool names, success/error flags and counts, not prompts
or excerpts. A fresh ephemeral port is allocated and closed within the test.

## What the implementation does

- `app/evidence/service.py`: protocol-neutral finite-item repository and deterministic
  lexical BM25 scorer. The optional injected local ranker receives only visible records;
  ranks are fused by reciprocal rank. The preview does **not** install/load a semantic encoder.
  An explicit source identifier constrains results to eligible items. Maximum five results
  and 3,600 characters per pre-approved, indivisible evidence passage; no unrestricted PDFs.
- Each call obtains a fresh caller- and rights-scoped read view; even the vocabulary and
  collection statistics exclude other callers' material. Search and fetch share a versioned
  content identity. A later edition produces a different ID. Unknown and unauthorized fetch
  responses are indistinguishable in the tested result/error fields. No response cache.
- `app/evidence/mcp_adapter.py`: official Python SDK `mcp==2.4.1`, two read-only tools,
  structured and matching JSON-text responses, capped inputs and four retrieval workers.
  The adapter has no generation/sampling dependency.
- `app/evidence/local_preview.py`: managed ASGI lifespan, stateless Streamable HTTP and
  reachable local citation URLs. It binds only to IPv4 loopback and restricts peer, Host
  and Origin. Three invented passages are bundled; one is intentionally withheld. Its
  single fixture reader is **not authentication for remote deployment**.

## Optional SQL bridge

The separate `app/evidence/sql_repository.py` adapter reuses the existing exported schema
names for papers, chunks and model-versioned embeddings. Two **new** owner-reviewed manifest
tables (`mcp_evidence_releases` and `mcp_evidence_grants`) are needed. No migration or live
schema change is performed. SQL joins filter by caller, explicit external-transfer approval,
document hash, chunk membership and fixed character range **before** returning any text.
A fresh fetch projects only the approved characters, checks bibliographic metadata and
rechecks the evidence identity. Both positive attribution and a license URL are mandatory.
Reviewers establish rights; software cannot infer a source's license.

Bounded preview BM25 uses scores calculated only over scoped reviewed passages, not the whole
knowledge base. The optional PostgreSQL cosine-ranking query intersects those IDs with model
ID, revision, dimension and a fully released chunk. A vector made from a wider, partially
restricted chunk is not used. SQLite was actually tested, including two reader identities,
scope removal/content changes and a real MCP HTTP call sequence; pgvector SQL was **compiled
only**. No configured production database, model service or encoder was accessed.

`ECARGO_MCP_SQL_TRACE` optionally writes the five-call SQL + network receipt to disk.
This initial SQL adapter rejects scopes exceeding its candidate bound rather than silently
sampling a biased subset. A scalable scope-partitioned ranker is future work.

## What remains

The website and v15 deployment stay unchanged. The remote source checkpoint did not include
all v15 hybrid retrieval paths. The runtime's missing-evidence helper can call a generator,
and its generic dense fallback has no caller filter. This preview intentionally imports neither.
End-to-end PostgreSQL/pgvector selection in the running v15 stack, licensed-corpus integration, retrieval-quality
evaluation, remote identity and source rights enforcement, real AI-host compatibility and public
deployment are **not** demonstrated by these fixture tests. Do not mount this preview on a
public service. See [the roadmap](mcp-roadmap.md) before integration.
