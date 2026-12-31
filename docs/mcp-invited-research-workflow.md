# Invited full-corpus research workflow

An actual host reported generic INVALID_ARGUMENT after repeated retrieval.
The local aggregate showed the existing 12-fetch allowance was exhausted;
the evidence was present and search worked. This change adds fixed error
reasons (FETCH_LIMIT_REACHED, CHARACTER_LIMIT_REACHED, ALREADY_FETCHED,
EVIDENCE_UNAVAILABLE) for the recipient-limited profile and a read-only
usage tool. Exhausted/replayed/invalid transfers are not charged as successful
fetches; same-user previously fetched receipts can still be opened, but the
MCP does not replay the body indefinitely. Existing public-only tool surface
and debit contract remain unchanged.

Per-invite limits can be updated only via an explicit exact-recipient review
and confirmation, with current counts and expiry preserved; default caps
remain 30 searches, 12 fetches, 6,240 characters and 100 metadata operations.
The bounded optional approval ceiling is 100 searches, 60 fetches, 31,200
characters (520 per excerpt) and unchanged metadata. No automatic expansion
or renewal, no new recipient, no reset, no public/full-PDF access. Rotation
digests now bind overrides as well as existing identities and counters.

Because formal model variants may be distributed across many source sections,
the full-recipient profile now supports generic acronym candidate discovery
and diversified grouped search (at most four independently charged queries,
five unique candidates total). Candidate labels are derived solely from
authorized excerpt occurrences; repeated labels and corpus page counts are
NOT a validated taxonomy or evidence of a claim. The host fetches relevant
passages and distinguishes formal models, variants and potential OCR aliases.
No domain-specific answer or acronym list is hardcoded. Existing search and
fetch argument/result schemas are retained. New tools can require host
refresh/rescan.

Local diagnostic on the actual pinned corpus, with no external generation:
13 single-acronym queries improved exact top-five occurrence count 55/65
to 65/65. For broad requests, four targeted subqueries under the same
five-window evidence budget increased repeated book-family label coverage
from 2 to 6 (GRA), 1 to 3 (GMRA) and 0 to 1 (RBC). These are occurrence
and candidate diversity diagnostics, not gold answer accuracy or exhaustive
taxonomy. Median single-label candidate retrieval was 523 ms.

Synthetic native TLS/SDK checks verified typed usage, grouped candidates,
safe explicit error messages, exact-recipient limit override, unchanged
expiry/counters of other recipients, cross-user denial and inline receipt
integrity. No authorized real quota increase is implied by source deployment.
