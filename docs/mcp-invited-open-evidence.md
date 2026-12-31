# E-CARGO invited open-evidence release candidate

**Status 2026-12-31: built and actually tested in isolated Linux cloud; not
activated for the two real invited accounts.** The existing Windows metadata
pilot, its Cloudflare Access app/tunnel, owner's separate private MCP, and
websites were not modified. No model/API calls, extra costs or original
26-document private corpus access.

## What it contains

Five independently reacquired publisher PDFs, exact historical VoR digests,
140 physical pages. The publisher author copyright/CC BY notice and same
DOI's Crossref VoR CC BY 4.0 deposit were independently checked. The updated
35-page AGRA 2026-10-25 version is exact; an older 34-page official version was
not substituted. All evidence uses patched pypdf 7.2.0, 215 exact unique
normalized same-page spans (66,584 Unicode chars), individually drawn from the
prior author-prose screening metadata and additionally screened for complete
boundaries, math/captions/quoted or third-party material, names/contact info
and length. 100 historical spans held. Source attribution, DOI, license URL,
edition SHA-256, physical page, exact normalized range, source URL and
passage identity are pinned; no full PDF in the kit. Some source URLs may
resolve to a later publisher edition; SHA-256 and the physical page refer
to the pinned edition only. Source review is AI-assisted, not a legal opinion
or independent human review. The license is not an operator's grant to an
actual recipient or AI host; preserve the recipient's CC BY rights and
attribution, do not claim these authors endorse the platform.

See [source pins](../evaluation/mcp_invited_open_evidence/sources.json) and
[release receipt](../evaluation/mcp_invited_open_evidence/release-receipt.json).
The actual candidate release contains only independently reviewed open
author prose. Do not put publisher PDF bytes or excerpt bodies in Git.
The release is not the whole private research collection and cannot answer
all E-CARGO questions.

## Operator preflight and explicit activation (not yet authorized for live)

Do not use this procedure while Windows is shut down. Keep existing local
pilot untouched until owner specifically approves these public-source
excerpts for the exact invitee and intended host. Confirm both invitee OAuth
bindings and requested scope. No user needs the owner's LLM API key.
Use a separately reviewed source checkout/kit and a Python 3.12 environment
with the existing runtime dependencies. Existing Windows metadata-only
launcher intentionally refuses a nonempty release. Do not replace or bypass
it; a new operator-controlled invocation is required for the changed config.
Linux x86_64 install lock in the kit is not a Windows wheel lock.

Let STATE be the existing *independent invited* private state directory, not
the owner-only private-index directory. Copy the verified candidate
`release.json` into a fresh file `release-open-302ec99c.json` under STATE,
with private owner-only ACL/DAC. Check SHA exactly
`302ec99c0b72a8c3ab9e1b33db1d8cb904ae5aceece25cf7dbb5096a1e37dc63`.
Do not copy config, credentials, receipt, or user database out of STATE.
Set PYTHONPATH to the candidate's `backend`. In a terminal with the
candidate's pinned runtime (paths below are illustrative placeholders):

```
python -B -m app.evidence.invited_release_rotation --current STATE/config.json --target STATE/config-open.json stage --release STATE/release-open-302ec99c.json --release-sha256 302ec99c0b72a8c3ab9e1b33db1d8cb904ae5aceece25cf7dbb5096a1e37dc63
```

This creates an immutable additional config; it does not activate it.
Then stop the dedicated invited origin using its verified existing process
identity (do not stop another service). Do not run two origins. The plan
reports body pack hash, scope/discovery rows to withdraw and a state digest.
Record the exact review reference and digest:

```
python -B -m app.evidence.invited_release_rotation --current STATE/config.json --target STATE/config-open.json plan --review OWNER-APPROVED-REVIEW-ID
python -B -m app.evidence.invited_release_rotation --current STATE/config.json --target STATE/config-open.json apply --review OWNER-APPROVED-REVIEW-ID --expect-plan-sha256 EXACT-PLAN-DIGEST --confirm "ROTATE INVITED RELEASE"
```

The operation refuses a listening origin port, changed config/hash,
wrong deployment or stale state. One SQLite transaction switches authority,
withdraws all prior scopes and unfetched discoveries, and preserves original
identities, expiry, revocations, all usage counters and fetched-ID replay
history. Old config can no longer use that DB. Neither invitation is
automatically granted evidence. The same catalogue, issuer, audience,
TLS material, hostname, loopback port, and database remain pinned; no
Cloudflare route change is needed. The legacy metadata startup remains
untouched, and would fail against rotated state rather than silently start.

After successful plan/apply, start only the separately reviewed origin:

```
python -B -m app.evidence.invited_cf_access --config STATE/config-open.json --enable-invited-origin serve
```

If the existing independent route has been stopped, restore its existing
tunnel by verified existing process configuration, without creating new
routes or changing source scope. Verify certificate validity and real
anonymous denial and OAuth discovery. A real recipient must sign in themselves.
Until explicit per-user scope review, search must return no evidence.

After the exact permitted recipient's verified subject is present, and only
with owner approval for that recipient and safe source scope, run the existing
`scope` CLI on `config-open.json`, giving exact evidence IDs from the
release receipt and explicit review. Use the actual account in the private
terminal, not a public README. Fetch remains discovery-gated and budgeted
(12 fetch attempts/6,240 characters per seven-day invite). No body access or
new grants are implicit; revoked/expired invitees cannot enroll.

## Rollback, no counter restoration

Stop the new origin. Use the **same current DB**, reverse the config pair
with a new review and fresh plan, then apply the reverse plan. Do not restore
an old database snapshot; that could resurrect access or refill the budget.
All scope rows and unfetched discoveries are cleared again; fetched IDs and
counts remain. The metadata-only config can be restarted through its
existing launcher after readback and the expiry checks. If a process crashes
during transition, old or new authority is committed atomically; inspect the
shared DB authority, never restore or recreate it to force a match.

## Verified local results

Two independent release builds byte-identical. Actual local TLS/official MCP
SDK test with independently built public evidence: 26 tool attempts, 23
operator CLI subprocesses, 3 raw HTTP 401 controls, 5 DOI scoped exact
text/physical page/edition/SHA fetches. Tested no implicit grants,
cross-recipient isolation, wrong hashes/authority, stale-plan denial, live
listener denial, same-session scope withdrawal/revocation, old-config
refusal after rotation, rollback preserving counters/identity/revocation,
and replay denial after reactivation. The mock signed identities are not
the actual invited accounts or a real Cloudflare login.

[Wire receipt](../evaluation/mcp_invited_open_evidence/wire-observed.json).
67 frozen historical diagnostic questions across E2, E3, P1, three arms,
201 rank/pack rows exactly repeat across two builds/runs, not independent
samples. Baseline BM25 remains selected because body-only fusion shows no
consistent complete evidence benefit. See [protocol](../evaluation/mcp_invited_open_evidence/PROTOCOL.md).
Question relevance and answers are not expert/human validated, no model generation.
