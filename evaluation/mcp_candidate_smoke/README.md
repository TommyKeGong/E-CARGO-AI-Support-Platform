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

## F4: no-encoder BM25 and paired worker memory study (Linux)

The lexical-only acceptance uses the **same** E2 licensed evidence, protected CLI, database reader checks, source permissions, real MCP search/fetch, HTML receipt and revocation cases. It intentionally creates **zero** stored excerpt vectors and rejects supplied vector inputs. Its Python environment did not have ONNX Runtime, tokenizers or NumPy installed. It does still require a separately provisioned PostgreSQL/pgvector database and privileges; this change does not claim to reduce the PostgreSQL process's memory.

```sh
PYTHONPATH=backend python evaluation/mcp_candidate_smoke/run.py --mode bm25 \
  --fixture-dir "$F" --pg-bin "$PG_BIN" --scratch "$WORK" --out "$WORK/bm25.json"
# Optional historical comparator: checkout must be clean and exactly the prior G1 commit.
git worktree add --detach "$WORK/g1-reference" b75c83be5d567a6a48fbdb5259a479b6c3547f7c
PYTHONPATH=backend "$DENSE_PYTHON" evaluation/mcp_candidate_smoke/run.py --mode bm25 \
  --reference-checkout "$WORK/g1-reference" --model-dir "$MODEL_DIR" \
  --fixture-dir "$F" --pg-bin "$PG_BIN" --scratch "$WORK" --out "$WORK/bm25-before.json"
```

Three previous-BM25 / new-BM25 pairs used fresh database+worker processes, identical queries, zero vector rows in both, equivalent authorization and identical top fetched evidence. Median worker peak RSS fell **1,244.95 → 107.38 MiB**; median start to first polled readiness **5.618 → 2.088 s**. All previous workers mapped ONNX Runtime; none of the new BM25 workers did. Linux /proc VmHWM is the serving process only; it excludes DB, parent, filesystem cache and client's model. Three pairs at quiescent workload, no cache eviction or load/Windows benchmark: these numbers are not a production guarantee. [Raw measurements](f4-memory-measurements.json). A separate dense control still used the real 384D model and returned licensed evidence; its higher peak is not the basis of the paired claim. Retrieval quality was not measured by this performance experiment.
