# Partial verified source-section navigation

Academic model-family questions may depend on book sections rather than
one passage. The optional full-recipient `navigate_sections` tool queries
a conservative structure index from existing authorized extracted windows.
It returns section number/title, printed and verified physical page, two
exact protected evidence IDs (contents entry and target body heading),
and matched/accessible counts with deterministic continuation. It never
returns the full passage; Fetch must read actual evidence. Both source
windows must still be in the caller's active scope. One search is charged
per page. Exact optional DOI/ISBN filter and query term matching are generic;
no predefined list of GRA submodels.

The approved original book PDF was not present in the known project paper
directory during this audit, but its 389 extracted pages reconstructed
exactly against the owner-index page hashes. Six flattened contents pages
provided 133 candidate numbered entries. A unique independently matching
body heading existed for 105; 99 had exact matching numbered heading text
in both the existing bounded TOC and target-body windows (including printed
page in TOC). Only those 99 are navigable. Printed-to-physical offset varies;
no constant page offset was assumed. Ten chapter-level candidates yielded
only one strict independent match, so chapter coverage is not claimed.

The known project papers matched 25 of 26 original PDF editions. One exact
article had 23 usable embedded PDF outline entries; only 10 matched exact
destination-page text in existing authorized windows. These are not included
in the current TOC-based runtime: a separate pinned embedded-outline basis
would be needed. Other 24 originals had no embedded outline. Thus the
current verified structural index is one book, partial, not a complete table
of contents or all-source navigation. Source text and heading data remain
local; no private source IDs, bodies or heading titles are committed here.

Local structural heading-label target-page proxy on eight broad queries,
five candidate windows each: ordinary BM25 aggregate target-page hits 3,
additive section retrieval 16. For role assignment, 0 to 5; role-based
collaboration, 1 to 5; group assignment, 0 to 3. One role-negotiation
query regressed 1 to 0 and some queries had no matching verified heading
oracle, so navigation is additive, never replaces ordinary evidence search.
This is source-structure localization, not semantic answer accuracy or
proof of an exhaustive model taxonomy.

Native synthetic TLS/official SDK checks: ten verified fixture sections,
six operations including two direct exact TOC/body evidence fetches, partial
grant non-disclosure, wrong-source empty and terminal-page empty. Native
real full local corpus with synthetic recipient and no external AI:
five successful tools including actual book section navigation and exact
linked physical page fetch, zero allowance anomaly, 620ms total wall,
141MiB process peak. Structural index startup adds about 260ms. Existing
identity, quotas, release digest and source URLs are unchanged.
