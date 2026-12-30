# Reviewed local manifest scale audit (December 30)

The manifest service was repeatedly extracting physical PDF pages and
revalidating the same exact excerpt pack, even during repeated queries
within one unchanged grant snapshot. It already groups PDFs by source
within one request and scopes direct fetch and DOI/ISBN searches. Do not
replace these security checks with mtime-based trust.

The bounded in-process candidate caches only immutable validated excerpt
releases obtained from the exact current grant snapshot. Every operation
rereads the confirmed manifest and live grant file, filters the requested
scope, reads the exact selected source file bytes with existing path,
identity/stability and size checks, and recomputes full source SHA-256.
No PDF or raw page text is held in this cache. On changed grants or an
error, discard the old snapshot; no stale ID may be returned by the next
call. A new subset requires extraction if not already cached. Results keep
the original source grouping/order. The private capability is still required.
This is not secure memory erasure, and a concurrent change after the final
verified snapshot or evidence already delivered cannot be recalled. Cache
contains at most the 500 reviewed rows, not an unbounded query history.
Retain cache_validated=False for comparison and debugging.

Predeclared synthetic one-page-per-item workloads used unchanged BM25 and
search/fetch sequence. Four alternating AB/BA rounds per size, 60 paired
exactly identical responses, no generation, one serial process:

| Synthetic rows / sources | Broad baseline ms | Broad cached ms | PDF parses baseline / cached | PDF reads |
| --- | ---: | ---: | ---: | ---: |
| 30 / 6 | 37.54 | 21.15 | 80 / 6 | 80 / 80 |
| 100 / 10 | 82.33 | 37.52 | 128 / 10 | 128 / 128 |
| 500 / 26 | 318.09 | 95.65 | 320 / 26 | 320 / 320 |

At 500, broad median decreased 69.9%, and all-operation median 309.18
to 92.54 ms. At 100, broad improvement was 54.4%; both beat 30% promotion
gate. The benchmark instrumented real reads/parses and performed actual
EvidenceService BM25 and fetch, not model generation. These are tiny
deterministic synthetic PDFs (500 build is 212,684 bytes total), not
production-size academic documents. No p95, memory reduction, concurrency,
remote-serving capacity, real corpus accuracy or actual 1,687-row support
is established.

Before promotion, candidate and baseline regression runs: 27/27 tests,
then 60/60 integrated regressions in 118.608s with cache enabled by default,
including operator grants, starter, QA candidate with scripted model doubles
and separate fictional host. This includes 47 starter CLI / 15 SDK from JSON
receipts, 88 QA SDK / 50 scripted model calls / 3 QA CLI, and 24 separate host
subprocess SDK / 23 CLI. The cache-specific tests included actual SDK, including actual
in-process SDK, warm withdrawal/regrant, same-size/same-mtime altered PDF,
wrong capability, invalid grant, manifest modification, direct-only source
reads, exact ordering, and existing strict corpus rules. Existing local
candidate limit remains 32 sources, 500 excerpts, 16 MiB single PDF,
64 MiB selected PDFs and 512 KiB manifest/grants. The installed pack
parser independently caps 128 sources, 500 items, and 4 MiB encoded pack bytes. A 1,687-row academic corpus
cannot simply use this exact reviewed local manifest as one pack. Use
the production-neutral SQL evidence service with authorized bounded
candidate retrieval and independent load/rights review; do not just
raise these local caps.

This optimization is local-only. The fixed portable fictional host has
three eligible excerpts, does not reuse the local-only cache, and must
never expand real external transfer automatically. No current deployed
site or past source bundle was changed. No real PDF, Qwen, Docker or paid
API use.
