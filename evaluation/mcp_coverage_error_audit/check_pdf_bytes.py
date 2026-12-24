"""Only presence and SHA-256 of exact operator-approved paths; no extraction or download."""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, UTC
from pathlib import Path

from verify_manifest import verify


def run(repo):
    result=verify(repo)
    rows=[]
    for s in result["per_source"]:
        path=(repo/s["expected_relative_pdf_path"])
        digest=None
        count=None
        if path.is_file():
            with path.open("rb") as handle:
                h=hashlib.sha256()
                count=0
                while block:=handle.read(1024*1024):
                    h.update(block);count+=len(block)
                digest=h.hexdigest()
        rows.append({"key":s["key"],"expected_relative_pdf_path":s["expected_relative_pdf_path"],"required_sha256":s["edition_sha256"],"actual_sha256":digest,"bytes":count,"status":"missing" if digest is None else "exact_bytes" if digest==s["edition_sha256"] else "hold_hash_mismatch"})
    return {"checked_utc":datetime.now(UTC).isoformat(),"files":rows,"exact_count":sum(r["status"]=="exact_bytes" for r in rows),"full_bank_byte_prerequisite":all(r["status"]=="exact_bytes" for r in rows),"content_extraction_run":False,"no_download":True}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=run(a.repo)
    with a.out.open("x") as f:json.dump(r,f,indent=2);f.write("\n")
    raise SystemExit(0 if r["full_bank_byte_prerequisite"] else 2)
