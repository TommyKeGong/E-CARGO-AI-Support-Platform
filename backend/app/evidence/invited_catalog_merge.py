"""Prepare additive public bibliographic metadata; never changes recipient rights."""
from __future__ import annotations
import argparse,json,os
from pathlib import Path
from .owner_cf_access import secure_path
from .owner_private_remote import digest,safe_filename
from .owner_private_scope import canonical,sha
from .public_bibliography import FIELDS,SCHEMA,SCOPE,_read_file,parse_catalog


def frozen(path,expected):
    if not digest(expected):raise ValueError("Exact metadata SHA required")
    secure_path(path)
    raw=_read_file(path)
    if sha(raw)!=expected:raise ValueError("Public metadata changed")
    rows=parse_catalog(raw)
    return {doi:{k:r[k] for k in sorted(FIELDS)} for doi,r in rows.items()}


def compatible(a,b):
    # Additive or strict reverse (rollback), no rewrites of existing public
    # DOI rows and no replacement set that silently drops unrelated records.
    common=set(a)&set(b)
    if any(a[x]!=b[x] for x in common) or not (set(a)<=set(b) or set(b)<=set(a)):
        raise ValueError("Only append or exact reverse public catalog change")
    return len(set(b)-set(a)),len(set(a)-set(b))


def merge(base,base_sha,incoming,incoming_sha,out):
    base,incoming,out=Path(base),Path(incoming),Path(out)
    private=secure_path(base.parent,directory=True)
    if out.parent.resolve()!=private or out.exists() or out.is_symlink() or not safe_filename(out.name):
        raise ValueError("Fresh catalog output in dedicated directory required")
    before=frozen(base,base_sha);more=frozen(incoming,incoming_sha)
    conflicts=[];added=[]
    merged=dict(before)
    for doi,v in sorted(more.items()):
        if doi in before:
            diffs=sorted(k for k in FIELDS if before[doi][k]!=v[k])
            if diffs:conflicts.append({"doi":doi,"conflicting_public_fields":diffs})
        else:merged[doi]=v;added.append(doi)
    # Preserve base record values even on disagreement; public metadata never
    # grants body access. No arbitrary old row replacement is allowed.
    if not added:
        return {"output_created":False,"base_sha256":base_sha,"catalog_sha256":base_sha,"existing":len(before),"added":0,"conflicts":conflicts,"grants_changed":False}
    raw=canonical({"schema":SCHEMA,"scope":SCOPE,"publications":[merged[k] for k in sorted(merged)]})
    parse_catalog(raw);compatible(before,merged)
    fd=os.open(out,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
    with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
    assert frozen(out,sha(raw))==merged
    return {"output_created":True,"base_sha256":base_sha,"catalog_sha256":sha(raw),"existing":len(before),"added":len(added),"added_dois":added,"conflicts":conflicts,"grants_changed":False}


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    for k in ("base","incoming","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("base-sha256","incoming-sha256"):p.add_argument("--"+k,required=True)
    a=p.parse_args()
    try:
        print(json.dumps(merge(a.base,a.base_sha256,a.incoming,a.incoming_sha256,a.out),sort_keys=True));return 0
    except Exception:p.exit(1,"Public bibliographic merge refused. No grants changed.\n")
if __name__=="__main__":raise SystemExit(main())
