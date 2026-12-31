# Full-recipient retrieval completeness and capacity

The broad model-family discovery tool now includes an exact protected evidence
candidate (ID, title, physical page, DOI/ISBN) for each repeated written acronym.
The selection uses nearby generic expansion/definition cues, not predefined
E-CARGO names or asserted definitions. Each candidate still requires separate
authorized Fetch to read text and support a claim. Term pages expose total
candidate count, explicit truncation, and a deterministic continuation offset.
No body is returned by discovery, no corpus statistic comes from unauthorized
rows, and evidence URLs use the same protected excerpt-only receipt.

Local full-corpus diagnostics on the actual pinned 6,784-entry release:
GRA had 42 repeated written candidates, first page 30 + next page 12, all
42 exact linked term occurrences and locators, with deterministic identical
repeat page. GMRA 7 and RBC 1 candidates also had exact linked evidence.
Under a fixed five-window evaluation budget, repeated book-label coverage
for GRA improved 2 single-search -> 6 grouped-search -> 7 linked candidates;
GMRA 1 -> 3 -> 3, RBC 0 -> 1 -> 1 (latter linked uses fewer than five
windows where no further label candidate exists). These are occurrence and
source-link diagnostics, NOT a verified formal taxonomy, semantic answer
accuracy, or proof of completeness. Counts may include legitimate variants,
other terminology or OCR aliases.

An immutable scoped token cache avoids repeated full-corpus tokenization;
the IDF, ranking and candidate statistics still use only currently authorized
rows. Immutable evidence IDs cache their exact existing hash computation.
Local native full-ranked parity: 40 comparisons between uncached and cached
ordered results (15 full-scope, 25 restricted-scope), identical; additional
60 deterministic synthetic parity controls and changed-object ID checks passed.
Median pure rank time 260.6 to 15.5 ms, cache build approximately 260ms,
additional working set 29.3 MiB, process peak 146.5 MiB.

Native Windows loopback real TLS + official MCP SDK full-release capacity
(only synthetic identities, no real account/model/API): each session executes
one acronym search, four-query group and one exact bounded Fetch.

| Clients | Uncached successful | Cached successful | Uncached wall ms | Cached wall ms |
|---:|---:|---:|---:|---:|
| 1 | 1 | 1 | 1704 | 682 |
| 3 | 3 | 3 | 4839 | 1958 |
| 5 | 4 | 5 | 6782 | 2561 |
| 10 | 4 | 10 | 8895 | 5375 |

Cached 10-client burst: 30 successful tool calls, no HTTP 4xx/503, zero
quota anomalies, 1126ms median tool, 148.3MiB process peak. Uncached
contention returned 401 and 503 on some calls (cause not conclusively
attributed to any single layer), with no quota anomaly. All cached sessions
succeeded. Available host memory stayed above test guard; no Docker/Qwen
or paid resource. Native full-workflow regression separately passed 11
SDK tool calls, 13 HTTP controls and two exact inline receipt views including
direct source-linked candidate fetch and terminal pagination behavior.

This optimization preserves scoped invitation limits and identity, expiry,
receipt IDs, authorization and existing search/fetch schemas. New concept
metadata is additive and may require host refresh. No real source body,
recipient identity or exact private evidence ID is committed here.
