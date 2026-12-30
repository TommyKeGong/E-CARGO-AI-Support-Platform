# Isolated canonical HTTPS remote-pilot native requalification (December 30)

## Provenance and scope

Original remote candidate: `38e422a9789318849b1a5ab6f29403e8f061042b`,
from prerequisite `b01991bf9cc605e559b7c139715a72633c1fdc4d`.
The preserved 15,309-byte original Git bundle SHA-256 is
`98a2394a82c7419c5e354e2da1fb7e63d391d12cbc6687c642e7e724522aba91`.
The original two edited source preimages matched exactly in the latest
nightly project. In separate review branch based on
`55166554be3ca80e11685060decc4e2fdb369235`, reconciliation commit
`11d73f12d3283d70be03da37d076d9b988af462c` applies six original
runtime, test and documentation files byte-for-byte. The historical
project-state hunk was intentionally not applied over newer nightly
state; the new state below records this reconciliation instead.
No runtime logic was reimplemented or reformatted.

The earlier cloud workspace is no longer available; the original
NewMCP and current independent Windows checkout did not contain
later native harness source/receipt, and the old fixture file remained
unchanged. Exact Library title lookup identified the original bundle,
not the later native files. The original bundle's earlier documentation
and tests are recovered; later edits and native source are not.
This qualification is **new work**, not recovery of the old native
harness.

## Actual independent results

The [predeclared procedure](NATIVE_REQUALIFICATION_PLAN.md) used a
fresh disposable native PG 16.16 and pgvector 0.8.7, official MCP SDK
2.4.1, exact M16 audited Linux Python 3.12 environment, original remote
candidate factory, and actual HTTPS on two separate loopback listeners.
The simulated canonical issuer's private CA and DNS SAN are verified by
the original production-neutral introspection client. A test-local
socket mapping takes only the exact reserved fictional issuer host:443
to a fixture port, leaves the canonical Host and TLS hostname intact,
and refuses any non-fixture destination. The client uses a separate
pinned local certificate for the remote resource listener, while sending
the canonical public-looking Host, as a later gateway would. No global
DNS edits, real DNS, insecure TLS flag, public connection, or real issuer.

The new final enhanced repeat is recorded in
[`native-requalification-observed.json`](native-requalification-observed.json),
SHA-256 `79947d4c2cf5b22b66d04dcba514ce5f79b1fb13e92877e5d7d9543e4d6ea3a6`.

| Observed | Result |
| --- | --- |
| Named assertion checks (including repeated per-stage assertions) | 84 passed |
| Actual SDK search/fetch calls | 38 |
| HTML receipt calls | 20 |
| Raw HTTP controls | 15 |
| Actual authorized Basic introspection HTTP POSTs over TLS | 69 |
| Fixture-only canonical issuer socket mappings | 70 (one wrong CA rejected before HTTP) |
| CLI config-only calls | 2 (explicit enable success / missing enable refusal) |
| Unrestricted recipient-authorized synthetic SQL items | 3 |
| Explicit remote allowlist | Exactly 2; third denied search/fetch/receipt |
| Writable reader startup / direct SQL write attempt | Both refused |
| End cleanup | 2 resource TLS listeners, 1 authority listener and private cluster stopped; private fixture directory removed |

Anonymous 401 challenge and metadata advertise the exact canonical
resource and issuer; wrong Host and forwarded-host claims, wrong Origin
and disallowed health route fail before introspection. Issuer, audience,
client, subject, scope, expiry and inactive token checks all deny.
Approved exact text, edition, locator, physical page and stable
receipt agree. Third item has a full independent SQL personal and
recipient grant but is excluded before ranking by the remote allowlist;
its receipt matches an unknown ID's 404. An item granted to a different
registered client is also denied.

On the same SDK session the test confirms that an unapproved appended
tail is never returned; a changed approved span and mismatched pinned
document hash deny the old ID and receipt without suppressing the
other allowed item. Separate personal-grant, recipient-binding, and
transfer withdrawals subsequently deny affected IDs. Restoring the
synthetic binding stage does not restore an already deleted personal
grant. Current reader-map withdrawal, malformed map and deactivated
issuer token each deny access. This is authorization and transport
requalification, not proof of semantic retrieval/answer quality.

The first development run reached the real native route but used an
incorrect test-only Evidence page attribute; corrected and passed a
62-assertion repeat. An enhanced check initially assumed an appended
tail outside an immutable slice invalidates that slice; that is
incorrect. The final repeat separately confirmed tail exclusion,
mutation within the approved span, and mismatched document version.
No recovered runtime code was changed to obtain these results. Counts
above are one final repeat, not sums across attempts.

## Regression on the reconciled branch

Selected existing suites in the exact audited virtual environment:
original remote fixture **7 passed +20 subtests**, core **124 passed +27
subtests**, legacy managed configuration **7 passed +43 subtests**.
Total 138 tests and 90 subtests, two existing optional pytest
configuration warnings. Scoped Ruff check passed all five tested
source/test files; four are already formatted, and the original managed
runtime would reformat. It remains byte-exact to the original candidate.

The existing managed-local native harness also passed in a separate
disposable PG cluster: 17 named checks, 20 actual official SDK calls,
10 HTML receipts, 8 raw controls, 45 authenticated actual TLS issuer
POSTs, and two genuine managed-local CLI starts. Both CLI processes,
authority and cluster stopped normally. Verified old profile unchanged:
[legacy acceptance receipt](legacy-native-regression-observed.json),
SHA-256 `62751d0c90de92b61932b59f65e0b1bdca73c129f3e76f50e3fbbbc81ececdc4`.
The [aggregate reconciliation record](reconciliation-observed.json)
keeps remote and legacy results separate rather than summing repeated
test runs.

## Reproduce

Use the existing M16 exact Linux audit venv and recorded hash lock,
the separately verified historical PG binary and vector extension
hashes (the managed harness checks them automatically), and two new
output/scratch paths. No existing DSN is accepted.

```sh
PYTHONPATH=backend:evaluation/mcp_managed_runtime python -B \
  evaluation/mcp_remote_runtime/native_requalification.py \
  --pg-bin /private/verified-pg/bin --scratch /private/new-empty-fixture \
  --out /private/new-m17-observed.json
```

The existing remote runtime CLI is explicit opt-in and isolated. The
test invokes its actual config-only CLI and runs its exact app factory
in process on an actual TCP TLS listener so the test-only socket
mapping is limited to that process. It does not prove an installed
remote server process or public gateway. The standard prior managed
local runtime remains a separate deployment profile.

## What still prevents remote deployment or commercial host activation

This review branch is a **source-level protected two-excerpt pilot
candidate**, not a published installable remote wheel, live endpoint or
general real-corpus service. The following are still required:

1. Verify the intended actual receiving host/account is eligible for a
   remote private/custom MCP connection, its exact OAuth callback/client
   registration and audience behavior, and approved recipient identity.
2. Select an authorized gateway and HTTPS hostname, verify DNS,
   TLS certificate trust, canonical Host/path preservation, the
   reverse proxy's private loopback TLS validation, and no anonymous
   bypass. Do not alter the existing Research Copilot site's settings.
3. Verify the actual issuer's discovery/authorization/token and
   registration behavior (when required by the host), exact scopes,
   opaque token introspection profile including issuer/audience/client/
   subject/expiry, resource verifier credentials and trust chain.
   This candidate is a resource server, not an issuer.
4. Independently provision its dedicated read-only database role,
   reviewed recipient binding, exactly two fictional versioned IDs,
   explicit transfers and isolated private config. The default profile,
   nightly 32-source SQL candidate and existing website are separate.
5. Repeat the protected HTTPS flow on the actual approved gateway,
   including anonymous denial, authenticated official host search/fetch,
   source receipt and withdrawal, with fictional data only. Any real
   excerpt requires its own edition/span/hash and external permission.

The prior anonymous readiness probe remains applicable for future
operator review. No real model, external source rights, real user
credentials, DNS, Cloudflare, production database or deployment
changes were made during this native qualification.
