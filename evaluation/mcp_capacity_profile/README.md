# Bounded protected CLI capacity regression (synthetic only)

This harness uses the existing private native PG fixture, creates a new corpus
of 2002 invented entries with separate grant counts, provisions the isolated
excerpt schema/lifecycle controls, sets up a restricted read-only role, and
launches the actual candidate module sequentially with three BM25 operator
configurations. Each launches on its own ephemeral loopback port, with the
short-lived signing key and credentials confined to the fixture. No CLI accepts
an external database URL or existing provider credentials.

Use the project's dedicated MCP SQL/lexical test Python environment and the
private native PostgreSQL/pgvector installation described in the earlier
[mcp_pgvector_smoke](../mcp_pgvector_smoke/README.md). No model dependency or
model asset is necessary. From the repository root:

```sh
PYTHONPATH=backend python evaluation/mcp_capacity_profile/run.py \
  --pg-bin /private/test/postgresql/bin \
  --scratch /private/test/scratch \
  --receipt evaluation/mcp_capacity_profile/observed.json
```

The fixture shuts down every subprocess and the PostgreSQL cluster and removes
temporary data after use, writing only a sanitized receipt. It compares actual
successful top-five search results to the same lexical ranker on the authorized
in-memory rows, checks overflow refusal without candidate-count disclosure,
exact-source and ID-scoped access, no cross-principal visibility and four
concurrently scheduled searches. It also revokes one grant in a live SDK
session and checks broad/DOI search, fetch, and the authorized HTML receipt;
the other active principal retains access to the same item. There were
95 authenticated MCP tool calls and four dedicated receipt HTTP checks.
The default remains 500. This is not a new
ranking algorithm, semantic answer test, or production recommendation.

### Fresh-install replay

The same 95 authenticated tool calls and four direct receipt checks were repeated
with a fresh CPython 3.12.16 Linux environment installed from official PyPI
(binary wheels) using only `backend/requirements-mcp-lexical.txt`. All 32 installed
packages passed dependency consistency checking. The environment contained no
torch, ONNX Runtime, numpy, tokenizers or OpenAI SDK. A per-process proxy override
in this synthetic loopback harness avoids both an inherited system proxy and
its optional SOCKS dependency. It does not change the operator's network settings.
This result is not a Windows install, live AI client or public deployment test.
