# Optional invited-origin response counters

Private operator-only diagnostics; not enabled in the existing live pilot.
A Google/Cloudflare session binding is **not** proof of successful MCP
retrieval. Existing lifetime allowance counters count charged attempts,
including some denied/no-hit calls. They must not be reported as deliveries.

The new local aggregate counters record successful **nonempty** publication
discover/describe, evidence search, and fetched body responses inside the
same SQLite transaction as existing authorization/budget updates. They count
server-side response commits, not successful client receipt, model use, human
evaluation, or unique individual humans. The only per-invitation stored
information is the existing internal invitation ID and four integer totals;
the read-only summary discloses only aggregate totals, counts of invitations
with any matching response type, and tracking start time. No query/content,
IP, user agent, identity, subject, token, provider, or release text is logged
by this feature. Existing private invitation DB still has identity and
authorization records; never expose it or the summary endpoint publicly.

Existing databases and the current metadata pilot are unchanged. To activate
this optional improvement after explicit operator approval, first install this
tested new backend runtime code. Confirm the new runtime will continue to be
used; an older binary after upgrade cannot maintain these new counters.
Stop only the dedicated origin (not shared Windows services). Use the latest
authority-bound configuration:

```
python -B -m app.evidence.invited_usage --config PRIVATE/config.json summary
python -B -m app.evidence.invited_usage --config PRIVATE/config.json plan --review EXACT_APPROVAL_REFERENCE
python -B -m app.evidence.invited_usage --config PRIVATE/config.json enable --review EXACT_APPROVAL_REFERENCE --expect-plan-sha256 EXACT_PLAN --confirm "ENABLE INVITED COUNTERS"
python -B -m app.evidence.invited_usage --config PRIVATE/config.json summary
```

The plan binds existing invitation/allowance/scope state and configuration;
a live listener, stale plan, wrong approval or repeat enable is refused.
The enable transaction adds two tables only: no access, expiry, grants,
budget or history is modified; zero counters start at activation. Never
backfill old attempts as deliveries. This separate task need not be coupled
to the B evidence pack or any actual invitee permission. Release rotations
retain the epoch and counters; use the forward-compatible runtime even on
body/catalog rollback. Summary remains local/admin, not part of MCP tools.

Real local TLS tests used B public evidence and two synthetic identities:
old-format DB first, pre-enable prior metadata calls, exact plan + denial
controls, both types of metadata call with matches and no hits, scoped
search and exact body fetch, replay denial, cross-principal no-hit and
denied fetch, revocation401, reopen and release rollback. This does not
constitute actual invitee OAuth or model integration. A nonempty result
alone does not prove an answer is correct.
