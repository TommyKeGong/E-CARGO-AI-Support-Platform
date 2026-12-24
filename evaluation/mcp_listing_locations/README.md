# M1 — Opt-in reviewed listing positions (local candidate only)

M0 identified title/URL collisions; an immutable ID distinguishes records but does
not communicate which physical page region an excerpt occupies. This candidate
adds no tool and changes no search ranking, default, ID, fetch metadata or
standard search-result schema. Protected loopback HTTP with the existing
recipient-bound-v1 profile may separately opt in with config
`"listing_locations_manifest":"positions.json"`. Standard clients which ignore
result metadata remain unchanged. The stdio packages, remote transport profile,
existing licensed releases and production deployment are not changed.

The private owner-only JSON manifest (POSIX mode 0600, regular file, no symlink)
has exact root fields `profile: "listing-locations-v1", resource, issuer, rows`.
Each row contains precisely:

* `client_id, principal, binding_id, recipient_id, item_id, edition, excerpt_sha256`;
  use the actual existing U1 binding, person and immutable released slice.
* `locator, physical_pdf_page, start, end`: locator must be exactly
  `p<page>:<start>-<end>` using a one-based physical PDF page and zero-based,
  half-open normalized-page Unicode codepoint range, independently reviewed
  against the exact authorized edition and extractor. Numeric bounds and
  range length are verified; the program does not itself normalize PDFs.
  Unreviewed and opaque locators must not be entered.
* `current` Boolean, Unix integer `expires_at`, permission
  `"explicit-listing-location"`, and `review_sha256` (a nonzero digest of an
  operator-reviewed record specifically approving this metadata disclosure;
  not an automatic license or human-approval signature).

Maximum 256 rows, 128 per client/principal, 256 KiB file. Malformed explicit
configuration refuses startup; runtime corrupt metadata gives health 503 and
omits optional extension. Missing approval, expired/current=false, wrong
binding/edition/hash/page/range, no recipient read, or changed manifest omits the
affected entry. A fresh token verification before and after the batched U1 read
also gates the metadata. The current unique U1 binding, exact current personal
grant, live recipient transfer, immutable edition/slice/body digest, canonical
listing, reviewed numeric locator and page count must all agree. A disk
manifest is reread after the database check, never cached. Authorization has
ordinary snapshot/race limitations: changes after the final check cannot undo
a previously emitted result. Base authorization or database failure retains the
existing error path; independently successful base search is not overwritten
with an empty list on an optional metadata error. The extension exposes no
excerpt text, raw locator, version, internal row identifiers, hidden result
counts, authority digests or file paths.

Only an authorized returned ID can receive the optional MCP CallToolResult
`_meta["dev.kegong.ecargo/locations"]` value
`{"version":1,"offset_unit":"normalized-page-codepoints","locations":[{"id":...,"physical_pdf_page":1,"start":0,"end":50}]}`.
This is still data sent to the recipient, not a sandbox/private field. A host may
ignore or hide it. Installed official Python SDK 2.4.1 supports
`Annotated[CallToolResult, Results]` without changing its tool output schema:
[MCP metadata](https://modelcontextprotocol.io/specification/2026-07-28/basic),
[official SDK low-level server](https://py.sdk.modelcontextprotocol.io/advanced/low-level-server/).
No commercial host compatibility or answer-quality improvement is asserted.

## Reproduce in the existing isolated fixture environment

From repo root (Python environment with official installed dependencies):

```sh
PYTHONPATH=backend ../.venv/bin/python evaluation/mcp_listing_locations/sdk_probe.py
PYTHONPATH=backend ../.venv/bin/python -m pytest -q -p no:cacheprovider evaluation/mcp_listing_locations/test_locations.py
PYTHONPATH=backend ../.venv/bin/python evaluation/mcp_listing_locations/run.py --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_listing_locations/observed.json
```

The native test provisions a fresh disposable PostgreSQL cluster and read-only
role using existing U1 helpers, generates invented keys/tokens/registry/items
locally in the temporary directory, and runs the actual candidate runtime with
BM25. No external host, model, real corpus, actual recipients or production DSN.
The two separately configured fixture endpoints have identical evidence IDs,
title, URL and rank order. Two official Python SDK modes negotiated legacy
2025-11-25 and modern 2026-07-28, preserving tool schemas, structured and
text-content bytes exactly, including canonical fetched title and URL.
Selecting a known start coordinate disambiguates two same-title/URL rows into
one candidate without fetching bodies to choose. This is a deterministic
synthetic selection task, not a human, model or host usability evaluation.

See metadata-only observed.json. Sizes are serialized official SDK CallToolResult
objects after parsing, not raw HTTP bytes or token costs. Fresh authorization
between search and location read is explicitly tested using an injected owner
withdrawal in a synthetic fixture; the already-authorized historical discovery
list is preserved while stale optional metadata is withheld, and the next search
removes the withdrawn item. No permission is granted by this feature.
