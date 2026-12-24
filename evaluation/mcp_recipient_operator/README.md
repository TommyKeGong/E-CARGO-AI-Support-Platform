# U2 private, operator-only recipient grant and withdrawal

This is an additive candidate-only CLI. It does not change the default MCP
runtime, add a public tool, fetch credentials, create a provider account,
or manage any live host. U1 remains explicitly opt-in. U2 requires the
existing H1b isolated loopback target marker, separate operator login,
read-only reader login, and U1 tables. An owner separately provisions the
U2 tables using `recipient_operator.provision(engine, deployment, authority_sha)`;
the CLI never creates tables or self-approves an authority. The independent
authority digest is pinned in that deployment's U2 singleton by the trusted
owner. The reader gets no rights to either U2 table. Operator credentials are
supplied only via the existing private MCP_OPERATOR_PASSWORD environment;
never put a credential into the manifest / plan / audit.

## Review and apply

An operator independently verifies the intended host identity, registered
OAuth client, trusted issuer and canonical audience, principal identity,
legal/contractual transfer authorization, exact edition, document hash,
locator, excerpt digest and source slice range. Mere registration, local
read permission, publicly accessible content or a hash reference does not
establish any of these. The authority is an explicit private JSON document:

- `format=1`, isolated deployment UUID, exact candidate config file SHA256,
  future epoch-second `expires`, nonzero independently reviewed
  `authority_reference_sha`, and bounded `actions` list.
- Every action has `kind` and the full exact U1 table `row`.
  Kinds are `bind`, `transfer`, `withdraw-binding`, `withdraw-transfer`.
  Transfer actions additionally carry exact `start_char` and `char_count`.
  Full binding identity and reference are required. Grant actions require
  active time windows no later than authority expiry; withdrawal actions
  require the matching previously active row and live separate withdrawal
  authority. The test fixture contains invented metadata, not real or
  independently validated human/vendor authorization.
- A separate operation manifest contains `format=1`, unique `operation`
  UUID, `expected_generation`, exact `authority_sha`, and ordered action
  digests. Each action digest is SHA256 of compact sorted-key UTF-8 JSON
  (operator_input.canonical), and must occur explicitly in that pinned
  authority. No implied grants, wildcard, default host, upsert, or revival.

Use the private operator-only CLI (local candidate paths, not public hosts):

```sh
PYTHONPATH=backend python -m app.evidence.recipient_operator_cli dry-run \
  --target target.json --config candidate.json --authority authority.json \
  --authority-sha REVIEWED_AUTHORITY_SHA --manifest operation.json --plan new-plan.json
PYTHONPATH=backend python -m app.evidence.recipient_operator_cli apply \
  --target target.json --config candidate.json --authority authority.json \
  --authority-sha REVIEWED_AUTHORITY_SHA --manifest operation.json --plan new-plan.json \
  --plan-sha EXACT_APPROVED_PLAN_SHA
```

Authority/config/manifest files are private owner-controlled local files.
Transport defaults to loopback; explicitly provisioned local HTTPS may use
`--transport local_https`. Dry-run uses a read-only repeatable-read
transaction, performs the base isolation/reader checks, checks the pinned
authority and all proposed actions against current native SQL release/read
permissions and exact live body, and produces an exclusive 0600 metadata
plan. It emits the canonical plan digest and expiry, at most five minutes
and never beyond the relevant authority/grant expiry. Applying requires that
digest, original proof and manifest plus the same candidate target, base/U2
generation, relation contents and checked constraints/triggers snapshot.
Under the shared H1b advisory lock and relation locks, it revalidates and
applies atomically; preapproved second invalid action, stale state, expired
proof and wrong authority fail closed. A used plan is rejected, not silently
replayed; plan expiry is rechecked before commit. The audit contains operation
ID, generation and authority/manifest/approved-plan/action-list digests only.
Neither raw tokens nor excerpt text are retained in plan/audit/CLI output.

Operator-owned infrastructure is the trust boundary, not a sandbox against a
malicious owner/database administrator. The static authority file and pin
reflect a separate actual approval process; this fixture cannot prove that
process or a real commercial host's ownership/commercial terms. A privileged
owner can alter database/configuration/authority state directly; production
separation, secret management, durable approval evidence, independent access
control and audit retention must be established operationally. The CLI
only creates exact grant/binding rows or disables exact existing rows; no
authority rotation, implicit grant, re-enable/rebind operation, broad
bulk policy, or production migration is provided. U1 denies later calls
after revocation, but already delivered text or in-flight delivery cannot
be retrieved from a recipient. No real host was contacted.

## Synthetic acceptance

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python \
  evaluation/mcp_recipient_operator/run.py --pg-bin ../pg/bin --scratch .. \
  --out evaluation/mcp_recipient_operator/observed.json
```

Disposable native PostgreSQL candidate with exactly one registered fixture
client and two fake readers; actual CLI subprocesses and official MCP SDK
HTTP use loopback only. The optional directory, tool search/fetch and the
HTML receipt all use the real U1 read gate; no model call. The owner changes
an underlying release in the fixture and induces a normal integrity rejection
during the second insert to verify atomic rollback. Fixture bootstrap is not
a normal operator operation.

Exact binding row fields: `binding_id, issuer, audience, client_id,
recipient_id, basis, attestation_sha256, active, starts_at, expires_at`.
Exact transfer row fields: `binding_id, recipient_id, issuer, audience,
client_id, principal, item_id, edition, document_hash, locator,
excerpt_sha256, permission, authority_sha256, active, starts_at, expires_at`.
The binding basis and transfer permission are the existing U1 constants;
the authority values must come from the separately verified approval
process, not from a user request. A withdrawal remains possible when the
matching stored authorization expired, provided the separate withdrawal
authority remains live; it need not re-read a now-ineligible excerpt.
A new grant always revalidates the exact base range, edition, digest,
permission and current binding/grant validity.

The 16-check acceptance includes pinned wrong issuer/audience/client,
altered config, unapproved action, wrongly granted reader column-level
audit visibility, wrong/changed/expired authority proof, second invalid
excerpt, changed base release, actual second INSERT failure and atomic
rollback, approved apply and stale plan rejection, independently scoped
readers, reader unable to write, and revocation on subsequent actual
search/fetch/receipt/directory calls. The official SDK is authenticated
with synthetic fixture-signed JWTs; the exercise is not an actual
commercial OAuth registration or human-verified authorization.

Final independent fresh-cluster observed/replay receipts are byte-identical,
SHA256 `49243644c7c88b993d34df47618987ed3be48b32f12e60760659bb8153f1c0c2`.
The full original MCP suite passed 116 tests and 5 subtests after this
additive implementation; Ruff and git diff whitespace checks passed.
No production schema or service, real host, external inference, private
library, or real credentials were used. An early fixture setup failed
candidate preflight because the synthetic catalog included unregistered
fixture clients; correcting the catalog to its single registered fixture
client enabled the real tests without relaxing the runtime.
