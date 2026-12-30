# Invite-only E-CARGO remote MCP candidate

Status (2026-12-30): separate, locally verified review profile. **No live
invitation, Cloudflare policy, host entitlement, DNS or site was changed.**
Prior owner-only deployment and 26-document private index remain separate.

## Architecture and activation

- New dedicated HTTPS hostname/path, Cloudflare Access application with Managed
  OAuth and exact invited-account allow rules; no bypass/service token/shared
  credential. Isolate tunnel/origin, preserve public Host and validate origin
  TLS with an independently managed certificate/CA. Bind origin only to
  127.0.0.1. No Qwen, Docker, LLM API key, or cloud corpus upload is needed.
- The edge validates the user's OAuth access token and forwards a signed app
  assertion. The origin validates issuer, exact app audience, key, time,
  verified email and pinned subject. No special client header is required.
  **This assertion authenticates the account, not a proven AI client ID.**
  Therefore only independently reviewed redistributable material belongs in
  this profile. It must never mount the owner's private document index.
  Providers will receive qualifying excerpts in their own host context.
- Invitation begins metadata-only. An operator approves exact email, reference
  and expiry (maximum 7 days). First authenticated request binds the verified
  subject to the invitation. It cannot be reassigned by a different subject.
  Only then can an operator attach exact independently reviewed excerpt IDs
  to that subject; grants and budgets are per invitation and persisted.
- Read-only tools: search/fetch and public DOI discovery/description. Search
  runs BM25 on that user's released evidence only. Fetch requires prior search
  and current grant; repeated fetch is refused. Search 30, fetch attempts 12,
  transfer characters 6,240, metadata calls 100 per invitation; reconnect
  and process restart do not reset these counts. Revocation is checked on
  every request and blocks future access, not copies previously returned.
  The first pilot deliberately has no automatic renewal or grant resets.
- Distinct SQLite invitation store, bounded release manifest (500 excerpts,
  each <=520 characters with DOI, physical page, source edition, locator,
  URL, attribution and review record, explicit transfer approval). Allowed
  license class is CC BY 4.0 / CC0; the operator must independently verify
  exact source/edition/permission, not merely trust a label. An empty release
  with a review reference is the initial metadata-only configuration.

## Operator runbook

Use the existing pinned Python environment, set PYTHONPATH to backend, and
create a **new** private ACL-protected directory with config, separate
public catalog, empty or reviewed release pack, and private TLS material.
Never reuse the owner runtime folder. The config requires exact profile
invited-cloudflare-mcp-v1, resource (HTTPS /mcp), issuer (exact Access team
domain), audience (64 hex), listen_port, catalog/catalog_sha256,
release/release_sha256, database, server_certificate, server_private_key
(all file fields are distinct simple file names in that directory). See
`scripts/test_invited_cf_access.py` for a reproducible generated example;
do not substitute real emails or source files into the test.

All commands below use the prefix:
`python -m app.evidence.invited_cf_access --config <absolute-config> --enable-invited-origin`

1. `init` creates a new database, refuses overwrite.
2. `invite --email <exact-email> --approval <review-reference> --hours 24 --confirm "APPROVE INVITATION"`
   creates metadata-only access for that recipient. Also require the same
   exact email in the independent Access allow policy. Do not send a
   connection link until the owner directs it.
3. `serve` starts the independent origin; verify anonymous requests are
   rejected by edge and valid OAuth for intended user can discover only
   metadata. The recipient must complete their own sign-in.
4. `status --email <exact-email>` shows the verified subject and counts
   locally. Only after exact excerpt rights and user scope are approved:
   `scope --email <email> --subject <verified-subject> --review <review> --evidence-id <ev1_...> --confirm "APPROVE EXCERPT SCOPE"`.
   Repeat --evidence-id for more entries; omit them to withdraw all.
5. `revoke --email <email> --confirm "REVOKE INVITATION"` disables the
   invitation; verify existing client rejected, remove corresponding
   Cloudflare allow rule and revoke edge session. No deleting the DB to
   reset the budget. Shutdown the separate origin/tunnel if needed.

This candidate is not a complete 24/7 production deployment. Before opening
the pilot confirm invitee identity, approved scope/onward transfer, chosen
host, no incremental cost, real independent domain/tunnel and TLS lifecycle.
Run real anonymous rejection and first invitee OAuth + metadata test, then
real reviewed-excerpt test and revocation if permitted. Existing evidence
index may remain on Windows; AWS migration is separate.

## User onboarding and QR

`scripts/render_invited_guide.py` generates a static guide and standard QR
locally; no network request or connector registration. Optional QR renderer
dependency is Segno 1.6.6, pure Python/no deps, official PyPI wheel
segno-1.6.6-py3-none-any.whl SHA256
28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7.
The QR contains only a stable public guide URL, no invitation token or API
key. No universal scan-to-install deep link is assumed.

- Codex: Streamable HTTP endpoint via CLI `codex mcp add ... --url`
  and OAuth login. Existing owner path is verified; this invitee path
  needs an actual separate user test.
- Claude: custom remote MCP can be configured on supported plans; DCR, CIMD,
  or preconfigured OAuth options depend on the server and account. Use the
  public HTTPS port 443 and exact approved identity. Not tested live.
- ChatGPT web: custom MCP server connections/full support are documented
  for Business/Enterprise/Edu and workspace roles. Personal access remains
  unverified; do not promise that any Plus user can connect. Not tested live.

Official references (checked 2026-12-30):
- https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/managed-oauth/
- https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/
- https://developers.openai.com/learn/docs-mcp
- https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt
- https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp
- https://pypi.org/project/segno/1.6.6/

## Acceptance receipt

Actual Windows Python 3.12 / official MCP SDK, real isolated HTTPS listener
restarted between two independent recipient sessions, test signing keys
represent Cloudflare, generated evidence only. 39 official SDK tool-call
attempts, 9 raw auth HTTP 401 denials, 9 operator CLI subprocesses.
Confirmed separate recipient scope, first-login subject binding, metadata-only
before review, wrong subject and unknown release rejected, exact results
and fetch content, persistent per-invite budget, replay and scope withdrawal
after discovery, and same-session revocation. No actual Cloudflare call,
external transfer, real paper, public listener, or model invocation.


## Live metadata-only pilot qualification (2026-12-30)

A separate real Cloudflare Access application and outbound tunnel were created
with two explicitly approved, exact email allow rules (no shared service
credential, no public path bypass, no owner-private index). 25 public
bibliographic records were independently refreshed from Crossref using the
existing public DOI planning list. The excerpt manifest is empty. There are
two active, not-yet-enrolled invitees and zero excerpt grants. No identities,
credentials, repository inventory, original documents, or deployment config
are in the source branch.

`prepare_invited_metadata_pilot.py` reproducibly prepares only this narrow
metadata profile: direct public Crossref DOI requests, strict field projection,
empty release, hash-pinned connection guide, and 8-day private CA/signed
origin certificate. It never creates recipients or a Cloudflare route.

Two exact static routes (/connect and /Connect-QR.svg) go through the same
canonical TLS guard, signed user assertion and current invitation check.
No public bypass is needed. The guide QR is not a credential. The real
origin certificate is validated using the pinned private CA and exact SNI.
The independent tunnel validates the exact app audience too.

Updated Windows local TLS/SDK fixture: 39 tool-call attempts, 13 anonymous or
wrong-identity 401 controls, 9 actual operator subprocesses, protected guide
and QR exact bytes, wrong method refusal; isolation/withdrawal/replay and
restart budget tests still passed. Actual loopback origin (empty release)
verified TLS hostname and four anonymous denials. Actual external edge:
trusted TLS 1.3 and DNS, MCP GET/POST 401, guide redirects to login, QR 401;
public resource metadata and authorization server metadata 200, exact
resource and issuer, authorization code/S256/DCR/refresh advertised.
No real external recipient has completed login yet; therefore authenticated
remote guide and actual tool responses for either invitee are NOT_RUN.
The same issuer did **not** advertise RFC 9207 authorization-response issuer
identification; the generic stable ChatGPT redirect was included only as
an exact documented callback, but ChatGPT may require the connection-
specific redirect URI. Ask for exact connection URI when a real eligible
workspace connects; never wildcard the domain or claim the host is tested.
Claude documented callback and local Codex redirects are configured, not
live authenticated tests. No actual source text has left the device.

`manage_invited_metadata_pilot.ps1` is a manual Check/Start/Stop tool for
the separately recorded process identities and actual listening worker;
never creates other invitations, refuses automatic start if no active
invite or if the release is no longer empty, does not change auto-start.
Pilot operates only while the Windows machine stays online, and before
invitation/certificate expiry. No AWS purchase, extra paid plan or existing
website change was made.
