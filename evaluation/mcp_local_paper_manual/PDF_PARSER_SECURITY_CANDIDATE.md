# Local PDF parser security and compatibility candidate

The M24 advisory audit identified [GHSA-vxwm-8m4v-3m2w / CVE-2026-150312](https://github.com/advisories/GHSA-vxwm-8m4v-3m2w)
(HIGH, 8.7) in the local 6.21.4 extraction path; fixed 7.2.0. Remote
Linux MCP package does not contain pypdf. This is a separate source/lock
candidate, not an upgrade to previously published portable ZIPs/wheels,
not a real-document authorization, and not a deployment.

## Isolated candidate

Use the newly pinned Linux CPython 3.12 lock
`m25-linux-pypdf72-candidate-requirements.txt` and exact wheelhouse in a
**new** venv. The verified official distribution is
`pypdf-7.2.0-py3-none-any.whl` (428449 bytes, SHA-256
`5edb9b033dd55cecead9303370e6854c1a3b979669bde1c46024cde0228405b1`).
[PyPI metadata](https://pypi.org/pypi/pypdf/7.2.0/json) and the exact
[OSV query](https://api.osv.dev/v1/query) were checked; no vulnerability
IDs were returned for this version in that query. This does not prove no
vulnerabilities or license clearance.

Set `ECARGO_LOCAL_EXTRACTION_PROFILE=pypdf-7.2.0-nfkc-v1` only for the
candidate process. The exact old environment uses the unchanged default
`pypdf-6.21.4-nfkc-v1`. Never change existing installed launchers or
global settings. Old portable config generation/archives are not
candidate distributions. For SDK stdio testing pass the exact candidate
environment variable through the process-local child environment; do
not manually register or automatically enable it in a global host.

Candidate manifests retain identical evidence IDs if edition, exact
locator, normalized bytes and selected span all match. In contrast,
manifest review confirmation, grant snapshot and plan confirmation are
profile-bound: old approval cannot migrate to the new parser. Generate
a new fictional starter, inspect the manifest under this profile,
independently inspect/review source and exact spans, create a fresh
empty grant file and explicitly plan/apply. Do not copy the old grant
file or change its metadata manually. Use the existing operator
withdrawal path. Unknown/real source admission stays on hold pending
specific edition/span and parser review. No exploit or crafted attack
fixture was used. Real PDFs can differ; the comparison is limited to
tested ordinary examples.

## Reproduce benign comparison

With the exact legacy and fixed isolated Python environments, in this
directory, choose a new directory in temporary storage:

```sh
LEGACY_PY=/path/to/legacy/bin/python
FIXED_PY=/path/to/candidate/bin/python
"$LEGACY_PY" -B parser_compatibility.py /tmp/new-fictional-pdfs --create > old.json
ECARGO_LOCAL_EXTRACTION_PROFILE=pypdf-7.2.0-nfkc-v1   "$FIXED_PY" -B parser_compatibility.py /tmp/new-fictional-pdfs > new.json
```

Compare JSON excluding `extraction_profile` and `parser`. Actual result:
9 PDF files (3 local starter, 5 separate fictional host, 1 ordinary
four-page typography fixture), 14 physical pages, 28 spans. Generated
file/edition hashes, both fixture manifest digests, raw and normalized
page hashes, offsets, span digests, IDs, and titles matched exactly.
The new fixture independently checks ordinary accent characters, fi/fl
glyphs, line breaks/dehyphenation, spaces, and literal parentheses.
The scanner rejects input bytes that differ from its own deterministic
fixtures before parsing. No user or publication PDF was read.

## Offline regression

In the same source directory, using the matching exact lock, run the
synthetic test modules (the SQL handoff preflight only uses local
metadata and generated fixtures, no database connection):

```sh
export ECARGO_LOCAL_EXTRACTION_PROFILE=pypdf-7.2.0-nfkc-v1
export PYTHONPATH="$(cd ../../backend && pwd)"
"$FIXED_PY" -B -m unittest -v test_parser_profile test_codex_qa \
  test_model_http test_portable_wheelhouse test_reviewed_grants \
  test_reviewed_host_stdio test_reviewed_manifest test_reviewed_manifest_cache \
  test_reviewed_qa_candidate test_reviewed_starter test_sql_handoff_preflight
```

Run the legacy variant with its own pinned environment and
`pypdf-6.21.4-nfkc-v1` to compare. The historical regression wrapper and
portable packages intentionally retain their historical pins.

Actual Linux result: candidate 103/103 tests passed (201.184 s), including
103 same local tests and profile checks in the audited scope. Legacy
101 regression tests passed plus two independent profile checks after
correcting a missing backend import path in the first test invocation
(the 12 SQL preflight tests then all passed). Both isolated venvs had
41 installed distributions; only pypdf differed. Both pip checks and
scoped Ruff checks passed. Candidate actual CLI/MCP observations include
24 host stdio SDK requests/23 CLI commands, 88 local QA MCP calls/50
scripted test-double calls/3 QA CLI commands, 47 starter CLI/15 MCP
requests. These counts are not quality or actual LLM claims. See
`m25-parser-security-observed.json` and `m25-parser-parity-observed.json`.
No Windows candidate package or real PDF trial was run.
