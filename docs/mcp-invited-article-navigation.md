# Verified article-layout section navigation

The prior book-only structure index is extended by a separate local,
hash-pinned metadata sidecar derived from the exact original article PDFs.
The offline builder uses the existing local PDF layout parser, not a new
generation model. It requires an explicit numbered heading, corroborating
standalone font/typography signal, exact heading number/title in an existing
authorized physical-page evidence window, a verified 1/2/3 top-level
numbering sequence, unique section numbers, monotonic physical/layout order,
and a verified parent for accepted subsections. Ambiguous/conflicting
numbering styles are held rather than inferred from typography alone.

All 25 original article editions were independently matched by file SHA.
169 numbered layout candidates yielded 143 exact current release-window
matches and 131 accepted section records across 21 articles. Four articles
were held. Combined with the existing 99 independently matched book TOC
records, the partial navigable structure covers 230 records across 22 of the
26 original documents. Article records use the verification basis
`numbered_layout_exact_body`; their printed page and TOC evidence are
explicitly null, not invented. Source title/DOI and physical heading
evidence remain in the exact recipient-scoped release.

The local sidecar is about 39 KB, exact-release-hash bound and private.
It is not embedded in GitHub or the runtime package. The optional config
pins it by SHA and validates every record against the current exact
authorized evidence ID, title, edition and page before use. Configuration
has the same release/invitation authority and does not alter grants.
For future release rotation, use the appropriate base config without the
old release-bound sidecar; rebuild and revalidate after rotation. Current
runtime does not need the PDF parser once the sidecar has been built.

Six structural heading-label source/page proxy queries at a fixed
five-candidate budget (related work, methods/algorithms, experiments,
conclusions, introduction/problem and group assignment methodology):
ordinary BM25 0 matched article structural target pages; additive article
navigation 25 total. This is a heading-location diagnostic from independently
extracted source layout, not human-verified answer correctness or complete
paper structure. Ordinary content retrieval may still answer questions
without selecting a heading-bearing passage.

Synthetic native actual TLS SDK tests: 13 sections (10 book,3 article),
eight tool calls, three exact heading/TOC fetches, altered title rejected,
partial scope denied, wrong-source empty, terminal page empty. Real full
local corpus isolated synthetic SDK seven successful tools including actual
book and article navigation and exact fetch, zero allowance anomalies,
1.02s wall, process peak142MiB, no external calls or real invite quota.
No source bodies, private heading titles or recipient identity in GitHub.
