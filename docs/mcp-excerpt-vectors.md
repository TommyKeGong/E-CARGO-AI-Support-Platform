# Local vectors for separately approved evidence excerpts

The full-chunk pgvector adapter must exclude a partial release: a vector computed from the whole chunk could encode its unapproved neighbor. The optional excerpt adapter instead verifies each allowed **exact substring**, then supplies only that text to a trusted local encoder. It never supplies the surrounding text, title, a PDF or a tool request to a remote provider.

For each reader, `mcp_excerpt_vectors` stores the immutable evidence ID, document ID/hash, edition, chunk and exact character range, SHA-256 of the approved UTF-8 passage, and the precise encoding model/revision/dimension. PostgreSQL rechecks that the requesting reader still has a current right to transfer the slice. All these bindings must match the current release and text **before** returning a cosine ranking. No vector is returned by a tool. There is no similarity threshold or claim of relevance in the absence of gold evidence.

The operator explicitly invokes `provision_excerpt_store` on a dedicated trusted schema. It creates the excerpt table and installs lifecycle triggers on the two new MCP approval tables, never on the existing Copilot corpus. A changed or removed grant purges the old reader/item cache entry. A changed or withdrawn release purges all corresponding reader entries. Bulk approval resets purge the entire excerpt cache. Regranting a revoked item requires re-indexing even if the passage bytes are identical. This intentionally duplicates vectors across readers; it is a small-scale design, not a claim of production storage efficiency.

Privilege separation matters. Use an owner-controlled schema with no untrusted writers. Only the release administrator may approve transfers or write vectors. Readers must never receive schema or write privileges. Administrators mutating approvals must be able to perform the trigger's deletion. Reader/search code does not provision or modify anything. Missing lifecycle controls fail closed; use the independently verified lexical adapter when this optional mode is not configured. With installed controls, an authorized passage without a current vector can still match BM25; a grant never authorizes a stale vector.

The injected encoder is a trusted local dependency, not a user-specified URL or model. `index_approved_excerpt` performs a final approval/hash check under shared row locks before running it. New and changed releases require fresh indexing. Caller-provided fixtures are not production policy. No backfill, migration, database writes, model download or external deployment occur on import.

Verify from the repo root with the same setup as the [native PostgreSQL check](../evaluation/mcp_pgvector_smoke/README.md):

```sh
PYTHONPATH=backend python evaluation/mcp_pgvector_smoke/excerpts.py \
  --pg-bin /absolute/path/to/postgresql/bin \
  --scratch /absolute/private/work-dir --receipt /absolute/path/to/excerpt-receipt.json
```

This tests native PostgreSQL with invented inputs and a vector stub, including a partial passage, two users, 4 SDK tool calls, stale bindings, revoke/regrant, and lexical fallback. It does not measure a semantic encoder, answer accuracy, or remote-service performance.
