# M26 Windows fixed PDF parser portable MCP candidate

Separate local security candidate with pypdf 7.2.0. Original portable ZIP,
wheelhouse, venv, launchers, protected website, and Linux remote runtime
unchanged. No genuine papers read or authorized; no malicious PDF, real
model or Docker launch.

## Actual verified results

- Frozen source commit b8c847c92c77f7a3afb938568feaa60bc3a3e070.
- Two deterministic builds byte-identical: 135,912 B ZIP, SHA-256
  de58b77c70216aeef07c8ae18b8b34c5cf1b129bed896d2a7ccbef4f153a4c83.
- Manifest SHA-256 ec8ba507ebcb9b1f09d50055d31660b43f0883c3a4575f341d72448f5bb86c36,
  16 files plus MANIFEST.json, independent verification passed.
- 30 third-party wheels, 18,895,459 B, all exact checksum and size verified.
  Official pypdf 7.2.0 wheel 428,449 B, SHA-256
  5edb9b033dd55cecead9303370e6854c1a3b979669bde1c46024cde0228405b1,
  BSD-3-Clause license file retained. Other dependencies unchanged.
  User's local wheelhouse is not public third-party binary redistribution.
- Fresh Windows CPython 3.12.16 AMD64, 32 installed distributions, MCP
  2.4.1, pypdf 7.2.0; true --no-index --require-hashes, pip check passed.
- Exact Windows legacy/fixed and Linux parity: 9 benign fictional PDFs,
  14 physical pages, 28 spans, all hashes, locations, evidence IDs and
  Unicode metadata. One initial PowerShell pipe encoding discrepancy was
  corrected by raw UTF-8 receipt capture; parser output identical.
- Fixed package actual 25 CLI/36 official SDK calls/8 negative controls,
  legacy and auto protocol modes, search/fetch, no-hit, revocation, old
  grant denial, generated TOML/JSON with process profile and space paths.
  Historical ZIP rehashed and repeated 24 CLI/32 SDK/5 integrity controls.
- Available RAM 5.235→5.093→5.019→4.908 GiB; no Docker/Qwen launch.

## Ready-to-use fictional trial

Read README.md inside the ZIP. For the already verified local candidate,
use its fresh venv and extracted source. Set the actual candidate work
folder from the accompanying user's local receipt, then in PowerShell:

    $Root = 'REPLACE_WITH_M26_CANDIDATE_WORK_FOLDER'
    $Py = Join-Path $Root 'Fresh Fixed Venv/Scripts/python.exe'
    $Bundle = Join-Path $Root 'Extracted Source Bundle'
    $ManifestSHA = 'ec8ba507ebcb9b1f09d50055d31660b43f0883c3a4575f341d72448f5bb86c36'
    $env:ECARGO_LOCAL_EXTRACTION_PROFILE = 'pypdf-7.2.0-nfkc-v1'
    Set-Location -LiteralPath $Bundle
    & $Py -B verify_portable_host_kit.py --manifest-sha256 $ManifestSHA
    $Kit = Join-Path $env:TEMP ('ecargo-fixed-fixture-' + [guid]::NewGuid().ToString('N'))
    & $Py -E -s -B reviewed_host_stdio.py create --kit $Kit
    $Review = & $Py -E -s -B reviewed_host_stdio.py inspect --kit $Kit | ConvertFrom-Json
    $Review | ConvertTo-Json -Depth 5

Initially zero grants. Inspect the synthetic entries and explicitly plan
and apply the selected IDs using README instructions. Do not copy legacy
grants. Then print configuration without registration:

    & $Py -E -s -B print_portable_host_config.py --format codex --kit $Kit --manifest-sha256 $ManifestSHA --manifest-confirmation $Review.manifest_confirmation

Server name ecargo_fictional_reviewed_pypdf72, only search/fetch. A
compatible stdio host can use the emitted config; the host separately
handles model account/charges. This is not a remote ChatGPT web endpoint
and not a real scholarly quality test. Real materials require specific
edition, span, rights, recipient and extraction review.
