# Windows CPython 3.12 offline dependencies

This supplements the already verified fictional portable source kit. It
does not install automatically or provide real documents, model weights,
API keys, Docker, or a remote endpoint. It does not register a host.

The exact 30 third-party wheels were downloaded from PyPI and independently
matched each version's JSON distribution SHA-256 and size; none was yanked.
The inventory records package name/version, source and filename, size,
SHA-256, declared licensing metadata and license-file names. These are
metadata, not a completed legal/third-party notice or vulnerability audit.
Pywin32 lacks a license-file path under its dist-info; four packages lack
an SPDX expression. The unmodified wheels are retained privately for this
operator; do not republish the binary bundle without a separate notice and
distribution review. Nothing requires a package binary in GitHub.

* Target: Windows x86_64/AMD64, verified CPython 3.12.16.
* Wheel manifest SHA-256:
  9386e2a48a99d1501903424345e8bfa4116f155e0b64a439e033550e1b73f955
* Public lock/manifest: portable-wheelhouse-win-amd64.txt / .json.
* 30 wheel files: 18,877,440 bytes. Linux and macOS not verified here.

An operator may acquire the wheels independently with a compatible Windows
Python, using only exact pins and hash checks:

    python -m pip --isolated download --index-url https://pypi.org/simple --only-binary=:all: --require-hashes --no-deps -r portable-wheelhouse-win-amd64.txt --dest wheels

Before any installation, compare the manifest digest with the trusted
published receipt; then verify all file hashes and lock derivation locally:

    python -B portable_wheelhouse.py verify --wheels wheels --manifest portable-wheelhouse-win-amd64.json --requirements portable-wheelhouse-win-amd64.txt --manifest-sha256 9386e2a48a99d1501903424345e8bfa4116f155e0b64a439e033550e1b73f955

Use the verified source archive from the earlier portable kit, separately
verify its archive SHA-256
dfe2b7cab1bd56ec720b6a2f760ca2158d85c355b0ba9bed245ad0362248487a,
extract to a new separate directory, and run its verifier against
MANIFEST.json SHA-256
470363defc7c60e0eaeee1954b0c6bb1257791d6ebab69909a536b1cc15c1948.

Example PowerShell (from the lock directory; use new paths):

    $Source = 'C:/somewhere/Source Bundle'
    $Env = 'C:/somewhere/Fresh Venv'
    py -3.12 -B "$Source/verify_portable_host_kit.py" --manifest-sha256 470363defc7c60e0eaeee1954b0c6bb1257791d6ebab69909a536b1cc15c1948
    if ($LASTEXITCODE) { throw 'Source verification failed' }
    if (Test-Path $Env) { throw 'Use a fresh venv path' }
    py -3.12 -m venv $Env
    if ($LASTEXITCODE) { throw 'venv creation failed' }
    $Py = Join-Path $Env 'Scripts/python.exe'
    Get-Content portable-wheelhouse-win-amd64.txt | Set-Content -Encoding ascii install-lock.txt
    Add-Content -Encoding ascii install-lock.txt 'ecargo-evidence-local==1.0.0+git.d2b119bb1884 --hash=sha256:dd54b84586a0339809e411a28b7b6e9aa3f90e311e1753e1bd87679c44f4e06e'
    & $Py -m pip --isolated install --disable-pip-version-check --no-index --no-cache-dir --find-links wheels --find-links "$Source/core" --only-binary=:all: --require-hashes -r install-lock.txt
    if ($LASTEXITCODE) { throw 'Install failed' }
    & $Py -m pip --isolated check

The venv bootstrap pip version was 26.3.1 (bundled with the local Python);
it is not a downloaded third-party wheel in this lock. This is a pinned
dependency installation, not a byte-for-byte reproducible venv. Follow the
source kit README for creating and approving fictional evidence and printing
the host config. No real article grants are implied.

The same archive acceptance runner was executed with this *freshly*
installed environment: 24 actual CLI commands, 32 actual SDK calls across
legacy protocol 2025-11-25 and auto protocol 2026-07-28; five negative
integrity controls. Initially empty grants, approved fictional search/fetch,
no-hit and in-process withdrawal were exercised. No cloud/model calls.
The prior runner's existing_pinned_venv field describes its historical
default, not proof of installation provenance; fresh environment creation,
pip-only before-state, install command and pip check were separately observed.
