# Disposable PostgreSQL/pgvector check

This is an **integration test**, not a retrieval-quality experiment. It uses eight invented passages and hand-set two- and three-dimensional vectors, not published papers or an encoder. Two local official MCP clients call the service over Streamable HTTP. Per-user identity in this test is fixed by the harness: protected-resource/token handling has a separate test in `backend/tests_mcp/test_protected.py`.

## Safety and dependencies

Run as an ordinary POSIX user. Use native PostgreSQL binaries with the matching pgvector extension installed; add the project's SQL extra (`backend/requirements-mcp-sql.txt`) and the psycopg 3 driver in a dedicated Python 3.12 environment. No Docker container, existing data directory, connection URL, token, public listener, cloud model, or Windows database is needed. The harness creates and stops its own private cluster inside the supplied scratch directory, binds PostgreSQL only to TCP loopback (no Unix or external listener), and uses a fresh temporary SCRAM credential. It checks the data directory and database owner before any DDL. Two HTTP listeners for the MCP integration bind only to 127.0.0.1 on operating-system-assigned ports. The harness does not expose an externally reachable service.

From the repository root, with the SQL-enabled virtual environment active:

```sh
PYTHONPATH=backend python evaluation/mcp_pgvector_smoke/run.py \
  --pg-bin /absolute/path/to/postgresql/bin \
  --scratch /absolute/short/private/work-dir \
  --receipt /absolute/path/to/mcp-pg-receipt.json
```

## What the test checks

- Create the actual SQLAlchemy academic corpus and grant/release schemas in the empty database.
- Pass the **entire** synthetic ID list to the SQL dense query. Before cosine ranking, exclude ungranted, unlicensed, stale document revisions, partial chunks, and embeddings with the wrong model revision or dimensionality. A denied vector is closer to the query than any result approved for the first reader.
- Retrieve exact expected candidate order separately for each reader, including zero results for a missing identity. Fetch the released portion of an otherwise hidden chunk, never its neighbor text.
- Return identical tool errors for a direct ungranted ID and a nonexistent ID. An unknown explicit DOI returns zero without invoking even the injected query-vector stub.
- Withdraw an active release: a subsequent search and fetch through the same client must no longer return it.
- Fulfill protocol requests without any generative model call. Fixture cosine ordering establishes SQL correctness, **not** that embeddings improve real scholarly retrieval. There is no public deployment.

## Verified environment and boundary

The isolated trial used source-built PostgreSQL 16.16 (official distribution SHA-256 `9d5cd8633043b75740d5d59749c6b7365e6aeb53c47098b1a5e80bb18f87881a`), pgvector 0.8.7 (upstream commit `f37c13f68b57d2c3472b2214fbcff699d6d34876`), psycopg 3.3.2, SQLAlchemy 2.1.10, pgvector-python 0.5.1, and MCP SDK 2.4.1. The official-client smoke made 8 tool calls and 3 query-vector stub calls. MCP's 14 existing tests also passed in the isolated environment. This does **not** certify the live v15 schema, vector index performance at scale, or real language-model behavior.
