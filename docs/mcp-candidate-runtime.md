# Independent protected MCP candidate (F1)

Status: executable loopback deployment candidate. This does **not** publish a new host, replace the existing website or modify any live database. A compatible AI client's OAuth flow with a real issuer remains unverified. The operator must separately approve, provision, index and license the corpus; local generation is not used.

**Installation paths:** an operator can run this from a reviewed source checkout as below, or install the [pinned standalone reader wheel](../packaging/mcp_server/README.md) from a separately reviewed wheelhouse and use `ecargo-evidence-server --config /private/candidate.json` from an empty working directory. The [later optional location-metadata snapshot](../packaging/mcp_server/M1.md) keeps the standard search/fetch result unchanged. These wheels were tested as native Linux loopback PostgreSQL deployments; the separately Windows-tested wheel is the local stdio reader, not this HTTP service. A reader wheel supplies neither approved documents nor an identity provider or public URL.

A separate [managed-introspection HTTPS loopback source entrypoint](mcp-managed-local-runtime.md) now combines the actual previously distinct recipient-bound SQL and verified local authority contracts. It has independent opt-in configuration and is not this JWT-registry launcher or the earlier installed wheel. The current release remains unqualified for real remote identities.

## Required environment

Choose a ranking profile. **BM25 only:** install `backend/requirements-mcp-lexical.txt`, set `retrieval_mode` to `"bm25"`, and omit `model_dir`, `model_id` and `model_revision`. No encoder weights, ONNX Runtime, tokenizer, vector creation or query embedding is used. A previously valid complete BM25 model profile is accepted for compatibility but not loaded. Database and source-permission preflights are unchanged. This is an operator choice, not a universal retrieval quality recommendation.

**Dense or hybrid:** install `backend/requirements-mcp-candidate.txt`. Use a dedicated Python 3.12 environment with the project's pinned MCP SQL dependencies, psycopg 3, and the verified local CPU profile:

```text
onnxruntime==1.24.2
tokenizers==0.22.2
numpy==2.2.6
```

Download only the approved model assets from the official Apache-2.0 source [pinned Hugging Face release](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42). In dense and hybrid modes the service independently checks fixed byte lengths and SHA-256 values for the official FP32 ONNX graph, tokenizer, pooling configuration and SentenceTransformers sequence configuration. It explicitly loads the model and runs a harmless local readiness check at startup, uses CPU only, a bounded single encoder session, 128-token truncation, masked mean and L2 normalization. The production PyTorch implementation is not assumed numerically equivalent. No asset downloads at startup, plugin path, model family selection or quantized fallback.

Only a local PostgreSQL 16+ reader is accepted, with preprovisioned corpus, release/grant tables, excerpt vector table and lifecycle triggers (see the isolated lifecycle provisions). The candidate does not run migrations, seed data or install extensions. The DSN must be supplied through `ECARGO_MCP_DATABASE_URL` in the private process environment; never in JSON, stdout or Git. Driver must be `postgresql+psycopg`, explicit 127.0.0.1 TCP, password, port and database; no connection string query overrides. An operator-created separate role must not own the database, application relations or schema; have administrator roles/membership, CREATE/TEMP or write grants. Grant SELECT on only `papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors` and USAGE on public schema. Startup and health recheck effective write/ownership privileges. Every connection uses a read-only transaction default with bounded connection, statement and lock timeouts. The application also applies current per-item ACL, licensing, exact version and excerpt hash/profile checks; role privilege is not a substitute for those checks.

## Operator configuration

The resource is an exact loopback audience, never a built-in authorization server. Example with fictional placeholders:

```json
{
  "issuer": "https://issuer.example.invalid",
  "resource": "http://127.0.0.1:8765/mcp",
  "public_keys": {"registered-kid": "issuer-public.pem"},
  "clients": ["registered-client"],
  "registry": "registry.json",
  "model_dir": "verified-model",
  "model_id": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2:onnx-fp32",
  "model_revision": "e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
  "db_role": "mcp_fixture_reader",
  "retrieval_mode": "hybrid"
}
```

Paths resolve relative to the config directory. Only operator-owned, regular configuration/registry/public-key files are supported (not group/world-writable on POSIX, no symlink); keep the directory and model assets protected against replacement. No private issuer signing key enters this process. The selected OAuth client, subject and token issuance must be separately approved and registered. The dynamic registry contains **identities and issuance IDs, never raw access tokens**:

```json
{
  "subjects": {"fictional-subject": "fictional-grant-principal"},
  "active_tokens": [
    {"subject": "fictional-subject", "client_id": "registered-client",
     "jti": "fictional-issuance-id", "expires_at": 0}
  ]
}
```

The placeholder timestamp 0 is deliberately invalid; the operator must write the actual positive Unix expiration timestamp corresponding to the separately issued test token. Duplicate keys/identities, wildcard mappings, unregistered clients and extra fields are refused. The signed token's issuer, audience, client, subject, scopes, signature and token expiration are independently verified by the protected resource factory. Each verification reloads one fresh registry snapshot and requires the matching issuance to have a future local expiration. Revoke a session by atomically removing its issuance row; revoke a subject by removing the mapping and its active rows. The next request is denied, even if the token is still signed and valid. Malformed/unreadable/missing state denies access. Key rotation requires replacing the operator config/key and restarting the candidate; no key-fetch URLs, remote issuer calls or token minting are built in. A request already underway may complete using its accepted snapshot.

## Run

In an authorized private test environment, supply the DSN in the process environment using the operator's chosen protected mechanism. Then run:

```sh
PYTHONPATH=backend python -m app.evidence.candidate_runtime --config /private/path/config.json
```

`build_candidate(config_path)` is the corresponding ASGI factory. The CLI only binds 127.0.0.1 at the explicit resource port, no proxy headers or request logging. `GET /healthz` returns only `{"status":"ready"}` or 503 `{"status":"unavailable"}` (no trailing configuration, model, identity or DB detail). Startup failures are generic and never launch the listener. Health does not imply evidence availability, final answer accuracy, authorization to a particular document, or production deployment. No raw corpus endpoint. The official SDK provides the protected /mcp endpoint and RFC9728 metadata. MCP clients use standard search/fetch only; unauthenticated requests cannot obtain evidence. Retrieval mode is an operator choice, not a user tool argument. Request-time errors are generic; do not expose exception messages or the DSN in logs. The deterministic local encoder does not generate answers or call upstream LLMs.

## Limitations
Restricted same-machine candidate only, not a multi-tenant hardened remote server. Requires complete owner-approved release data and curated eligible excerpt vectors. File registry is an interim local issuance/revocation mechanism, not a production OAuth issuer, OIDC session store, or distributed revocation service. A real authorized IdP, security review, protected network deployment, live clients, performance/load tests and per-organization authorization decisions are separate gates. No promise of semantic QA quality from smoke tests.

## Execution and rollback checklist

- Create a dedicated database/snapshot for the candidate; first independently check that its physical source versions, transfer permissions, principal grants and canonical citation addresses are intentional. Never point the standalone candidate at the live web database to try the smoke. Provision the required reader tables and lifecycle triggers offline using an owner role, then remove that role from the serving environment.
- In a fresh Python 3.12 environment, install `python -m pip install -r backend/requirements-mcp-candidate.txt`. PDF parsing and fixture construction are **test-only**; `pypdf==6.21.4` is needed to run the acceptance test, not the serving process.
- Keep all issuer private keys outside the candidate; its registry stores test/approved issuance IDs, not bearer values. Configure publisher attribution, stable item IDs, and restrictions for each item. A publisher PDF URL or DOI can change content under the same identifier; a page number describes the pinned edition, not a perpetual page promise. Surface the version and locator with excerpts.
- Run [the contact-free protected acceptance test](../evaluation/mcp_candidate_smoke/README.md); separately verify readiness, unsigned 401, correct discovery, and a real SDK read. Revoke one test grant and one token; check that access disappears. Corrupt registry state must turn readiness to 503 and fail closed, not give broad fallback access. Granting UPDATE on the reader must reject startup.
- To roll back, stop this independent process, withdraw its authorization registrations, and retain only snapshots/logs as allowed by the operator. The candidate does not create, upgrade, or write to the existing web database. A public launch requires a separate approval, TLS, real issuer/host validation, appropriate source rights and a capacity/revocation plan. Do not expose the loopback test issuer or weaken its checks.

For the difference between the publisher link and the protected exact-passage receipt see [Evidence receipts](mcp-evidence-receipt.md).
