# Reviewed local manifest cache benchmark preregistration

Synthetic PDFs only. Compare identical service and exact BM25 search/fetch
using current repository with cache disabled versus one bounded, private,
immutable validated excerpt cache. Both must reread the reviewed manifest,
live grants and exact selected PDF bytes/hashes every request. Change of
grant invalidates the cache; direct fetch and DOI scope must not read other
sources; no external route, no change of caps. No indexing or model.

Fixed sizes: 30 rows / 6 sources, 100 / 10, 500 / 26; one generated page
per item. Four repeated mixed rounds in alternating AB/BA order on same
fixture per size: broad lexical repeated twice, exact-source DOI query,
direct known item fetch, and absent term query. Independently initialize
each repository once; report initial construction separately. Compare
every response exactly and report medians by operation and all operations;
small sample, not p95 or production estimate. Count full PDF reads and
PDF parses instrumented outside measured actual query logic. Use one
serial process, no model/Docker and no high-memory dependencies.

Promotion threshold: 100 and 500-row broad search median at least 30%
faster than baseline, all compared outputs exactly equal, same caps and
negative security checks pass (withdrawal, altered source and metadata,
same-size/same-timestamp changed bytes, capability isolation, no cross
source fetch reads). If not, preserve baseline default. Existing cache-free
schema and loader remain available. These are tiny synthetic sources; no
claim for large scanned or complex PDFs, 1,687 rows, concurrency, real
academic retrieval accuracy, or hosted service.
