# M0: historical MCP listing usability audit (diagnostic only)

## Reproduce
From the isolated repository, no DB, SDK calls, new network, embeddings, generation,
PDFs or passage text required:
```sh
PYTHONDONTWRITEBYTECODE=1 ../.venv/bin/python evaluation/mcp_listing_usability/audit.py \
  --out evaluation/mcp_listing_usability/replay.json
cmp evaluation/mcp_listing_usability/observed.json evaluation/mcp_listing_usability/replay.json
```
The deterministic receipt pins the SHA256 of each previously recorded input. Each
query/strategy/search occurrence retains its ranked position, anonymous source and
passage ID, physical page, approved normalized character span and label length only.
No literal title, URL, query, answer, excerpt, PDF, or vector is exported. No existing
candidate, schema, ranking or default is changed. I1 actual search listing fields were
verified by its wire runner; E2/E3 ranked-ID receipts are mapped back to the pinned
metadata and the historical runner's canonical URL construction; this is reconstruction
of display collisions, not a new wire capture. Count one run per suite.

## What collided?

A collision is a **distinct evidence ID** on the same paper, physical page and canonical
URL within *one* search result list; the bibliographic title is also identical. Excess
positions = sum(group size minus one), not duplicate evidence IDs or total positions
in collision groups. Report counts conditional on a nonempty list separately from
all outcome counts.

| Suite | Searches | Nonempty | Lists with collision | Excess positions / returned | Positions in collided groups |
|---|---:|---:|---:|---:|---:|
| I1 single_original | 12 | 11 | 6 / 11 (54.5%) | 11 / 55 (20.0%) | 19 |
| I1 all | 84 | 77 | 48 / 77 (62.3%) | 83 / 385 (21.6%) | 142 |
| E2 all | 81 | 78 | 50 / 78 (64.1%) | 67 / 390 (17.2%) | 122 |
| E3 all | 140 | 135 | 95 / 135 (70.4%) | 151 / 675 (22.4%) | 265 |

All three suites have **zero** excess positions sharing the full
source + edition + physical page + approved locator in any one search. Adding the
physical page alone, already implied by these page-fragment URLs, would not resolve
same-page collisions. The position/locator is needed. These distinct excerpts
may overlap or complement each other; the audit does not establish semantic
independence or equivalence.

The problem recurs in pre-existing methods, including historical dense and hybrid
methods, and is not specific to I1 decomposition. See per-method data in observed.json.

## Design options and recommendation

1. **Keep canonical identity and navigation unchanged.** Preserve immutable ID,
   authentic bibliographic title and exact canonical URL. Preserve every ranked
   item and its order. ID is useful for fetch integrity but opaque for humans.
   Canonical links enable navigation and citation; changing a link fragment to
   invent a unique URL or rewriting the title is inappropriate.
2. **Preferred: separate optional authorized location metadata.** A structured
   location with physical page plus an owner-approved, non-sensitive span locator
   (or approved opaque ordinal) distinguishes items without releasing excerpt text.
   Display a separate compact label such as “PDF p. 12 · span 110–240” when this
   location actually denotes the normalized page character range. It is not a
   publisher printed page, browser-highlight region or byte offset; never imply
   exact on-screen highlighting. When only opaque locators are available, use an
   honest identifier rather than parsing or inventing positions. Do not expose
   database/internal chunk IDs, file paths, unauthorized positions or neighbors.
   Derive from the same fresh scope/version as the listing. Existing
   `Listing` and `Results` Pydantic models use extra="forbid"; adding fields to
   the current closed output schema is a compatibility change. Prefer explicit
   version negotiation or an opt-in compatible extension after testing real SDK
   consumers. A legacy fallback retains the existing contract; fetch already
   returns authorized edition, locator and physical page, but forcing extra
   fetches solely to distinguish results increases calls and discloses full text
   earlier than necessary. Do not ship schema changes during M0.
3. **Short excerpt/snippet only if specifically needed and approved.** It can
   distinguish content rather than just location, but even a short snippet
   broadens search-stage disclosure before an explicit fetch, increases payload
   and model/token costs, and risks rendering private/source-restricted text or
   untrusted prompt-like content. It also requires changed schema, transport and
   host rendering verification. No support for this option from this audit.
4. **Never automatically collapse results sharing a page.** One-page deduplication
   removes distinct evidence IDs (83 positions in I1 in this example), potentially
   discarding complementary support. A purely presentational expandable group
   could reduce clutter if all ordered children and their distinct fetch IDs are
   retained; its UX and ranking invariants must be tested. This is not a retrieval
   reranker or evidence-repair feature.

## Independent gates before considering release

* Freeze the existing result lists; compare baseline against location-augmented
  candidate using identical search inputs, corpus, scopes and versions. Assert the
  ID/title/URL sequence is byte-for-byte identical and no missing/added/reordered
  items. Assert every displayed location is scoped, exists on that specific
  published edition, matches approved physical page and approved locator returned
  by fresh fetch, and is absent when not authorized. No text or internal path is
  added. Use deliberate duplicate-page synthetic and public fixtures, same-page
  distinct spans, missing/opaque locators, duplicate/overlapping spans and edition
  changes. Unknown or revoked results remain unavailable, including direct fetch.
* Structural distinguishability: measure count of excess visible labels with
  canonical title+URL alone, with page only, and with a distinct verified location.
  On the M0 historical metadata, the last variant yields zero collisions **in this
  fixture**. Also test accessibility: distinct readable/screen-reader labels and
  no internal paths; no clipping/truncation that recreates indistinguishability.
* Verify actual SDK list_tools schema and search/fetch round trips across supported
  versions of legacy/modern SDKs and host clients; baseline closed schema continues
  to work, opt-in extension negotiates explicitly, structuredContent/text fallback
  agrees. Separate SDK protocol from whether a real commercial host actually
  renders extra fields or consumes them usefully. If the host ignores the field
  or rejects it, default must not change.
* Compare response byte counts and latency with equal result IDs; report measured
  wire payloads and calls, not token estimates presented as measured host charges.
* Optional blinded usability study: give independent readers paired same-page
  lists under a counterbalanced order, ask them to identify and select a specified
  known location, score correct ID choice/time/confusion (with identical order and
  ranks). This tests ability to identify a location, not topic relevance without
  text. If testing semantics, independently approve both displays and task scope,
  and do not allow answer snippets to leak labels into selection. Compare fixed
  original list and location labels, not a simultaneously reranked candidate.

No model or UI was tested in M0; metadata collisions and hypothetical uniqueness
do not show actual ChatGPT display behavior, user task success, answer accuracy,
citation support, retrieval recall, or research novelty. No evidence justifies
changing ranking or default behavior.
