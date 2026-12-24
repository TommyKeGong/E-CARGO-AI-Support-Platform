# MRJoin1: recipient-bound managed-issuer candidate

This separate experimental factory is not a public launcher. It demands all
of the following: explicitly enabled introspection, canonical HTTPS resource,
explicit recipient-bound-v1 mode, PostgreSQL and the existing read-only
role preflight including the recipient tables. It constructs
RecipientSQLRepository directly; it cannot choose a bare-principal repository,
memory fixture, a fallback, or a user-supplied recipient resolver. The existing
context_from_verified extracts the configured issuer/resource and verified
client and operator-mapped reader; SQL rechecks personal and exact receiving
host permission on each search/fetch. The same resolver guards the optional
private HTML receipt. No catalog is included in this test. No change to F1/CT1,
live services, protected.py, deployment config or v15.

```sh
PYTHONPATH=backend python -m unittest discover -s evaluation/mcp_managed_issuer -p test_recipient_candidate.py -v
```

Offline test passed both methods: disabled/legacy/non-PG configurations rejected
before DB access, compiled PostgreSQL statement contains the three grant gates,
and missing context compiles deny. This is not execution on PostgreSQL.

The dedicated integration runner uses the existing disposable private PG harness
with an approved native PG binary and **new empty** controlled scratch directory.
It uses an in-process actual MCP ASGI app (HTTPS canonical envelope without TLS
or a network listener), the real PostgreSQL recipient SQL repository, fictional
source data and a MockTransport-only RFC7662 authority. It has no real auth
provider, commercial client, model, network service listener except the isolated
test database, or real credentials. Run once after explicit isolated PG
authorization:

```sh
PYTHONPATH=backend python evaluation/mcp_managed_issuer/recipient_join.py --pg-bin /path/to/reviewed/pg/bin --scratch /path/to/new/isolated/scratch --out /path/to/new/metadata-only-result.json
```

The real join runner is not an invitation to deploy. In a future operator
deployment, retain the same required recipient profile, explicitly reviewed
private authority, database least privilege, per-host grants, TLS, and
provider-specific validation. No automatic configuration or registration
is provided. Any missed capability or authoritative metadata remains a refusal,
not a reason to fall back to ordinary principal-only access.

Historical boundary: the later [local managed runtime CLI](../mcp_managed_runtime/README.md) used the same recipient profile with an actual HTTPS fixture authority and native PG, but no real IdP or public network. The original MRJoin1 below remains the separately scoped MockTransport test.

## Actual isolated run

One authorized single run on PostgreSQL 16.16 returned exit 0 and stopped the
temporary private test cluster; its unique scratch directory was empty after
cleanup. The [metadata-only result](recipient-observed.json) records 11
three-channel cases: **33 authenticated actual SDK ASGI requests and 33 fresh
mock-authority POST calls**, with no authentication-result cache. Anonymous
401 and actual RFC9728 metadata resource/issuer were also verified. The two
registered receiving clients and two readers have distinct combinations:
the same reader with client B is not allowed to fetch client A's excerpt;
reader B with client A cannot fetch reader A's excerpt. Authority inactive
and operator principal mapping removal yielded 401 for search, fetch and
receipt. Removing the SQL personal grant denied all three evidence channels
while an unrelated permitted excerpt remained available. Disabling client A's
recipient binding denied all three channels for its remaining item; client B
retained its separately approved item. The synthetic-only fixture used BM25.

The exact response and status assertions were executed, not inferred from
compiled SQL. This is the first managed-issuer candidate join, not a real
identity provider or public HTTPS/authentication-flow claim. It did not run
native TLS, the experimental ingress Unix transport, browser consent,
external commercial tools, or a production schema.
