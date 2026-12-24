# U1 recipient-bound candidate profile

Default runtime remains the existing principal-only evidence profile. Explicit
candidate setting `"recipient_profile": "recipient-bound-v1"` opts into the new
intersection of reader and recipient permission. No MCP tools or parameters are
added. Only the explicitly provisioned native PostgreSQL candidate is supported;
legacy databases do not require new tables. An owner must deliberately call
`provision_recipient_store(engine)` after creating the base release/grant tables
and grant the isolated reader SELECT (only) on the new bindings and transfers
tables. No service startup creates or migrates tables.

The SDK's verified issuer, exact canonical audience, registered client ID and
mapped principal establish the request context. Independently reviewed bindings
map that context to an intended recipient; client ID alone does not establish
host ownership or the right to transfer. The operator must verify recipient
identity and authority outside this runtime. A separate active, unexpired,
exact-excerpt transfer permission must match the binding, principal, item,
edition, document hash, locator and excerpt digest, in addition to a currently
valid personal read grant and base external-transfer-permissive release.
Attestation and authority SHA references are metadata, not proofs of a real
human review or provider ownership. A missing context/binding/transfer never
falls back to principal mode. Read-grant deletion cascades to transfer rows;
recreating the personal grant does not revive transfer access.

The SQL gate is fresh for lexical, identifier, dense candidate ranking and
exact fetch, including receipts and opt-in directory cards. The dense SQL
independently checks the current permission and pinned indexed span. No
recipient permission expands catalog authorization. Unauthorized/unknown
items have the same outward result, while configuration/DB failure is a
generic unavailable result, not a successful empty response. Protected opt-in
HTTP responses are no-store. Revocation affects future requests; data already
delivered cannot be recalled. In-flight work is not a retroactive revocation
mechanism.

## Repeatable local qualification

From the isolated checkout, with native PostgreSQL 16.16/pgvector and the
project environment containing the official MCP SDK:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python evaluation/mcp_recipient_access/run.py --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_recipient_access/observed.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python evaluation/mcp_recipient_access/run.py --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_recipient_access/replay.json
cmp evaluation/mcp_recipient_access/{observed,replay}.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend ../.venv/bin/python -m pytest backend/tests_mcp -q
```

The test uses fresh disposable synthetic candidate stores, authenticates via
real official SDK HTTP and local signed fixture access tokens, and checks
BM25/dense/hybrid using a deterministic synthetic vector contract over real
native pgvector (not an encoder-quality experiment). It verifies permissions
across two principals and distinct recipients, wrong issuer/audience/token
expiry, absent/disabled/expired binding, missing or exact-version-invalid
transfer, same-DOI hidden edition, and 18 withdrawal checks across six
channels. It distinguishes DB permission failure and health 503 and confirms
legacy principal behavior and startup without recipient tables. No real
commercial host, real user identity, production database, source document,
external network transfer or model call is part of this qualification.

Final repeat: the two native-PG receipts were byte-identical, SHA256
`db4848645d2617314fbcd553d47cc82517063b91cbdf8a39b2d9a8e9ec5e6545`.
Legacy spawned STDIO fixture (20 SDK tool calls, both protocol versions,
no DB/model/listener; SDK 2.4.1) also passed; receipt SHA256
`1de8d8c0fb28b738508f88ac1ae579ed4547ec42e7631cd9993b556596e24183`.
Full MCP suite passed 116 tests and 5 subtests.
Ruff and git diff whitespace checks passed.
