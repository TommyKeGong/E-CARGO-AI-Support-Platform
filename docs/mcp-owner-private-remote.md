# E-CARGO private owner remote MCP deployment review

## Actual implementation and scope

The 26-document owner index (714 physical pages, 1,650 reviewed normalized
spans) stays on the originating computer; it contains no general external
grant. The owner-authorized local Codex trial remains unchanged. This separate
Linux profile permits one operator-reviewed owner answer lease through the
same canonical HTTPS and OAuth introspection contract as the existing
protected remote pilot, without requiring PostgreSQL, pgvector, PDF parsing,
embeddings, Qwen, or Docker. The initial small-corpus architecture reads a
digest-pinned SQLite snapshot read-only. It does not expose the snapshot or
entire PDFs, an article export route, or a model API.

- Public bibliographic discovery and description are distinct metadata-only
  tools. All 26 public work identities can be found without conveying
  permission to read article bodies.
- An explicitly reviewed recipient is bound to the canonical resource/issuer,
  introspection endpoint, exact registered receiving client and authenticated
  subject, distinct verifier client and lease receipt filename. A previously
  approved local STDIO grant cannot act as a remote grant.
- One lease expires in at most 240 seconds: six searches, four distinct
  searched-ID fetches, 520 characters per contiguous excerpt, at most 2,080
  characters total, ten content-tool requests. The same counters apply across
  independent HTTP MCP clients and sessions. Exact source edition, page,
  locator, slice and hash are revalidated on fetch. An operator can revoke
  the exact grant atomically, even while a lease is active.
- Starting the runtime atomically reserves an exclusive consumption marker
  and receipt, with fsync for the POSIX marker and directory. The same lease
  cannot be restarted in the same operator-private directory even if the
  receipt is removed. Keep consumed markers; an independently trusted
  operator with filesystem control remains part of the trust boundary.
- Question text is not copied into the lease; its digest records the review.
  The host chooses its actual tool queries within the fixed budget. This is
  not a semantic proof that all eventual queries are relevant to the question.

## Operator checklist (not a public install action)

Before deployment, explicitly confirm the intended private OpenAI recipient,
actual registered OAuth host/client and subject, issuer/resource canonical
HTTPS domain and upstream configuration; separately approve any transfer of
the private snapshot to a hosting provider. No other host, account, public
access or source redistribution is authorized by the original owner test.

1. Use a new operator-owned Linux x86_64 Python 3.12 virtualenv with a private
   0700 directory and files 0600. Install the separately supplied reviewed
   wheel and runtime lock, with official package-index hashes in a local
   wheelhouse:
   `python -m pip install --no-index --require-hashes --find-links wheelhouse -r install-lock.txt`.
   Run `python -m pip check`. The 28 dependency wheels are not redistributed
   in this artifact. No global Python changes.
2. Keep the actual index, reviewed bibliographic catalog, issuer CA, resource
   certificate/private key and operator template in that private directory.
   The index and catalog must be known SHA-256 digests; do not upload or copy
   the private index to a new provider until its scope is separately approved.
   The resource certificate is the trusted private upstream TLS cert; the
   public HTTPS gateway is separate and must validate it, preserve the exact
   Host and never trust unverified forwarded identity headers.
3. Prepare an exact operator template (fictional placeholders only, **not
   actual configuration**):

```json
{
  "profile": "owner-private-index-remote-v1",
  "resource": "https://mcp.example.invalid/mcp",
  "issuer": "https://issuer.example.invalid/academic",
  "endpoint": "https://issuer.example.invalid/introspect",
  "client": "explicit-reviewed-host-client",
  "subject": "explicit-reviewed-owner-subject",
  "verifier_client": "dedicated-resource-introspection-client",
  "listen_port": 28769,
  "index": "owner-index.sqlite",
  "index_sha256": "<actual 64-character SHA256>",
  "catalog": "catalog.json",
  "catalog_sha256": "<actual 64-character SHA256>",
  "issuer_ca": "issuer-ca.pem",
  "server_certificate": "resource-cert.pem",
  "server_private_key": "resource-key.pem"
}
```

4. Once the actual external account/domain is verified and the user has
   approved the specific remote scope, put just the intended question in a
   private 0600 text file. Review it before creating one temporary answer
   lease:
   `ecargo-owner-private-lease --template /private/template.json --question-file /private/question.txt --prefix reviewed-turn-001 --approval reviewed-approval-reference --approve-private-remote`.
   The command verifies source/catalog/TLS, creates new exclusive grant/config
   files only, and does not start a server. A repeated prefix refuses.
5. Inject the dedicated introspection secret through the authorized private
   environment variable `ECARGO_OWNER_REMOTE_INTROSPECTION_SECRET` (never
   put it into source or logs). Immediately run
   `ecargo-owner-private-remote --config /private/reviewed-turn-001-config.json --enable-owner-private-remote --validate-config-only`.
   This does not consume the lease. Only when the actual receiving host and
   independent HTTPS proxy are authorized, start that command without
   `--validate-config-only`. It binds only TLS 127.0.0.1, verifies incoming
   canonical Host and secure transport, ignores forwarded headers; there
   is no direct public socket. The available lease expires quickly.
6. Verify legitimate account authentication, audience, exact subject/client,
   metadata-only discovery and bounded content search/fetch. Revoke any time
   with `ecargo-owner-private-lease --revoke-config /private/reviewed-turn-001-config.json`.
   Revoke is atomic and idempotent; stop the supervised service afterward.
   A second question requires a newly reviewed private lease. This is an
   intentionally narrow owner pilot, not an infinite unattended chat or
   arbitrary multi-user corpus service.

The user's eventual AWS host can use this lightweight runtime without a
local generative model. A stable credential-free QR URL may point to client
setup instructions rather than an unsupported universal auto-install URL.
Long-running multiple-question/multiple-user service requires separately
authorized corpus rights and a durable control-plane/grant lifecycle;
do not simply start new leases automatically on behalf of arbitrary hosts.

## Real tests and limitations

On Windows, with the actual original 26-work/1,650-span owner index still
on the device, two independent officially implemented MCP HTTP clients
connected over real isolated loopback TLS and a mock pinned issuer. All
26 public bibliographic records were correct; four distinct actual source
passages including the book (1,596 characters) matched client and server
exact excerpt SHA, edition, physical page and locator. 37 SDK calls, 46
fixture issuer HTTPS posts, seven authority negative controls; fifth
fetch shared across sessions denied, explicit revoke before call-budget
exhaustion denied, restart replay denied even after removal of fixture
receipt, and local STDIO grant denied. No source body left the Windows
machine. No live issuer, public listener, model or SQL database.

The separate Linux installed package then used only one fictional index:
seven actual operator CLI controls and four official SDK interactions over
loopback HTTPS, positive consent-gated setup, exact installed runtime,
metadata-only tool, live revoke, repeated revoke. Fresh offline hash-pinned
installation and `pip check` succeeded; SQLAlchemy, pgvector, psycopg,
ONNX Runtime and pypdf were absent. No real owner index was transferred to
cloud. These are not a commercial service or a real external account test.

Frozen source `091253c388d1d01ed9eb52cc87e3fbe437f7cc83`.
Two byte-identical wheels (36,726 bytes) SHA-256
`9c1a7d0bf15fe427aa94a80fbbcfec7170cfc2c4f9eaf1ed72d32f9673d349e5`.
Actual Linux external host/issuer/HTTPS endpoint, approved snapshot location
and the user's private-account scope must still be verified before live use.
The current site, original four-excerpt native Codex registration, private
local full-reader and owner-Codex testing remain unchanged.
