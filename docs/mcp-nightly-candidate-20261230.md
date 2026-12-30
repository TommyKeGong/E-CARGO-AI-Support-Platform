# December 30 MCP independent-branch candidate

This is a development candidate following the original NewMCP source
checkpoint `da5afc9abb062eaf6a17812cf612527b3e21ecf1`.
It is not a production deployment, and does not replace the existing
Research Copilot website, installed launchers, or previous frozen artifacts.

## What the candidate provides

- Reviewed local-only PDF manifest and explicit grant lifecycle: operator
  inspect/plan/apply/withdraw, version/hash/locator checks and stale-ID denial.
  The starter generates fictional inputs and initially empty grants.
- Distinct reviewed fictional STDIO host mode, with separately approved
  external transfer. A prior real signed-in Codex CLI test used three
  fictional sources; the backend did not run a model. This is not proof
  of ChatGPT web connectivity or real-corpus answer quality.
- Separate fictional QA-controller candidate with exact fetched-only citation
  checks; the scripted model tests and deterministic HTTP stub are not real
  natural-language accuracy measurements. The local HTTP client now refuses
  ambiguous, duplicated or malformed response lengths and mixed framing.
- Native SQL scoped evidence, explicit separate operator approval and
  recipient-based authorization. The local-only preflight does not export
  to a host, nor claim equivalent IDs across PDF and SQL representations.
- Optional reviewed 32-source candidate profile (default 20 unchanged).
  The candidate accepted an explicitly approved 20+6 fictional-source
  catalog in one SQL target; prior revocation persisted through rotation.
  No real-corpus grants, deployment profile, or original corpus cap changed.
- The separate source-review inventory is a metadata review queue, not
  publication permission or an automatic grant.

## Clean regression

The explicit offline runner is
`scripts/run_mcp_nightly_regression.py`. Use a dedicated Linux x86_64
CPython 3.12 virtual environment; the verified exact dependency and wheel
metadata inventory is in
[`evaluation/mcp_local_paper_manual/m16-linux-audit-wheel-inventory.json`](../evaluation/mcp_local_paper_manual/m16-linux-audit-wheel-inventory.json).
The 33 runtime and six test-tool wheels were matched independently to
their public release metadata, and a clean isolated environment installed
them offline with hash enforcement together with the exact historical
local-core source reconstruction. Pip dependency check passed. The
[requirements lock](../evaluation/mcp_local_paper_manual/m16-linux-audit-requirements.txt)
records the actual Linux artifact digests; it is not an online installer or
a cross-platform dependency lock. Obtain the audited historical core
wheel or reconstruct its exact bytes separately; the source and archived
Windows wheel are separately identified in the portable setup instructions.
No third-party binaries are included here. To recreate the audit
environment, acquire the exact Linux wheel files independently (never
substitute versions), put the separately verified 18,229-byte local
core reconstruction in the wheelhouse, then:

```sh
grep -v '^ecargo-evidence-local==' evaluation/mcp_local_paper_manual/m16-linux-audit-requirements.txt > /tmp/mcp-pypi-only.txt
python3.12 -m pip --isolated download --index-url https://pypi.org/simple --only-binary=:all: --no-deps --require-hashes -r /tmp/mcp-pypi-only.txt --dest /tmp/mcp-audit-wheels
python3.12 -m venv /tmp/mcp-audit-new-venv
/tmp/mcp-audit-new-venv/bin/python -m pip --isolated install --no-index --only-binary=:all: --require-hashes --find-links /tmp/mcp-audit-wheels -r evaluation/mcp_local_paper_manual/m16-linux-audit-requirements.txt
/tmp/mcp-audit-new-venv/bin/python -m pip check
```

The install will refuse if the separately obtained core wheel is
missing or has a different digest. This is an audit environment, not a
new deployment package.

From the checkout, with the dedicated environment activated:

```sh
python -B scripts/run_mcp_nightly_regression.py --scope full --out /tmp/mcp-regression-new.json
```

The runner sanitizes the child environment and limits execution to the
listed fictional tests, with no production DB/provider credentials,
model, network download, or real source corpus. Native database
qualification is separate. Real-paper manual tests, real Codex/model calls,
production RAG or frontend tests, historical archive rebuild/acceptance,
and unlisted older evaluation harnesses are intentionally excluded.
In the isolated Linux test environment the
core suite passed 124 tests plus 27 subtests; 11 other suites passed 80
tests plus 103 subtests, with one Unix-socket test skipped due to the
environment's AF_UNIX restriction. The standalone local suite passed
101 tests. The actual full direct runner then passed 305 of 306 cases
(1 skip), 130 subtests, 13 groups. [Exact aggregate runner receipt](../evaluation/mcp_local_paper_manual/m16-clean-runner-observed.json) and [audit inventory](../evaluation/mcp_local_paper_manual/m16-audit-observed.json). Pytest reported the two optional asyncio configuration
warnings because this run does not install the plugin. The changed
backend evidence files passed scoped configured Ruff checks and format;
the broader evaluation scripts passed F-class checks, with remaining
120 style-only warnings (92 line length, 17 import ordering, nine
multiple statements, one each E713/E731), rather than mass reformatted.
This limited snapshot/diff scan found no candidate-added private key,
common token/credential assignment or personal absolute path patterns,
no added document/model/binary archive, and no tracked JSON evidence-
text field longer than 200 characters under the checked key set. It is
not a full legal, vulnerability, or secret audit of all history.

Separate disposable PostgreSQL 16.16 and pgvector 0.8.7 test receipts:
[SQL handoff](../evaluation/mcp_local_paper_manual/m16-sql-handoff-regression.json)
and [wide-profile](../evaluation/mcp_local_paper_manual/m16-wide-profile-regression.json).
These are 19 checks, 5 CLI and 16 actual SDK calls; and 37 checks,
19 CLI and 114 actual SDK calls respectively. All clusters stopped.
These are synthetic engineering checks, not academic answer scores.

## Frozen artifact and remote status

The historical Windows portable fictional-host source ZIP remains
`ecargo-reviewed-fictional-host-v1-9bfbc34f28c8.zip`, source commit
`9bfbc34f28c87486fe3583448a329748d9af76f5`,
94,740 bytes, SHA-256
`dfe2b7cab1bd56ec720b6a2f760ca2158d85c355b0ba9bed245ad0362248487a`.
Its Windows setup was independently hash-installed previously; newer
source changes are not included and the artifact has not been rebuilt.
The new response-framing fix pertains to the separate QA path and does
not change that portable external host entrypoint.

The earlier remote pilot Git bundle independently verified commit
`38e422a9789318849b1a5ab6f29403e8f061042b` against its exact prerequisite
`b01991bf9cc605e559b7c139715a72633c1fdc4d`. The bundle is 15,309
bytes, SHA-256
`98a2394a82c7419c5e354e2da1fb7e63d391d12cbc6687c642e7e724522aba91`.
Its seven focused loopback TLS/mock issuer/in-memory/SQL compile tests
passed independently. It contains separate canonical HTTPS origin,
loopback listener, strict origin/peer checks, a fixed client and
reader, and two explicitly allowlisted evidence IDs. It remains
separate from this candidate; the bundle alone does not include later
native PostgreSQL runtime harness/receipt and fixture changes.
No public DNS or TLS endpoint, real issuer, eligible ChatGPT web host,
real external material permission or recipient provisioning has been
verified.

## Release decisions

| Gate | State |
| --- | --- |
| Existing core protocol and nightly synthetic regressions | Pass (one environment-specific Unix socket skip) |
| Native SQL candidate behavior | Pass on disposable Linux PG, fictional only |
| Historical artifact and actual local Codex own-AI test | Previous observed success, fictional only |
| Real paper editions, approved excerpts and recipient rights | Review required; no implied approvals |
| Candidate 32-source configuration | Opt-in only; no real adoption |
| Existing protected remote pilot candidate | Bundle verified, independent limited suite passed, not integrated or deployed |
| Actual ChatGPT web and public gateway | Not verified |
| Real model comparative answer quality | Not evaluated |
| Production site update | Not done |

The next practical engineering step is to reconcile the earlier remote
pilot's exact tracked and uncommitted native harness files, test a
separate protected-endpoint candidate on isolated native SQL with
fictional grants, and only then arrange an approved remote issuer,
DNS/TLS gateway and eligible host. The operator must independently
review real editions, spans and recipients before actual scholarly
material can be admitted.
