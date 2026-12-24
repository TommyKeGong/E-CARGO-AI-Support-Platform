# Executable candidate acceptance (no production change)

This Linux integration test launches the **real candidate CLI in a child process** using a new, isolated native PG/pgvector instance, two exact-edition CC BY article fixtures, real local ONNX embeddings and a test issuer. It accepts neither an existing database URL nor a real token. Its short-lived signing key remains in the parent test process; the candidate gets a public verification key, an explicit read-only role, a bounded issuer/client activity registry, and a dedicated loopback port. The ephemeral database contains approved excerpts only; this is not a production multi-tenant corpus migration.

Follow the installation and retrieval fixture preparation steps in [the candidate runbook](../../docs/mcp-candidate-runtime.md) and [the E2 comparison](../mcp_licensed_retrieval/README.md). Start from repo root, with backend requirements, pypdf 6.21.4, verified local encoder assets, native PostgreSQL+pgvector, and a fresh ordinary-user POSIX scratch directory. Prepare the frozen E2 inputs and vectors using the checked-in encoder (the receipt must bind both files by SHA-256).

```sh
PYTHONPATH=backend python evaluation/mcp_candidate_smoke/run.py \
  --fixture-dir "$F" --inputs "$WORK/inputs.json" --vectors "$WORK/vectors.json" \
  --encoder-receipt "$WORK/encoder.json" --model-dir "$MODEL_DIR" \
  --pg-bin "$PG_BIN" --scratch "$WORK" --out "$WORK/candidate-receipt.json"
```

## What was exercised

1. Start the executable; readiness returns only status. Anonymous MCP requests get 401 + discoverable protected-resource metadata with the exact resource URI and no login redirect. Expired test tokens are denied.
2. The official SDK discovers only **search** and **fetch**. A fresh unseen question in **dense-only mode** is embedded by the running server; there is no string→query-vector cache and no lexical fallback. The first reader can see the authorized 35-page scheduling paper, while the other can see only one approved excerpt from the 16-page training paper.
3. Fetch returns the exact licensed passage and publisher DOI/edition/page metadata. This checks link construction for the pinned local file, **not** perpetual availability/revision of a publisher URL; a separate 34-page AGRA PDF variant exists under the same DOI. No protected original PDF is served and no external AI host consumes any text.
4. Actual missing and ungranted IDs return indistinguishable errors. Removing the second reader's grant denies a subsequent fetch in the same active session; removing the first token's registry issuance denies its next request. Application output is checked for the temporary tokens, issuance IDs, and DSN, then child and database are stopped.
5. Results: [observed.json](observed.json). This is a private resource-server and evidence test, not hosted AI-client OAuth registration, end-to-end scholarly answer accuracy or a public URL.

A second fresh run also compared the complete scheduling response with the pinned expected document, verified that a malformed registry returns 503 and recovers after replacement, and confirmed that giving the test DB reader UPDATE causes startup to be rejected. No production-role permission was changed.
