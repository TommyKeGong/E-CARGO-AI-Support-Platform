# Portable Linux no-Docker invited MCP origin — future AWS plan (not deployed)

This handoff creates no cloud resources and authorizes no paid action. It
does not operate the existing Windows site, Cloudflare tunnel, actual
invitations, private owner corpus, or data migration. Current development
uses public reviewed D 317 excerpts; historical 25 bibliography entries
and actual live coverage remain separate.

## Proposed architecture and separation

For a first approved cloud pilot, one low-resource **x86_64 Linux EC2**
instance with CPython 3.12 and a single dedicated MCP process is a natural
fit. The validated offline runtime is Linux x86_64 with exact runtime
wheel hashes. Do not choose an untested ARM wheel set solely on price.
Do not provision GPU, Qwen, Docker, LLM inference, managed vector DB or
a second public web frontend merely to serve retrieval. The user's own AI
host calls search/fetch and generates; the MCP origin does not receive
their model API key. Existing ten synthetic local SDK clients showed
bounded queue completion with process peak around 91 MiB, including
test clients; this is not an instance memory sizing guarantee. Reserve
room for Linux, TLS, Cloudflare agent, maintenance, and actual demand,
measure on the approved instance before resource/replica expansion.

Responsibilities are distinct:
- **User's authorized AI host/account:** conversation, search queries, reading
  explicitly scoped passages, appropriate citation/checking and generation.
- **Identity issuer:** exact configured Cloudflare Access issuer and audience,
  authentication and token verification at resource; host entitlement and
  issuer compatibility remain separate real gates.
- **Public ingress/Tunnel:** separate cloudflared process/account, preserve
  canonical Host and verified TLS origin CA/name, only approved hostname route.
  Do not bypass certificate verification (no noTLSVerify);
  use docs below for actual hostname/name/CA settings. The MCP process binds
  only 127.0.0.1 with its own TLS private key and validates canonical host.
- **MCP origin service account:** unprivileged dedicated Linux account,
  no AWS administrative role or model secret; runtime read-only
  installation, write only private invitation-state directory.
- **Operator / actual rights holder:** review exact editions, permissions,
  per-invitation identity/expiry and explicit scope; no implication that
  authentication, catalog listing or an OA article grants every user text.
  Public metadata-only release has zero body items and zero body scope.
  Evidence release is a separate explicitly reviewed pack; users may have
  zero/exactly authorized scopes. Application state budgets and replay
  are durable single-origin state. Do not horizontally replicate the
  SQLite file or duplicate the invitation authority; per-process queue
  limit would multiply. A future multi-node design needs centralized
  authorization, budgets and capacity coordination.

Create a dedicated VPC security group with no public inbound application
port or SSH. Session Manager is an administratively controlled option,
not a public MCP path; requires separately approved IAM/agent/network
setup. Configure only necessary outbound dependencies for the tunnel,
Access JWKS and management, not an unrestricted application proxy.
AWS EBS encrypted persistent state/backups are recommended; keep state
and identity data handling explicit. A public source pack is not an
authorization to move the owner's private collection or original invitation
DB to cloud. AWS resources, snapshots, IPs, logs, NAT/endpoints can cost
money; no price/free-tier assumption and no deployment approval here.

## Private operator deployment sequence (draft)

1. Select and approve a Linux x86_64 CPython3.12 runtime. Verify archive
   member hashes against MANIFEST; install exact offline --require-hashes
   runtime lock in a dedicated venv. Run pip check and local synthetic
   capacity/control harness. Never install old vulnerable PDF parser in
   the runtime; source review has a separate patched parser environment.
2. Keep code/venv in immutable /opt/ecargo-mcp or equivalent; use a
   dedicated service account (e.g. ecargo-mcp, no interactive shell) and
   owner-private /var/lib/ecargo-mcp-invited state directory (0700),
   owner files 0600. Keep the existing exact config.json separately
   reviewed with current authority; runtime-lock.txt copied with verified
   lock hash and private ACL. Use validated TLS leaf/key and origin-ca.pem
   trust, separate cloudflared account's CA *certificate* copy if needed.
   Never share leaf private key, invitation DB, credentials, or evidence
   pack with cloudflared. No credentials in systemd unit or Git.
3. A fresh cloud candidate can start metadata-only with zero new body
   grants or a separately approved reviewed public pack. If migrating
   the same actual invitation authority, obtain explicit data-transfer
   approval, quiesce old origin, preserve consistent SQLite database plus
   exact authority and counter/expiry/revoke/replay history, and ensure only
   one origin becomes live. Never silently reset allowances or create
   duplicate live authorities. Do not copy owner PDFs or personal data by default.
4. Run read-only preflight with **actual** approved hashes, not placeholders.
   It checks offline runtime versions, exact immutable config/catalog/release,
   distinct resource/issuer, private DAC, metadata-only vs evidence mode,
   SQLite integrity/authority and aggregate scope state, TLS key/chain/SAN/
   expiry, stopped loopback slot. It sends no network request and does
   not establish remote DNS/issuer or actual host eligibility.

```
PYTHONPATH=backend python -B -m app.evidence.invited_linux_preflight \
  --config PRIVATE/config.json --config-sha256 CONFIG_SHA \
  --release-sha256 RELEASE_SHA --catalog-sha256 CATALOG_SHA \
  --runtime-lock PRIVATE/runtime-lock.txt --runtime-lock-sha256 LOCK_SHA \
  --origin-ca PRIVATE/origin-ca.pem --origin-ca-sha256 CA_SHA \
  --origin-tls-name 127.0.0.1 --content-profile metadata-only
```

The example TLS name is suitable only when the leaf SAN matches loopback
IP and the actual approved proxy configuration. For a dedicated DNS SAN,
use that exact name instead. Current preflight supports directly signed
single private-root CA and explicit exact leaf SAN; complex chains remain
an additional deployment review. Digest/expiry mismatch fails closed.

5. Render an operator-reviewed .service draft with
   scripts/render_invited_linux_unit.py. It embeds exact non-secret
   configuration/release/catalog/lock/CA SHA and runs only the offline
   preflight as ExecStartPre. The draft default uses immediate Admission
   cap2; optional --enable-bounded-queue changes only the service command.
   It never installs or starts itself. Linux systemd static verification
   is not proof that every sandbox directive is enforced by every kernel.

```
python -B scripts/render_invited_linux_unit.py \
  --install-root /opt/ecargo-mcp/current --venv /opt/ecargo-mcp/venv \
  --state-dir /var/lib/ecargo-mcp-invited --run-user ecargo-mcp \
  --config-sha256 CONFIG_SHA --release-sha256 RELEASE_SHA \
  --catalog-sha256 CATALOG_SHA --runtime-lock-sha256 LOCK_SHA \
  --origin-ca-sha256 CA_SHA --origin-tls-name 127.0.0.1 \
  --content-profile metadata-only --out /PRIVATE/ecargo-mcp-invited.service
systemd-analyze verify --man=no /PRIVATE/ecargo-mcp-invited.service
```

The code does **not** supply a systemctl activation command or AWS
provisioning command; actual installation is a later approval decision.
If using queue candidate, explicit local approval and re-render. If
rotating release/authority, stop only dedicated origin, use prior
reviewed rotation tool, re-render/reverify exact unit and preserve durable
invitation state. Rollback queue option uses same state and no queue flag.
Do not restore stale invitation DB; do not regrant automatically.

6. After an explicitly approved live deployment, separately verify public
   origin/issuer TLS and DNS, anonymous body rejected, public OAuth metadata,
   actual invited user's sign-in and real host SDK search/fetch within
   approved source scope, wrong-account denial, revoke and budget behavior.
   Public connection/QR can be tested only then. No cloud sign-in claims
   prior to this gate.

## Official technical references
- AWS Session Manager, no inbound administrative SSH requirement:
  https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html
- Dedicated VPC security groups:
  https://docs.aws.amazon.com/vpc/latest/userguide/creating-security-groups.html
- EBS encryption/volume and snapshot protection:
  https://docs.aws.amazon.com/kms/latest/developerguide/services-ebs.html
- Cloudflare Tunnel verified origin parameters:
  https://developers.cloudflare.com/tunnel/reference/origin-parameters/
- systemd execution hardening / read-write path:
  https://www.freedesktop.org/software/systemd/man/latest/systemd.exec

These are planning references, not live applied infrastructure.
