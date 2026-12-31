"""Deterministic data-free portable Linux origin runtime; no body/catalog/state."""
from __future__ import annotations
import argparse,hashlib,json,subprocess,zipfile
from pathlib import Path
COMMIT="ffc6e15a8cb19add699b60ebd2f29f72afb35b88"
MODULES=("__init__","invited_cf_access","invited_release_rotation","invited_catalog_merge","invited_usage","invited_admission","invited_linux_preflight","owner_cf_access","owner_private_remote","owner_private_scope","owner_corpus","protected","public_bibliography","remote_transport","service","identifiers","mcp_adapter","issuer_introspection")
LOCK="packaging/mcp_owner_remote/requirements-linux-py312-runtime.txt"
SRC=["backend/app/__init__.py",*["backend/app/evidence/"+n+".py" for n in MODULES],LOCK,"scripts/render_invited_linux_unit.py","scripts/test_invited_linux_preflight.py","scripts/test_owner_private_remote.py","scripts/test_invited_cf_access.py","scripts/test_invited_open_evidence.py","docs/mcp-invited-linux-aws-readiness.md","docs/mcp-invited-bounded-queue.md","docs/mcp-invited-usage.md","docs/mcp-invited-open-expansion.md","docs/mcp-invited-adjacent.md","evaluation/mcp_invited_linux/REPORT.zh.md","evaluation/mcp_invited_linux/observed.json"]
SRC += ["docs/mcp-invited-host-compatibility.md","docs/mcp-invited-windows-cutover.md","scripts/check_invited_managed_oauth_metadata.py","scripts/test_invited_managed_oauth_metadata.py","scripts/probe_mcp_remote_readiness.py","scripts/audit_mcp_remote_pilot.py","scripts/test_invited_authority_migration.py","evaluation/mcp_invited_migration/observed.json","evaluation/mcp_invited_migration/local-retirement-guard.json","scripts/manage_invited_metadata_pilot.ps1"]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(allow_abbrev=False);p.add_argument("--repo",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():raise ValueError("Fresh runtime archive required")
    def git(n):return subprocess.check_output(["git","--no-replace-objects","-C",str(a.repo),"show",COMMIT+":"+n])
    files={n:git(n) for n in SRC}
    files["requirements-linux-py312.txt"]=files[LOCK]
    files["START-HERE.md"]=("""# E-CARGO invited MCP portable Linux runtime ONLY
No actual corpus, release body, public bibliography catalog, DB, recipient
identity, credentials, TLS keys, model weights, or AWS/Cloudflare config is
contained. Keep this separate from the D private reviewed data kit and
operator rights decisions. Linux x86_64 CPython3.12, no Docker/Qwen/AI API.
The default profile is immediate Admission cap2. Bounded queue is a separately
approved explicit serve option. Metadata-only/evidence scope is configuration-
and authority-bound, never automatically granted by installation.

Read docs/mcp-invited-linux-aws-readiness.md for exact private preflight,
unprivileged systemd draft, role separation, and remaining live deployment
gates. No services are started by this archive.

```
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links /path/to/verified/wheels --require-hashes -r requirements-linux-py312.txt
.venv/bin/python -m pip check
PYTHONPATH=backend .venv/bin/python -B -m app.evidence.invited_linux_preflight --help
.venv/bin/python -B scripts/render_invited_linux_unit.py --help
```

Separate operator-provided synthetic/public D fixture is required to repeat
the offline preflight/static unit qualification. Verify all MANIFEST
hashes and run if that exact fixture is legitimately available:
```
PYTHONPATH=backend .venv/bin/python -B scripts/test_invited_linux_preflight.py --candidate /path/to/explicitly-authorized-D-fixture --out local-preflight.json
```
This runs local preflight, retirement-guard direct startup refusal, and systemd-analyze static verification;
not a systemd install or origin start. Actual cloud resource creation,
identity data transfer and host reachability remain unapproved/unverified.
See docs/mcp-invited-windows-cutover.md and docs/mcp-invited-host-compatibility.md.
Optional fictional offline metadata checks: `python -B scripts/test_invited_managed_oauth_metadata.py`.
""").encode()
    manifest={"source_commit":COMMIT,"profile":"invited-linux-data-free-runtime-only-v1","included_body_or_catalog":False,"actual_invitee_data":False,"actual_grants":0,"files":{n:{"bytes":len(v),"sha256":sha(v)} for n,v in sorted(files.items())}}
    files["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode()
    assert not any(Path(n).suffix in (".pdf",".sqlite",".pem",".key",".onnx") or Path(n).name in ("release.json","catalog.json","config.json") for n in files)
    with zipfile.ZipFile(a.out,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            info=zipfile.ZipInfo(n,(1980,1,1,0,0,0));info.create_system=3;info.external_attr=(0o100600<<16);info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(a.out) as z:
        assert len(z.namelist())==len(files) and set(z.namelist())==set(files)
        for n in files:assert sha(z.read(n))==sha(files[n])
    print(json.dumps({"source_commit":COMMIT,"bytes":a.out.stat().st_size,"members":len(files),"manifest_sha256":sha(files["MANIFEST.json"]),"archive_sha256":sha(a.out.read_bytes())},sort_keys=True))
if __name__=="__main__":main()
