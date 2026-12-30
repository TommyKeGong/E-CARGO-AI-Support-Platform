# E-CARGO remote bibliography review candidate

**Review candidate only; not a deployed public endpoint.** The separate original
remote pilot retains its exact two-excerpt limit and its frozen distribution.
The new entry point is `ecargo-evidence-remote-bibliography`. No model or
database is required in its explicit zero-evidence mode.

## Scope and evidence access

All 26 existing local E-CARGO work identities were independently matched to
publisher-deposited DOI metadata. The owner-only index keeps all 26 documents
and 714 physical pages; that private index is **not** included in this package.
Public bibliographic discovery is a separate read-only tool scope:
`discover_publications` and `describe_publication` return only title, DOI,
authors, publisher, year, public license-class label and DOI landing link.
They never return an abstract, article body, owner ID, path, PDF hash, or grant.
Search/fetch remain evidence tools; without separate reviewed passage grants
they return no passage, even when a DOI is in the bibliography. Clients must
not treat bibliographic discovery as proof of a claim or permission to access
article content.

The original 26 include 23 publisher-standard version records, one NC-ND
version, and two text/data-mining records; none was confirmed unrestricted
CC BY 4.0 VOR. Exact local work identity is not permission to redistribute.
The four previously reviewed CC BY snippets for the owner's own Codex
account are a distinct authorization, not a general public remote grant.

## Operator preparation

1. Separately review a real receiving host/account, canonical HTTPS resource,
   issuer and audience, supported OAuth client registration/PKCE and scope
   `evidence:read`. The existing mock-issuer protocol proof is not a real
   host account connection.
2. On intended Linux x86_64/Python 3.12 host, use a new isolated virtualenv,
   a public package-index wheelhouse independently verifying file hashes, and
   the profile-specific `remote-bibliography-linux-py312-requirements.txt`.
   Install the reviewed wheel plus all locked dependencies with
   `pip install --no-index --require-hashes --find-links wheelhouse -r ...`,
   then `pip check`. Never install into a production interpreter.
3. Create an owner-only directory (0700), reviewed catalog JSON and its pinned
   SHA-256, private TLS certificate/key, issuer CA and explicit reader map;
   files 0600. Use actual issuer/resource names and certificates only after
   independent authorization. No environment secret is included here.
   Copy the following template as an operator configuration and replace the
   **fictional placeholders**:

```json
{
  "profile": "managed-issuer-remote-bibliography-v1",
  "recipient_profile": "recipient-bound-v1",
  "retrieval_mode": "bm25",
  "resource": "https://mcp.example.invalid/mcp",
  "issuer": "https://issuer.example.invalid/academic",
  "introspection_endpoint": "https://issuer.example.invalid/issuer/introspect",
  "introspection_client_id": "operator-resource-client",
  "clients": ["operator-approved-host-client"],
  "reader_map": "readers.json",
  "issuer_ca": "issuer-ca.pem",
  "server_certificate": "server.pem",
  "server_private_key": "server-key.pem",
  "listen_port": 28769,
  "approved_item_ids": [],
  "public_bibliography_manifest": "catalog.json",
  "public_bibliography_sha256": "<replace with 64 lower-case hex digits>"
}
```

The reader map contains `{"bindings":[{"subject":"approved-subject","client_id":"operator-approved-host-client","principal":"operator-assigned-reader"}]}`.
Resource trust settings require an actual issuer-issued identity, not a client
asserting its own principal. Use an operator secret injection for
`ECARGO_MCP_REMOTE_BIBLIOGRAPHY_INTROSPECTION_SECRET`; never commit it or paste
it into a launch command. The new profile accepts no DSN in the zero-passage
configuration and never calls a database engine.

4. Run `ecargo-evidence-remote-bibliography --config /private/candidate.json
   --enable-remote-bibliography --validate-config-only`. Expect
   `reviewed_configuration_not_started` and `metadata_only:true`.
5. Only after approval, start the same command without
   `--validate-config-only`. The candidate binds 127.0.0.1 over TLS, no
   forwarded-header trust, and requires exact canonical Host and HTTPS.
   A separately authorized reverse proxy must preserve Host and validate
   loopback TLS; never expose the raw local listener. Verify TLS, signed-in
   authorization, audience and client mapping, anonymous refusal, and
   actual SDK search/fetch behavior before opening an external access route.
   Stop with the supervised service stop action; revoke the reader binding
   and issuer authorization when access is withdrawn.
6. A nonempty passage allowlist is a separate mode (bounded 500 independent
   exact approved evidence IDs), dedicated read-only recipient SQL database,
   explicit `db_role` and `db_name` and separately named private DSN. All
   underlying edition/span/hash/personal/recipient grants still apply.
   This new combined SQL mode was **not** DB-qualified in this review;
   it requires an actual isolated native PG/pgvector qualification and
   separate rights review before use. Do not use an owner's private index
   or convert metadata into a passage grant.

## Verified result

Runtime source snapshot `8ef9546de5ea2164e1ed509c208865a0d27f0803`. Two fresh
deterministic wheel builds both SHA-256
`1fde9aafd17f62de657504cadd5813849c10cf806a4e77d40f7106654fb0df25`
(73,019 bytes). Fresh hash-pinned Linux CPython 3.12 installation passed
`pip check`. Public metadata independently reconstructed from 26 Crossref
records (8,535 bytes), SHA-256
`44f9d32895e3ae2ada380ed079161f874eeacbd879c2ed8ea0fbe67ed14ae36d`,
identical to the previous on-device public metadata review.
Installed runtime: 80 official SDK tool calls, 26/26 exact DOI discovery and
description, 26/26 no passage results, six HTTP authority denial controls,
seven config controls, two actual command controls, 86 real fixture
introspection HTTPS calls, one mutated-catalog refusal; legacy remote
7 tests and previous config 8 checks passed. No PostgreSQL, Qwen, article
text transfer, public TLS endpoint or real OAuth/AI account was used.

## Deployment decision remaining

First real external host test needs an actual authorized client/issuer and
canonical secure domain. The future AWS host can run this retrieval-only
service plus a separately reviewed PostgreSQL evidence service without GPU
or local generative model. A stable QR link should point to static connection
instructions (no credentials), and should remain independent of hosting
migration. Do not imply a universal auto-install URL or connection to
ordinary ChatGPT web. No AWS resources, DNS, Cloudflare, existing website,
or user launchers were changed in this review.
