# VSTAMP1 reproducible wheel and installation receipt

Reviewed source: `73cf201762f61ac0df4193b637dc128cb47ecd4e`.
Software release metadata: `1.0.0+git.73cf201762f6`. This is a declared
distribution release, not a signed attestation of the running Git commit,
website version, production deployment or commercial MCP host.

| Wheel | Bytes | SHA-256 | Repeat |
|---|---:|---|---|
| ecargo_evidence_local-1.0.0+git.73cf201762f6-py3-none-any.whl | 19712 | 4be939da5157ddf68cecbff8b7b05e9f143c059c3c35cfb40226e9b75e689773 | byte-identical |
| ecargo_evidence_server-1.0.0+git.73cf201762f6-py3-none-any.whl | 54110 | fa31ab5730b0edecae16a1c1e3b818652d426b10b1eee8c9b225b80f24ca3f15 | byte-identical |

Fresh offline installs in separate Python 3.12 environments, each `pip check`
clean. Both official SDK **in-process** adapter probes negotiated 2025-11-25
initialize and 2026-07-28 discover, both exposed the exact wheel version and
exact synthetic search/fetch results. Local wheel actual spawned **stdio**
console repeated both protocol versions and searched/fetched exact wholly
invented shipped fixture. Local EOF exit0 and empty stdout; server missing
operator configuration exits1 and empty stdout. Installed wheel RECORD hash
and size matched 8 local and 18 server package files, including adapter.
No new network listener, real IdP, native PG or remote HTTP test in this receipt;
server CLI build was verified to refuse missing configuration, not tested online.
No model or generation. Original historical W1/W1.1 profiles remain unchanged.
No upload, push or publication.

## Local reproduction

The existing local builder uses an explicit full commit. The server builder's
new `--vstamp1` switch alone selects this exact commit; its default and `--m1`
still select their original commits. Both use pinned setuptools 80.9.0 and
wheel 0.45.1, no index/no dependency download, and ordinary pip wheel output.
Build each in a separate new empty output directory. Compare bytes, not only names.

## Windows lightweight acceptance (not executed on Windows in this run)

Copy each wheel and this directory’s `installed_probe.py` (as `probe.py`) and
`installed_acceptance.py` (as `acceptance.py`) into a
new empty test folder; use a **Windows/Python 3.12-compatible preapproved local
wheelhouse** containing pinned project dependencies. The Linux binary
dependency cache is not a Windows wheelhouse. Run from that non-repository folder
in PowerShell, replacing `C:\offline-wheelhouse-win` with the actual local cache:

```powershell
py -3.12 -m venv .\local-test
py -3.12 -m venv .\server-test
$V='1.0.0+git.73cf201762f6'
$W='C:\offline-wheelhouse-win'
Get-FileHash .\ecargo_evidence_local-1.0.0+git.73cf201762f6-py3-none-any.whl -Algorithm SHA256
Get-FileHash .\ecargo_evidence_server-1.0.0+git.73cf201762f6-py3-none-any.whl -Algorithm SHA256
& .\local-test\Scripts\python.exe -m pip install --no-index --find-links $W .\ecargo_evidence_local-1.0.0+git.73cf201762f6-py3-none-any.whl
& .\server-test\Scripts\python.exe -m pip install --no-index --find-links $W .\ecargo_evidence_server-1.0.0+git.73cf201762f6-py3-none-any.whl
& .\local-test\Scripts\python.exe -m pip check
& .\server-test\Scripts\python.exe -m pip check
& .\local-test\Scripts\python.exe -I -B .\probe.py --namespace ecargo_evidence_local --expected $V
& .\server-test\Scripts\python.exe -I -B .\probe.py --namespace ecargo_evidence_server --expected $V
& .\local-test\Scripts\python.exe -I -B .\acceptance.py local
& .\server-test\Scripts\python.exe -I -B .\acceptance.py server
```

Check each command exits 0; do not continue after installation/hash mismatch.
Do not use the server wheel as a public URL or start an HTTP listener for this
acceptance. The acceptance script expects the deliberately invalid server
configuration call to exit 1, which it internally verifies.

Subsequent independent Windows operator report (not a local machine log): on native Windows Python 3.12.14 with SDK 2.4.1 and a new venv, the **local wheel** passed both protocol generations on the in-process and real spawned-stdio paths, reported the reviewed distribution version and returned the expected fictional evidence. Eight package records were verified and EOF was clean. The operator retained the original Windows results locally; this repository does not synthesize a Windows JSON receipt. No Windows server wheel, native PostgreSQL or commercial host test is implied.
