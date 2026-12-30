# Independent native requalification plan (December 30)

The older remote pilot bundle is the exact source candidate, but does not
contain the later native test files. This is a new integration exercise,
not a recovered historical test. Use the existing managed fixture and
recipient schema on a new native PostgreSQL 16.16/vector 0.8.7 cluster.

- Explicit remote profile with canonical reserved fictional DNS resource,
  one receiving client, one mapped reader, and exactly two immutable IDs.
- Seed existing synthetic recipient fixture; give one additional synthetic
  item a full same-client/reader/recipient transfer so legacy scoped SQL
  can retrieve all three. Verify remote search/fetch/receipt excludes the
  third before search ranking, including exact DOI and direct ID.
- Run actual remote factory and TLS listener on loopback. Mock issuer has
  its own actual TLS listener, private CA and DNS SAN; only a scoped
  in-process socket redirection routes its reserved fictional host:443
  to its ephemeral local port. No external DNS, TLS bypass, or global
  configuration. Real authentication wire request and SDK transport.
- Probe anonymous metadata/challenge, canonical origin/host controls,
  wrong issuer/audience/client/subject/scope/expiry/inactive status,
  wrong pinned CA without issuer HTTP call, and unsafe writable DB reader
  refusal. Verify exact text/edition/locator and receipt for two IDs.
- Same SDK connection: withdraw underlying grant, recipient binding and
  transfer in distinct fixture stages. Other authorized ID persists while
  appropriate, unrelated fully authorized outside-allowlist item never
  appears. Withdraw reader mapping and issuer token, test denial.
- No real model, source, internet, public gateway, real issuer or
  commercial host. Record counts and named test checks, no tokens, private
  keys, DSNs, raw passages or real source content. All private services and
  temporary directories are stopped/removed.
