# Private full E-CARGO library MCP for the owner's signed-in Codex

## How to test on this Windows computer

Double-click Start-Own-Codex-Full-Library.cmd. Type APPROVE OWN CODEX.
Enter an English research question, for example:
- What is role coupling in E-CARGO?
- When is Group Multi-Role Assignment used?
- What is a process role?
Type /quit to exit.

This creates a new ephemeral Codex conversation for each question, using the
owner's existing signed-in ChatGPT account. It is retrieval-only on the MCP
side; that account generates the answer. No independent paid API key,
model/Docker startup, public server, or global Codex registry modification.
The previous four-excerpt native MCP remains unchanged. The 26 original
papers including the book are searchable; each new answer allows at most
six searches, four distinct fetched excerpts, 520 characters each and 2080
characters total, expires within 240 seconds, and grants are revoked when
the question completes or fails. Only IDs returned by search may be fetched;
exact owner index edition, page, locator and content hash are revalidated.
Source content is not logged in the project/results or published. This is
an owner-authorized local private trial, not a public corpus release or a
remote multi-user authorization system. The model may still choose
irrelevant citations; retrieval/citation receipt integrity is not semantic
correctness. If Windows available RAM is under 4 GiB, no model call is sent.
No automatic retries or additional providers.

## Verified real experiment, 2026-12-30

Seven previously defined English diagnostic turns were planned (three
monograph-theory questions, two application questions, one combined
cross-source question, one explicit absent DOI). The first five real
Codex-account model turns completed with CLI exit 0 (no separately billed
API key), four passed exact host trace and citation verification:

| ID | Model output status | Fetched target page | Cited target page |
|---|---|---|---|
| BQ01 | partial | no | no |
| BQ05 | answered | yes | yes |
| BQ06 | answered | yes | yes |
| LX3 | insufficient | yes | no |
| LX5 | unverified host trace | not graded | not graded |
| CROSS | not run; RAM 3.521 GiB | — | — |
| ABSENT | not run after RAM gate | — | — |

Four verified turns: 20 SDK calls, 15 exact fetched excerpt receipts
independently reconciled to original local source offsets/hashes, 7,800
characters, 3/4 expected pages fetched and 2/4 cited. LX3 retrieved its
target page but none of its two available reviewed anchors survived the
short excerpt selection; it honestly abstained. Old book gold is
page-only and questions were already exposed in local tests. No
independent semantic answer grade, no claim that all questions can be
answered correctly. LX5 had four matching fetched excerpts 2080
characters but an additional tool outcome caused strict trace rejection;
the whole turn is not accepted and no semantic grade assigned. Raw trace
was discarded; do not infer that the rejection is definitely a denied
fifth fetch or a disclosure. Explicit denial receipt verification was
added afterward and passed real local SDK controls. The remaining two
model trials were not sent due to memory pressure, not an unknown
failure. Five model attempts took 75.437 seconds in total, 26 observed
MCP tool calls, 19 matching fetched receipts and at most 9,880 characters
in the observed successful fetches, four accepted turns. No article
body or model answer transcripts in GitHub, Library or public service.

All 26 real sources passed the bounded local-scope audit, exact direct
DOI search and excerpt validation, independent actual STDIO quota,
wrong-recipient, unknown ID, fifth-fetch, and revocation checks. This
proves corpus searchability, not answer coverage for 26 separate works.
The user's own executable test entry was verified using its /audit
route and redirected interactive I/O refusal; actual model tests
used the same source bridge and runner, no permanent registration.

## Remaining deployment questions

Full source scope permission is specifically for this owner's signed-in
OpenAI Codex private research, not other users and not public
redistribution. Real protected canonical HTTPS/OAuth, actual compatible
external host and identity/issuer, deployment domain/hosting, and native
SQL qualification remain separate gates. Existing public metadata-only
package gives 26-work bibliographic discovery without evidence grants.
The private full-corpus source snapshot remains on the originating
device. Future remote per-recipient implementation requires separate
permission and a verified native database; do not publish the private
index or convert the current owner grant to public access. A stable
credential-free QR setup guide can remain independent of future AWS
hosting decisions.