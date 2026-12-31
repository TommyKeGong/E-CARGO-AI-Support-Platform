# Operator handoff: metadata-only Windows restart, later access upgrade, cloud migration

Status December 31. **No live cutover performed.** The actual invited pilot is
anchored at review/mcp-invited-access-20261230 commit e977bcd, the current review
adds candidate code only. Current pilot has historically 25 bibliographic
records, an empty release and two explicit invited identities. Recheck the
actual current configuration, invitations and certificate before rebooting
anything. Never register users, send links or add evidence grants implicitly.

## 1. Restore existing metadata pilot, not a separate demo

1. Keep Windows, Docker, Ollama/Qwen and the owner's RAG unchanged until the
   owner is available. MCP's retrieval-only worker has no model dependency;
   it cannot serve while its Windows origin/tunnel is down.
2. Retrieve the verified review source bundle from private Library. In an
   existing repository with the e977 ancestor, run `git bundle verify` and
   fetch its named review branch into a fresh, isolated worktree. Confirm the
   exact commit/hash against the handoff. GitHub pushes remain pending user
   credentials; never merge main or put actual private state in Git. The
   Linux runtime ZIP is not a Windows environment installer: use the existing
   tested CPython 3.12 Windows environment and its compatible lock.
3. On Windows, first use the actual recorded pilot StateDir and current pinned
   PythonExe/RepoRoot with `scripts/manage_invited_metadata_pilot.ps1 -Action Check`.
   It checks recorded process identity, live loopback worker, current TLS and
   expiry. It is explicitly metadata-only and refuses a nonempty release.
   An offline server is expected when the host is shut down. Never select an
   arbitrary similarly named process, copy credentials to logs, change
   automatic startup, or use old untrusted fake config paths.
4. Stage the new reviewed runtime independently. Run the disposable official
   SDK fixture checks before live use (metadata, exact public fixture,
   revoked identity, replay); do not use actual invitations as test subjects.
   Check the private config/certificate, precise resource/issuer/audience,
   catalog/release digests, empty release, scope count zero, and local DB
   integrity. A certificate that has expired requires a separately reviewed
   renewal. No queue setting change is required.
5. For an authorized runtime-only cutover, stop only the verified dedicated
   pilot with the existing manager. Verify old origin/tunnel stopped. Preserve
   the same current private DB/config and metadata-only release. Keep a local
   ACL-protected backup for incident recovery; it is not an active failover
   copy. Use the staged checkout with the same recorded state and pinned Python,
   then use the existing Start/Check sequence. Verify trusted external TLS,
   anonymous GET/POST 401, actual metadata 200 and correct issuer/registration/
   S256; no real recipient login unless separately requested. Install no new
   Cloudflare routes or permissions just to update worker code. If startup
   fails, stop that dedicated worker and restart the prior compatible code
   **against the same current DB**, not a stale backup. If new usage counters
   were enabled, do not roll back to a binary that silently omits them.
6. Optional queue is a distinct operator choice after staged acceptance: use
   `--enable-bounded-invited-queue` with dedicated serve. Default still uses
   immediate admission. The metadata-only Windows manager intentionally does
   not enable queue by default; no need to rewrite process management merely
   to start the existing pilot. Never blindly replay an ambiguous 503 after
   SDK tool-call HTTP200, or assume response commitment proves client receipt.

## 2. Add public evidence only following explicit rights and recipient approval

The D candidate is seven independently verified CC BY 4.0 works, 317 reviewed
short excerpts (not the full owner corpus, and missing core theory sources).
It can be staged without granting any evidence access. It is not an approved
grant to either actual invitee. Choose exact recipient/host scenario, edition,
citation/license and excerpt IDs explicitly. Current edge assertions verify
user identity but not external AI client identity, so never infer
host-exclusive transfer rights. If exact approval is supplied, use the
separate reviewed-release stage/plan/apply workflow with current state and
stopped origin. This changes authority and clears prior evidence scopes.
Reconfirm each recipient scope; do not restore expired/revoked invitations.
Metadata-only rollback preserves current counters/replay and clears body
scopes. The old manager's metadata-only safeguard is not to be bypassed for
new body content; use dedicated manual reviewed runtime operation instead.

## 3. Later relocate authority to an independent Linux origin

Fresh dedicated private state, low-memory exact CPython3.12 runtime, immutable
release and approved digest pins; private origin cert/CA with verified SAN,
same resource/issuer/audience/catalog/release authority if relocating rather
than rotating. Use the new offline Linux preflight and draft systemd unit,
under dedicated account; no Docker or local LLM needed.

The synthetic migration rehearsal (official SDK, actual TLS loopback) used
three *sequential* origins with different local addresses/certs and the same
content/authority. Old→target and target→fresh reverse used SQLite backup
API from the stopped source, preserving grants, subject, expiry, replay,
attempt/character budgets and optional usage counters. Result: 14 SDK calls,
4 exact public fetches, 4 raw 401s, 2 backups. Wrong authority rejected. Source
DB byte hashes remained unchanged. No owner files, real recipients, cloud
infrastructure, or external service were involved.

**Authority digest is not a distributed fencing token.** A valid stale DB
remains structurally acceptable. Before moving, stop supervising/auto-start
services and tunnel, check the actual endpoint and process identity, then
quiesce the source. Keep retired state's directory private and read-only as
appropriate. Place a local `retired-origin.json` marker in its config
directory only after confirming the old worker is stopped and the migration
plan is approved; allow no automatic removal. Any marker entry (including
malformed or dangling link) blocks new review's direct serve and Linux
preflight. Windows manager checks it on Start. Old code can ignore this marker,
and a second machine or removed marker can bypass it. It is merely a local
accidental-start guard, not distributed locking. Disable old runtime service
and ingress explicitly. Do not run two copies with the same authority.
For reverse migration, stop the active new origin, copy **current** authoritative
state to fresh verified location, then move routing; never restart old stale DB.
Copy only reviewed content and state approved for that relocation. Recheck
actual identity provider trust, cert issuance/renewal, backup encryption,
least-privilege access, data residency/operator access, costs and ingress route.
Cloudflare/AWS provisioning, public DNS cutover, SSM security and real external
host OAuth were not exercised and require separately reviewed live actions.
