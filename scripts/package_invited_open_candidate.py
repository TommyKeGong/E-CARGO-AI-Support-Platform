"""Deterministic local operator kit. Only pinned public excerpt pack, no PDFs or credentials."""
from __future__ import annotations
import argparse,hashlib,json,subprocess,zipfile
from pathlib import Path

COMMIT="0e6093bbf4a4d36650c6f2b2ad3dce22bd61e509"
PACK="302ec99c0b72a8c3ab9e1b33db1d8cb904ae5aceece25cf7dbb5096a1e37dc63"
MODULES=("__init__","invited_cf_access","invited_release_rotation","owner_cf_access","owner_private_remote","owner_private_scope","owner_corpus","protected","public_bibliography","remote_transport","service","identifiers","mcp_adapter","issuer_introspection")
SRC=["backend/app/__init__.py",*["backend/app/evidence/"+n+".py" for n in MODULES],
     "docs/mcp-invited-access.md","docs/mcp-invited-open-evidence.md",
     "evaluation/mcp_invited_open_evidence/PROTOCOL.md","evaluation/mcp_invited_open_evidence/REPORT.zh.md",
     "evaluation/mcp_invited_open_evidence/sources.json","evaluation/mcp_invited_open_evidence/release-receipt.json","evaluation/mcp_invited_open_evidence/wire-observed.json","evaluation/mcp_invited_open_evidence/rank-observed.json",
     "evaluation/mcp_academic_scope/approved-315-metadata.jsonl",
     "evaluation/mcp_licensed_retrieval/frozen/queries.jsonl","evaluation/mcp_multisource_retrieval/frozen/queries.jsonl",
     "evaluation/mcp_academic_scope/scoring/qrels.json","evaluation/mcp_academic_scope/questions.jsonl",
     "scripts/build_invited_open_evidence.py","scripts/benchmark_invited_open_retrieval.py",
     "scripts/test_invited_open_evidence.py","scripts/test_invited_cf_access.py","scripts/test_owner_private_remote.py"]
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--repo",required=True,type=Path);p.add_argument("--release-directory",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():raise ValueError("Fresh ZIP required")
    def git(path):return subprocess.check_output(["git","--no-replace-objects","-C",str(a.repo),"show",COMMIT+":"+path])
    files={name:git(name) for name in SRC}
    files["requirements-linux-py312.txt"]=git("packaging/mcp_owner_remote/requirements-linux-py312-runtime.txt")
    files["E-rag开发日志-2026-12-31.md"]=files["evaluation/mcp_invited_open_evidence/REPORT.zh.md"]
    for name in ("release.json","catalog.json","release-receipt.json"):
        files["candidate/"+name]=(a.release_directory/name).read_bytes()
    receipt=json.loads(files["candidate/release-receipt.json"])
    if sha(files["candidate/release.json"])!=PACK or receipt["release_sha256"]!=PACK or sha(files["candidate/catalog.json"])!=receipt["catalog_sha256"] or receipt["external_transfer"] is not False or files["candidate/release-receipt.json"]!=files["evaluation/mcp_invited_open_evidence/release-receipt.json"]:raise ValueError("Exact licensed frozen release required")
    files["START-HERE.md"]=("""# E-CARGO independent invited open-evidence candidate, 2026-12-31

This is a private operator delivery, NOT a live grant. Includes 215 bounded
publicly licensed CC BY 4.0 authorial excerpts with attribution; no full
PDFs, private corpus, user DB, invitee identity, config or credentials.
Do not place article body data in Git. No Docker, Qwen or paid API required.

Read [中文报告](E-rag开发日志-2026-12-31.md) and
[operator guide](docs/mcp-invited-open-evidence.md) before actual activation.
The current live metadata pilot is not automatically changed by this kit.

Linux x86_64 CPython 3.12 test-only (install dependencies from a verified
wheelhouse, no costs assumed; do not start a public listener):

```
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links /path/to/verified/wheels --require-hashes -r requirements-linux-py312.txt
.venv/bin/python -m pip check
PYTHONPATH=backend .venv/bin/python -B scripts/test_invited_open_evidence.py --release-directory candidate --out local-wire-result.json
PYTHONPATH=backend PYTHONHASHSEED=0 .venv/bin/python -B scripts/benchmark_invited_open_retrieval.py --release-directory candidate --out local-rank-result.json
```

For Windows use the already validated invited runtime's existing pinned
environment, not Linux wheels. Run the local TLS harness before any live
configuration change. Source extraction regeneration requires a separate
pypdf 7.2.0 environment and the exact source PDF bytes named in the pins.
Never substitute new edition or old parser. No live invitations are in the kit.

MANIFEST.json records exact member byte counts and SHA-256. Verify member
names and hashes before running. CC BY 4.0 license:
https://creativecommons.org/licenses/by/4.0/ . No claim of author endorsement.
""").encode()
    manifest={"source_commit":COMMIT,"release_sha256":PACK,"profile":"invited-open-evidence-candidate-v1","actual_grants":0,"files":{n:{"bytes":len(v),"sha256":sha(v)} for n,v in sorted(files.items())}}
    files["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True,ensure_ascii=False,indent=2)+"\n").encode()
    with zipfile.ZipFile(a.out,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,v in sorted(files.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.create_system=3;info.external_attr=(0o100600<<16);info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,v,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(a.out) as z:
        names=z.namelist();assert len(names)==len(set(names)) and set(names)==set(files)
        for name in names:assert sha(z.read(name))==sha(files[name])
    print(json.dumps({"archive_sha256":sha(a.out.read_bytes()),"bytes":a.out.stat().st_size,"members":len(files),"manifest_sha256":sha(files["MANIFEST.json"]),"source_commit":COMMIT}))
if __name__=="__main__":main()
