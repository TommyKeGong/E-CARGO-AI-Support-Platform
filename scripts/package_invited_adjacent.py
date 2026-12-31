"""Deterministic local operator kit. Only pinned public excerpt pack, no PDFs or credentials."""
from __future__ import annotations
import argparse,hashlib,json,subprocess,zipfile
from pathlib import Path

COMMIT="9e12e5af66e73b262428ead46e820fe4fa6a96d1"
BASELINE="62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c"
PACK="5b34ccc81ce74eb14e82410a1b33abe4fde310f887e58345a60b4cfb5348d5a8"
MODULES=("__init__","invited_cf_access","invited_release_rotation","invited_catalog_merge","invited_usage","owner_cf_access","owner_private_remote","owner_private_scope","owner_corpus","protected","public_bibliography","remote_transport","service","identifiers","mcp_adapter","issuer_introspection")
SRC=["backend/app/__init__.py",*["backend/app/evidence/"+n+".py" for n in MODULES],
     "docs/mcp-invited-access.md","docs/mcp-invited-open-evidence.md",
     "evaluation/mcp_invited_open_evidence/PROTOCOL.md","evaluation/mcp_invited_open_evidence/REPORT.zh.md",
     "evaluation/mcp_invited_open_evidence/sources.json","evaluation/mcp_invited_open_evidence/release-receipt.json","evaluation/mcp_invited_open_evidence/wire-observed.json","evaluation/mcp_invited_open_evidence/rank-observed.json",
     "evaluation/mcp_academic_scope/approved-315-metadata.jsonl",
     "evaluation/mcp_licensed_retrieval/frozen/queries.jsonl","evaluation/mcp_multisource_retrieval/frozen/queries.jsonl",
     "evaluation/mcp_academic_scope/scoring/qrels.json","evaluation/mcp_academic_scope/questions.jsonl",
     "scripts/build_invited_open_evidence.py","scripts/benchmark_invited_open_retrieval.py",
     "scripts/test_invited_open_evidence.py","scripts/test_invited_cf_access.py","scripts/test_owner_private_remote.py",
     "docs/mcp-invited-open-expansion.md", "scripts/test_invited_catalog_rotation.py",
     *["evaluation/mcp_invited_open_expansion/"+n for n in ("PROTOCOL.md","REPORT.zh.md","catalog-rotation-observed.json","gmraccf-source.json","rank-observed.json","release-b-receipt.json","release-c-receipt.json","wire-observed.json")],
     "docs/mcp-invited-adjacent.md","docs/mcp-invited-usage.md","scripts/test_invited_related_guidance.py",
     "evaluation/mcp_invited_related_guidance/observed.json","evaluation/mcp_invited_usage/REPORT.zh.md","evaluation/mcp_invited_usage/observed.json",
     "evaluation/mcp_invited_rank_v2/REPORT.zh.md","evaluation/mcp_invited_rank_v2/rank-ceiling.json",
     "evaluation/mcp_invited_semantic/REPORT.zh.md","evaluation/mcp_invited_semantic/queries.json","evaluation/mcp_invited_semantic/observed.json",
     *["evaluation/mcp_invited_adjacent/"+n for n in ("SOURCE-REVIEW.md","PROTOCOL.md","REPORT.zh.md","release-receipt.json","interface-source.json","interface-review-pin.json","interface-second-review.json","interface-candidates.jsonl","interface-queries.json","wire-observed.json","rank-observed.json","timing-observed.json")]]
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--repo",required=True,type=Path);p.add_argument("--release-directory",required=True,type=Path);p.add_argument("--baseline-directory",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():raise ValueError("Fresh ZIP required")
    def git(path):return subprocess.check_output(["git","--no-replace-objects","-C",str(a.repo),"show",COMMIT+":"+path])
    files={name:git(name) for name in SRC}
    files["requirements-linux-py312.txt"]=git("packaging/mcp_owner_remote/requirements-linux-py312-runtime.txt")
    files["E-rag开发日志-2026-12-31-第六阶段.md"]=files["evaluation/mcp_invited_adjacent/REPORT.zh.md"]
    for prefix,path,expected,receiptfile in (("candidate",a.release_directory,PACK,"evaluation/mcp_invited_adjacent/release-receipt.json"),("baseline",a.baseline_directory,BASELINE,"evaluation/mcp_invited_open_expansion/release-b-receipt.json")):
        for name in ("release.json","catalog.json","release-receipt.json"):
            files[prefix+"/"+name]=(path/name).read_bytes()
        receipt=json.loads(files[prefix+"/release-receipt.json"])
        if sha(files[prefix+"/release.json"])!=expected or receipt["release_sha256"]!=expected or sha(files[prefix+"/catalog.json"])!=receipt["catalog_sha256"] or receipt["external_transfer"] is not False or files[prefix+"/release-receipt.json"]!=files[receiptfile]:raise ValueError("Exact frozen licensed release required")
    files["START-HERE.md"]=("""# E-CARGO seven-source adjacent evidence candidate (D)
Private operator delivery, NOT a live grant. D contains 317 bounded independently licensed public author-prose excerpts: 284 from B plus 33 from adjacent task-role collaborative interface design. The B baseline (6-source) is included for isolated migration/guidance testing. D is NOT authoritative E-CARGO/GRA theory or solver evidence. No full PDFs, owner corpus, user DB, invitee data, credentials, model files or extra generation runtime.

Read [Chinese report](E-rag开发日志-2026-12-31-第六阶段.md), [D operator guide](docs/mcp-invited-adjacent.md), [optional usage diagnostics](docs/mcp-invited-usage.md) and [prior release rotation](docs/mcp-invited-open-expansion.md). Existing 25-record public catalog and site must not be replaced or changed without explicit review. D seven-record sample catalog only for test/optional additive merge. Every new scope requires explicit approval, body rotation revokes existing scope.

Linux x86_64 CPython3.12 isolated local regression using existing verified runtime wheelhouse:

```
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links /path/to/verified/wheels --require-hashes -r requirements-linux-py312.txt
.venv/bin/python -m pip check
PYTHONPATH=backend .venv/bin/python -B scripts/test_invited_catalog_rotation.py --a baseline --b candidate --old-count 284 --new-count 317 --new-doi 10.3390/s25061760 --out local-d-wire.json
PYTHONPATH=backend .venv/bin/python -B scripts/test_invited_related_guidance.py --candidate baseline --out local-related-wire.json
```

Use installed pinned runtime on Windows; don't install Linux wheels. No Docker, Qwen or paid API. New host guidance preserves tools/schema/budgets, no generation. Optional usage counters require separate explicit migration. Verify archive members and hashes against MANIFEST.json before running. The content retains source attribution, edition and locator. CC BY4.0 https://creativecommons.org/licenses/by/4.0/ . No endorsement.
""").encode()
    manifest={"source_commit":COMMIT,"release_sha256":PACK,"baseline_sha256":BASELINE,"profile":"invited-open-evidence-candidate-v3-d-adjacent","actual_grants":0,"files":{n:{"bytes":len(v),"sha256":sha(v)} for n,v in sorted(files.items())}}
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
