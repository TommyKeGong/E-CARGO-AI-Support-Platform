# Invited public-evidence expansion: independent sixth source

2026-12-31 cloud-only development. **Not activated** in the actual invited
Windows pilot. No real invitee OAuth/model call, actual corpus grants,
Cloudflare settings or public website changed. The owner's original private
source collection was never read.

- B recommended for *source breadth only*, upon explicit operator approval:
  V1 exact 215 + 69 independently reverified public GMRACCF prose items,
  total 284 / 6 publisher works, 155 physical PDF pages, 77,727 chars.
  Release SHA-256 `62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c`.
  Every V1 ID, text and metadata unchanged. The sixth official SciOpen
  article and its exact PDF page one expressly CC BY 4.0; exact 15-page
  PDF SHA 774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167.
  Crossref public DOI metadata has **no** license deposit; its catalog label
  remains other-or-unverified, the fetched evidence's independent publisher
  license is separately recorded. No inference that every paper in the
  original collection is redistributable.
- C diagnostic only: all exact B + 46/58 eligible prior Training/Offload
  extension ranges reverified. Total 330. No complete-question gain;
  keep C out of the default deployment candidate. Neither source
  expansion changes BM25.

The six-source product candidate is not a claim of improved answer quality.
P2 broad source location changes from 0/8 to 7/8; narrow full evidence remains
0/6. One E3 Top5 complete regression (9→8/24) and one packed complete gain
(6→7/24); E2 complete unchanged (7/23). C adds partial CE1 support, no
complete query gain. All 297 actual local rank/pack records and 24 broad
location records repeat identically. See [protocol](../evaluation/mcp_invited_open_expansion/PROTOCOL.md).
Source reviews/labels are prior AI/agent reviews, not expert validation.

## Optional safe bibliographic merge before release rotation

The installed 25 public-record pilot may already contain any of the six
candidate article records. Never overwrite the existing catalog to a
smaller one. Copy the candidate release into a fresh private file in the
same invited-state directory after explicit approval, as in
[mcp-invited-open-evidence.md](mcp-invited-open-evidence.md). B has a sample
six-record catalog for isolated tests, **not a replacement for the 25 live
records**. Compare the owner-authorized current catalog against the candidate
six-record public catalog (its raw SHA
`2c81549bd1d8d6fd8b7b32d4406403b2915d84325c8c7b3d2d3f9dcdae863b64`).
Use appropriate private DAC/ACL for each file.

```
python -B -m app.evidence.invited_catalog_merge --base STATE/catalog.json --base-sha256 CURRENT-CONFIG-CATALOG-SHA --incoming STATE/public-six.json --incoming-sha256 2c81549bd1d8d6fd8b7b32d4406403b2915d84325c8c7b3d2d3f9dcdae863b64 --out STATE/catalog-expanded.json
```

If no new DOI is added there is no new output file; continue using the
current catalog. If a DOI exists with differing public metadata, the original
record is preserved and field-name conflicts reported for manual review.
No body permission is inferred from either catalog. A combined stage may
bind both the approved B release and the additive catalog:

```
python -B -m app.evidence.invited_release_rotation --current STATE/config.json --target STATE/config-public-b.json stage --release STATE/release-public-b.json --release-sha256 62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c --catalog STATE/catalog-expanded.json --catalog-sha256 EXACT-MERGE-OUTPUT-SHA
```

Omit the optional catalog arguments if unchanged. The staged config does not
activate anything. After stopping the dedicated origin, use explicit fresh
plan digest and ROTATE INVITED RELEASE confirmation as documented in V1.
Changing the body pack always withdraws scopes and unfetched discoveries;
identities, expiry, explicit revocation, counters, and fetched IDs persist.
If only the catalog changes and the body pack is identical, existing scopes
and replay state persist. Catalog changes must be additive or exact reverse
(rollback); changed existing fields, silent replacement or mixed add/remove
sets are rejected. Never restore an earlier DB snapshot to roll back.

Actual local TCP/TLS official MCP verification used the public B and C packs,
two simulated identities and no actual Cloudflare: 17 SDK calls, 10 CLI,
3 exact new passage fetches and 1 HTTP401; actual catalogue-only/combined
rotation additionally tested 15 CLI, 5 SDK, 1 exact new passage fetch and 1
HTTP401; V1 original 26 SDK/23 CLI/5 exact/3 auth controls rerun identical.
No actual invitee credentials, public service changes, costs or provider
requests were made. Actual recipients still must sign in and have explicit
scope approved before content access.
