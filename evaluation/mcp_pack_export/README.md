# M2: Read-only exact pack export, independent CLI and SDK validation

This evaluation creates a new SCRAM-authenticated loopback-only native PostgreSQL
16/pgvector cluster and an explicitly named candidate database/owner/reader using
the existing H1 preflight names and policy marker. The reader has
`default_transaction_read_only=on`, no database/schema create, no temp, no DML,
and only SELECT on the five F1 relations and operator-state relation. Owner
mutations are test-only and explicitly use the operator transaction advisory
lock when simulating generation/revocation. No real database, private corpus,
model, Docker, issuer, or public endpoint is accessed.

The fixture contains two previously approved CC BY J3 exact excerpts from the
frozen E2 corpus; the J3 loader verifies the pinned corpus, document and exact
excerpt hashes. It includes one fictional HTTPS/page-anchored approved item with
unapproved neighboring text outside the licensed slice, plus deliberately
ungranted, withdrawn, stale, unlicensed, legacy loopback and missing-page-anchor
synthetic rows. Only the exact three selected eligible items can enter a pack.
The temporary DB, plans, approved pack and copied data are cleaned up on exit;
receipts retain only identifiers, hashes, counts, and flags, no passages.

Tested real CLI path: dry-run creates a private plan but does not write output,
SHA binds exact request/target/raw bytes/output path/recipient/consumer,
generation, review time and exact evidence identity. The fresh plan UUID4 makes
two independent plan digests distinct. Wrong digest, switched plan, missing
approval or acknowledgement, changed request/target/destination, stale plan
(expiry simulated by an aged fixture), changed edition/hash/source/page/locator,
duplicate/unknown ID, another/ungranted/multiple recipient, mixed denied items,
32-item bound, oversized request, and legacy URL/no page-anchor all fail closed.
Existing plan/output, symlinks and nonprivate directory are rejected. Reader
refuses operator-password presence, missing state SELECT and unsafe state
UPDATE privilege; concurrent held exclusive H1 lock prevents unbounded export.
An altered excerpt, including one with unchanged generation, cannot pass the
current exact identity check. A generation change forces re-review even if the
selected text stays unchanged.

Successful export is a new 0600 file and its digest must match reviewed plan.
The real official MCP SDK launches the existing local stdio server with that
file and principal, verifies all three exact listings and fetched
content-derived IDs, complete citation metadata and content hashes; wrong
principal cannot fetch or search. A database grant withdrawal between review
and export prevents a new copy and new dry-run. The previously exported file
remains readable by the previously authorized local principal even after remote
withdrawal: the snapshot was explicitly acknowledged as **not remotely
revocable**. No claim of a single-use bearer token, owner-independent signature,
or automatic revocation of copies.

Reproduction on an isolated authorized cloud Linux environment (native PG
installed in the project evaluation folder):

```sh
mkdir -p evaluation/mcp_pack_export/.work
PYTHONPATH=backend ../.venv/bin/python -B evaluation/mcp_pack_export/run.py \
  --pg-bin "$(realpath ../pg/bin)" \
  --scratch "$(realpath evaluation/mcp_pack_export/.work)" \
  --licensed-folder "$(realpath ../e2-frozen)" \
  --receipt evaluation/mcp_pack_export/observed-replay.json
```

The caller selects the already rights-reviewed E2 frozen folder; the helper
does not fetch any source. This is Linux native producer validation; the
resulting pack format may be consumed by portable stdio, but the exporter
requires POSIX private-path semantics and does not claim Windows ACL support.

## Publication-failure receipts

The CLI tracks **this invocation's** atomic link operation; destination existence
alone cannot prove it wrote a file. The original success schema and ordinary
denial `{"status":"unavailable-or-unapproved","snapshot_written":false}` remain
unchanged, including a pre-existing destination or an atomic link race lost to
another publisher. During exceptional closure:

| Status | Meaning |
|---|---|
| `published-cleanup-uncertain` | The atomic link returned successfully, but subsequent filesystem or broker/transaction closure failed. For an export, `snapshot_written:true` means this invocation published the snapshot; for a dry-run, `plan_written:true` and `snapshot_written:false`. |
| `publication-outcome-uncertain` | An unexpected failure/interruption occurred during the link operation, before success was recorded. For an export, `snapshot_written:null`; for a dry-run, `plan_written:null`. This is intentionally not a success or a denial. |
| `staging-cleanup-uncertain` | Final link did not complete (or was never attempted), but removal of the private temporary staging file failed. For an export, `snapshot_written:false`. |

All exceptional publication receipts are nonzero exits (130 for an interruption)
and disclose only fixed status, publication flags, optional expected staged file
SHA-256, temporary cleanup uncertainty, and the export's irreversible-copy
warning. The expected hash is not verification of the destination's current
bytes. A known successful link does not guarantee that the destination still
exists or that subsequent storage/transaction cleanup succeeded. No exception
message, passage, credential, or filesystem path is emitted. The tool does not
delete or overwrite a final destination to roll back publication.

**Operator action:** on any exceptional publication receipt, stop automated retry.
Inspect only the operator-selected private directory and expected destination,
verify its SHA-256 against `expected_file_sha256` when provided, and review any
lingering private staging file before deciding how to handle it. Do not treat
an uncertain receipt as permission to overwrite or delete a file. If the
application needs a new export, start a fresh reviewed plan and choose a new
destination; an already disclosed snapshot cannot be recalled. There is no
claim of crash durability beyond the file fsync and atomic no-overwrite link.

Independent functional fault injection uses a mocked read-only broker and actual
private filesystem, not a fake PostgreSQL integration. It tests post-link broker
closure for export and dry-run, prepublication broker failure, fsync/staging
cleanup errors, unexpected link failure before and after the actual link, lost
atomic race, pre-existing output, keyboard interruption, and distinct UUID4
plans at the same fixed integer second. Reproduce:
```sh
PYTHONPATH=backend ../.venv/bin/python -B -m pytest -q -p no:cacheprovider \
  evaluation/mcp_pack_export/test_publication.py
```

The original native acceptance receipt `observed.json` is preserved. The
unchanged 45-check harness is rerun against the final publication-status core;
`observed-final.json` records that rerun, and `publication-faults.json` records
the independently executed unit cases and final source digests. Neither
fault injection nor native regression writes to a real user destination.
