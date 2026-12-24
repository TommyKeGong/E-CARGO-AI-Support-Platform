# X1: frozen GMRACCF extraction profile

The same exact publisher PDF and pypdf 6.21.4 produce different normalized page digests depending on whether the optional fontTools CFF font parser is available. See `receipt.json` for observed independently launched processes. Exact historical extraction is a reproducibility criterion, not a claim that it is the most accurate possible PDF transcription.

From the isolated repo root, using the existing historical lean dependency environment:

```sh
PYTHONHASHSEED=0 ../.venv/bin/python -B evaluation/mcp_source_reconstruction_profile/check.py --require-exact
```

Windows PowerShell equivalent (replace the interpreter path with the exact private lean environment):

```powershell
$env:PYTHONHASHSEED = '0'
& '..\.venv\Scripts\python.exe' -B evaluation/mcp_source_reconstruction_profile/check.py --require-exact
if ($LASTEXITCODE -ne 0) { throw 'Frozen extraction verification failed' }
```

Exit 0 in **strict mode only** means the fixed Python/dependency profile, exact edition bytes, frozen metadata manifests, all 15 physical-page hashes, 12/12 bank-referenced pages and 69/69 approved exact spans match. It does not authorize release, use outside this approved local benchmark, or production deployment. No arbitrary path or expected-hash override is provided. Failure yields a generic summary and nonzero exit code; there is no passage text or automatic repair. All checks remain enabled under python -O.

The default (no flag) is **diagnostic only**: the program reports observed profile and match counts, and can exit 0 even on extraction mismatch. Never treat that exit status as a verification receipt.

Do not uninstall or alter global/system fontTools, cryptography, or any application dependency. Reproduce the historical lean dependency environment privately if needed. If moving to a new extraction profile, separately review and version the normalized page/coordinate metadata and all affected evidence spans; never silently accept a mismatch. Do not download packages during service startup or edit frozen old metadata to fit new output. Diagnostic import masking in the original X1 investigation is not an operational verification technique.
