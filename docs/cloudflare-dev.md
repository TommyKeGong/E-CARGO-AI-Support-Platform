# Private Cloudflare Development Environment

## Current state

- Worker: `ecargo-rag-dev`
- Frontend hostname: `https://ecargoragdev.kegong.dev`
- API hostname reserved for the dedicated Tunnel: `https://ecargo-api-dev.kegong.dev`
- The Worker is deployed. `SITE_ACCESS_READY=false` remains in Wrangler configuration, but current Worker source does not consult it when serving static assets. Anonymous homepage requests currently redirect to the existing Cloudflare Access login; a current audit request returned HTTP 302.
- `workers.dev` and Worker preview/version URLs are disabled.
- The frontend Access application is already configured as `ecargoragdev` with One-time PIN, policy `ecargoragdevPOLICY`, three approved email addresses, and a one-month session. Do not recreate or change it as part of backend setup.
- Per the owner, the API Service Token `ecargo-rag-dev-worker`, backend Service Auth application/policy, dedicated Tunnel, protected hostname route, Access protection, and correct AUD are configured in Cloudflare. This task did not inspect or modify Dashboard resources. An anonymous backend request was independently verified to return HTTP 401.
- Local verification on 2026-12-02 found 25 documents, 1,012 chunks, and 1,012 model-scoped embeddings; pgvector is 0.8.7 and Alembic is at `0004_embedding_revision`. The current API and PostgreSQL containers are healthy; the API container reached the configured Ollama tags endpoint and found its configured model. No token value is recorded here. The dedicated Compose connector was running; its logs show successful registrations and transient remote QUIC stream closures followed by reconnections. The cause and impact of those warnings are not established.

## Architecture and boundaries

The React/Vite frontend is built to `frontend/dist` and served as Worker Static Assets. Cloudflare Access at the edge protects the hostname. Browser calls use same-origin `/api/...` URLs. `frontend/src/worker.ts` serves non-API requests through `ASSETS.fetch`; it does not read `SITE_ACCESS_READY`. For API requests it proxies only the explicit health, RAG, Agent, papers, and document route/method allowlist. It strips incoming cookies, authorization, origin, and Access headers and adds a dedicated Cloudflare Access Service Token only on the Worker-to-API request.
It enforces a 27 MiB request-body cap, a 130-second upstream timeout, `no-store` responses, and an approximate
90-requests-per-60-seconds rate limit per client IP and Cloudflare location. Cloudflare documents that Worker rate
limits are approximate and location-local; shared public IPs can group users together.

The separate `cloudflared-dev` Compose service connects only to the existing `api:8000` container over the default Compose network. The API listens on port 8000 and is published to the Windows host only on `127.0.0.1`; PostgreSQL is likewise published only on loopback. A one-off container on the Compose network reached `http://api:8000/health` with HTTP 200. PostgreSQL and pgvector stay local, and the existing local Ollama configuration and model are unchanged. No corpus, embeddings, database volume, or Personal RAG resource is migrated or reused. The Windows computer, Docker, network, PostgreSQL, API, and local Ollama must be available for RAG requests to work.

The API container has a Compose health check for `/health`. The Tunnel waits for the API to become healthy before starting. The API health endpoint is a liveness check; PostgreSQL readiness is checked separately by its own Compose health check.

## Cloudflare Dashboard status (owner-operated)

The owner reports that these Cloudflare resources are already configured. Do not recreate or modify them during local backend work:

- Frontend Access application: `ecargoragdev.kegong.dev`, One-time PIN, policy `ecargoragdevPOLICY`.
- Service Token: `ecargo-rag-dev-worker`.
- Backend Access application/policy: `ecargo-api-dev.kegong.dev`, `E-CARGO Backend Service Auth`, Service Auth restricted to the dedicated token; no public Allow or Bypass policy.
- Dedicated Tunnel: `ecargo-rag-dev-tunnel`; published route `ecargo-api-dev.kegong.dev` to `http://api:8000`; Protect with Access enabled with the correct AUD.
- Owner-reported anonymous response: HTTP 401. This local task independently observed the same status without credentials.

The rotated Tunnel token must be present in the ignored root `.env` as `CLOUDFLARE_TUNNEL_TOKEN`. Never display its value or replace other `.env` entries.

The Worker integration reads these secrets from `ecargo-rag-dev`:

- `ECARGO_API_ACCESS_CLIENT_ID`
- `ECARGO_API_ACCESS_CLIENT_SECRET`

It sends them only in `CF-Access-Client-Id` and `CF-Access-Client-Secret`. Worker Secrets are independent from regular Wrangler vars and are never supplied to the deployment command. The current Wrangler configuration and latest deployment record `API_ACCESS_READY=true`, following the authenticated health verification recorded in `PROJECT_STATE.md`. `SITE_ACCESS_READY=false` is retained but is not consulted by current Worker source; Cloudflare Access is the control that redirects unauthenticated users. The Worker still fails closed for non-health API paths if `API_ACCESS_READY` is not `true`.

Use `python scripts/test_cloudflare_access.py` from an interactive terminal for the credential test. It prompts for the Client ID and uses a hidden `getpass` prompt for the Client Secret; it does not store credentials and prints statuses only. It checks anonymous and deliberately invalid-token denial, then checks that valid Service Auth reaches FastAPI and returns HTTP 200 with a healthy payload. The PowerShell script is also present, but do not bypass a Windows execution-policy restriction to run it.

Cloudflare's official references:
[Self-hosted Access applications](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/choose-application-type/),
[Access policies](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/),
[Service Tokens](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/),
[Tunnel routing](https://developers.cloudflare.com/tunnel/concepts/routing/), and
[Worker rate limiting](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/).

## Local startup and validation

Run from the repository root in PowerShell. Start API and database without the Tunnel:

```powershell
docker compose up -d --build db api
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
```

The Tunnel token is present in the ignored root `.env`, and the protected route is configured. Start the existing connector with:

```powershell
docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml ps
docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml logs --tail 100 cloudflared-dev
```

The overlay intentionally fails Compose interpolation if `CLOUDFLARE_TUNNEL_TOKEN` is missing or empty. It does not contain a placeholder credential. Stop services without deleting persistent volumes:

```powershell
docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml down
```

Never add `-v`; PostgreSQL and model-cache volumes contain existing local data. The API listens on host loopback only at `127.0.0.1:8000`, and PostgreSQL on `127.0.0.1:5432`; neither is published on all interfaces.

The Windows PowerShell execution policy on the development machine is `Restricted`; all Group Policy scopes are `Undefined`. Do not change the policy to run the legacy `.ps1` checker. Use the Python standard-library checker instead. It sends the anonymous request first, then interactively prompts for the Service Token Client ID and a hidden Client Secret. It tests a deliberately altered secret before the valid credential, blocks redirects, and never prints response bodies or credentials. Neither credential is put in command history, `.env`, or a source file:

```powershell
python .\scripts\test_cloudflare_access.py
```

To check only unauthenticated blocking without prompting for credentials:

```powershell
python .\scripts\test_cloudflare_access.py --anonymous-only
```

## Worker integration contract

- Backend origin: `https://ecargo-api-dev.kegong.dev`.
- Secret variables: `ECARGO_API_ACCESS_CLIENT_ID` and `ECARGO_API_ACCESS_CLIENT_SECRET`.
- Service Auth headers added by the Worker: `CF-Access-Client-Id` and `CF-Access-Client-Secret`.
- `/api/health` maps to backend `/health`. The Worker also forwards the existing ask, Agent ask, papers, and document routes/methods declared in `frontend/src/worker.ts`.
- Request bodies are forwarded after an in-memory 27 MiB bound; the API upload limit is 25 MiB and accepts PDF uploads. The Worker uses a 130-second upstream timeout, does not forward browser cookies or authorization headers, and converts upstream 401/403/3xx/5xx responses to a generic 502 response.
- FastAPI has no second user-login system. It binds only to host loopback in Compose; the Tunnel must share the project Compose network and point to `api:8000`. Direct local administrative routes such as upload and delete remain unauthenticated on loopback and must not be exposed through any other route.
- Cloudflare Access protects the custom domain before requests reach the Worker. The Worker serves static assets while `SITE_ACCESS_READY=false`; API routes return a controlled HTTP 503 until `API_ACCESS_READY=true`. The API proxy still requires both Service Token secrets and injects the Access headers server-side. Do not enable API access until the Service Auth health test passes.
- `npm run deploy:cloudflare-dev` targets only `ecargo-rag-dev`, uses the existing custom-domain/static-assets config, and passes `--keep-vars` so unrelated Dashboard variables are preserved. Wrangler deployments preserve Worker Secrets; the deploy script does not upload or modify any secret.

## Verified local checks (2026-12-02)

- Docker Engine 29.9.2; base and combined Compose configurations validate. The existing API and PostgreSQL services are running; API is healthy and published only on `127.0.0.1:8000`, PostgreSQL only on `127.0.0.1:5432`.
- `GET /health` returned HTTP 200; OpenAPI exposes the health, ask, Agent ask, paper, and document routes.
- PostgreSQL was healthy; pgvector extension 0.8.7 was installed; Alembic reported `0004_embedding_revision (head)`.
- Read-only database counts: 25 documents, 1,012 chunks, and 1,012 embeddings. Ollama was reachable both from the host and API container; configured model `qwen3:4b` was available.
- A read-only probe from a second container on the Compose network reached `http://api:8000/health` with HTTP 200.
- The dedicated `cloudflared-dev` container started from `docker-compose.cloudflare-dev.yml`. Its logs registered four Tunnel connections and showed no DNS, network, connection-refused, authentication, or missing-token errors. The connector shares a Compose network with the API.
- The Python checker, using its explicit project User-Agent, returned HTTP 401 for anonymous access. A random invalid Service Token pair also returned HTTP 401. A valid Service Token request remains blocked because the Client ID/Secret are not available to the local process; the interactive Python test is ready.
- Two live Qwen RAG requests (including one after the API container restart) retrieved five candidates and selected three evidence records, then returned `insufficient_evidence`, zero accepted citations, and one invalid citation. A separate diagnostic run through the same retrieval, selection, Qwen provider, and database validator produced one candidate that passed validation. The invalid candidate fields are not returned by the API, so the precise mismatched ID/page is not observable from its response. This points to intermittent model citation output; the backend correctly rejects a mismatch. Structural validation does not establish semantic support.
- Backend tests ran in a disposable container with `RAG_PROVIDER=mock`: 56 passed. The API runtime image does not include pytest/httpx. Two tests that assumed an old two-document database were made corpus-size independent; test fixtures roll back their database writes.
- This local task did not modify Cloudflare resources, Worker Secrets, Worker configuration, frontend source, Personal RAG Tunnel, or production sites. `SITE_ACCESS_READY=false` remains unchanged. The public frontend was not deployed or activated.

### Frontend availability follow-up (2026-12-02)

- Root cause of the authenticated frontend HTTP 503: `worker.ts` checked `SITE_ACCESS_READY` before dispatching either API or asset requests. With the Dashboard value `false`, the Worker returned 503 before calling the static `ASSETS` binding.
- The Worker now serves static assets independently of that legacy variable. `API_ACCESS_READY=false` is a separate fail-closed gate for every supported `/api/` route. The API proxy still requires both Service Auth secrets and injects them only server-side. The frontend probes same-origin `/api/health` and displays a controlled unavailable banner when the API returns 503 or cannot be reached.
- `SITE_ACCESS_READY=false` remains in Wrangler configuration for Dashboard compatibility. `API_ACCESS_READY=false` was added. The existing custom domain, SPA asset directory, asset binding, and route remain configured. The deploy script adds `--keep-vars`; it does not supply or modify Worker Secrets.
- Local Cloudflare Worker preview returned HTTP 200 for `/`, the generated JavaScript, and CSS. `/api/health` returned HTTP 503 with the controlled service-unavailable response. Wrangler 4.170.0 dry-run packaged the worker and five static files successfully. Frontend build and lint passed.
- Before deployment, anonymous access to the existing custom domain returned HTTP 302, confirming the Access redirect. The Worker has not yet been deployed, so post-deploy authorized HTML/assets and browser navigation remain unverified.
- The API image was rebuilt with the citation update and is healthy; the database was not rebuilt or removed. The local `.env` file modification time still predates the Tunnel-token disclosure, so the cloudflared connector was not restarted and the Worker was not deployed. Rotate the dedicated development token, replace only that `.env` entry, then restart `cloudflared-dev` and verify the new connection before running `npm run deploy:cloudflare-dev`.
- Historical intermediate state: the API gate was closed pending Worker-to-FastAPI Service Auth verification. Later `PROJECT_STATE.md` entries record a successful authenticated health probe and the current Wrangler configuration uses `API_ACCESS_READY=true`. This dated entry is not the current deployment status. No Access app, allowlist, Tunnel route, Personal RAG resource, or production site was modified during this audit.

### Follow-up citation and authentication verification (2026-12-02)

- Effective PowerShell policy is `Restricted`; MachinePolicy, UserPolicy, Process, CurrentUser, and LocalMachine are all `Undefined`, so no Group Policy scope is imposing it. No execution policy was changed. Neither Service Token credential is present in the local process environment or root `.env`.
- A fresh internal Qwen run for “What is the E-CARGO model?” retrieved five candidates (similarities 0.482–0.576), selected three, included their provenance in the old prompt, and generated one citation for a chunk outside the selected set. The validator rejected it (`accepted=0`, `rejected=1`). This is a model identifier-generation failure, not retrieval failure, parser failure, or database validation failure.
- A fresh sample-size run selected two records, but Qwen returned an empty citation set and abstained. For “Clinical trial participant count”, all five retrieved records scored below the 0.45 evidence threshold and had no query-term matches. The corpus has sparse direct sample-size phrasing; the live request does not establish that it contains enough source evidence to answer a particular trial-count question.
- Changed the ordinary Ollama RAG citation contract to return a request-local evidence reference, constrained with Ollama's JSON Schema `format`. The server maps that reference to the selected persisted evidence record and still runs the existing database/request-scope citation validator. No citation validation rule or threshold was weakened.
- With the updated source in a disposable container, a real Qwen request for “What is the E-CARGO model?” took 81.7 seconds, retrieved five, selected three, and returned one structurally valid citation with zero invalid citations. A clinical sample-size request took 21.69 seconds, retrieved five and selected two, then correctly returned `insufficient_evidence` with zero citations; “Clinical trial participant count” selected no evidence and did not call Qwen. Structural citation validity was verified; semantic claim support still needs human review.
- `pytest tests -q` passed 61 tests and Ruff passed for backend code/tests plus the Python Access checker. Source code was tested from a one-off container; the running API image was not rebuilt, and no Cloudflare Worker was deployed.
- `frontend/wrangler.dev.jsonc` still sets `API_ORIGIN=https://ecargo-api-dev.kegong.dev` and `SITE_ACCESS_READY=false`. Worker secret names remain documented as `ECARGO_API_ACCESS_CLIENT_ID` and `ECARGO_API_ACCESS_CLIENT_SECRET`. No deploy or Cloudflare Dashboard change was made.
