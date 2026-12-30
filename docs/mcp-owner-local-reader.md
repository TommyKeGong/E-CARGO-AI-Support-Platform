# Owner-only local full-library reader

This is the user's local full-paper retrieval entry, not a ChatGPT/Codex-host
connector or public MCP server. The existing local private index remains
read-only and includes all 26 original documented editions (714 physical
pages, 1650 currently extracted passages). Exact indexed page locators are
provided; OCR/formula fidelity should be checked against the original PDF.
No model, network API, external evidence grant, Docker, or server is required.

## Test on Windows

Double-click Start-Full-Library.cmd in your MCP-Owner-Local-Reader results
folder. Type LOCAL ONLY, then ask a topic in English or an exact DOI. The
console displays up to five relevant passage titles and physical page
numbers. Type a result number to read the original retrieved passage, its
DOI, exact locator and edition SHA-256. Enter returns to search. /list shows
all 26 source names and DOI links as identifiers; /quit closes the private
session. Do not paste private excerpts into an external service.

Try:
- role based collaboration
- group role assignment
- 10.1002/9781119693123
- /list

The implementation calls official MCP search/fetch via an in-process client
only and adds a process-local socket audit guard. Redirected noninteractive
I/O is refused; explicit owner confirmation precedes opening the snapshot.
No external stdio/HTTP service, transcript file, automatic model call or API
key. The special /audit switch returns only counts and control results,
not document excerpts. The exact private snapshot digest is verified on
every new session; changed or missing snapshots are refused.

The terminal UI is meant for owner-controlled local display. It is not an
AI Q&A interface, not a secure OS sandbox, and not a proof that remote AI
hosts can access the full corpus. The four explicitly authorized external
CC BY excerpts and separately packaged public bibliography service stay
unchanged.

## Actual acceptance

The exact Windows launcher /audit completed against the actual local
corpus: 26/26 DOI queries, 130 listing identities, 26 exact fetches and
citation display fields, 54 actual official SDK calls, absent DOI refused,
arbitrary external principal refused, immediate process capability
revocation, terminal control sanitization, process network resolution
refused, no redirected I/O, wrong snapshot hash denied. 0 real article text
export and 0 model calls. Interactive output was not captured externally;
there is no fake natural-language quality claim.

The new canonical remote nonempty SQL service still awaits an independent
native PostgreSQL/pgvector trial. The cloud workspace had neither native
postgres/pg_ctl nor pgvector binaries; we did not pretend SQLite or a
mock requalification was an actual SQL acceptance. Public metadata-only
remote mode is separately qualified. Real external host account, canonical
HTTPS/domain, OAuth issuer and independently reviewed recipient-specific
publication rights remain gating dependencies.