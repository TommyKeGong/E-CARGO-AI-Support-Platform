"""Offline recipient-release builder; requires exact operator rights confirmation."""
from __future__ import annotations
import argparse,json,os
from pathlib import Path
from app.evidence.invited_cf_access import parse_public_release,email_valid
from app.evidence.invited_limited_release import SCHEMA,SIZE,records,evidence_fields,parse
from app.evidence.owner_corpus import OwnerCorpusRepository
from app.evidence.owner_cf_access import secure_path
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.owner_private_remote import identity,digest,strict_pairs

CONFIRM="APPROVE ONLY NAMED RECIPIENTS AND THEIR AI HOSTS"

def build(index,index_sha,public,public_sha,output,recipients,approval,confirm):
    if confirm!=CONFIRM or not identity(approval) or not digest(index_sha) or not digest(public_sha):
        raise ValueError("Explicit rights confirmation and exact release hashes required")
    if not 1<=len(recipients)<=10 or len(set(recipients))!=len(recipients) or not all(email_valid(e) for e in recipients):
        raise ValueError("Exact named recipients required")
    secure_path(index);secure_path(public);secure_path(output.parent,directory=True)
    if output.exists() or output.is_symlink():raise ValueError("Fresh private output required")
    raw=public.read_bytes()
    if sha(raw)!=public_sha:raise ValueError("Public release changed")
    d=json.loads(raw,object_pairs_hook=strict_pairs);public_rows=parse_public_release(d)
    repo=OwnerCorpusRepository(index,index_sha)
    try:
        original=repo.visible(repo.capability)
        excerpts=records(repo)
        if not original or not excerpts or {(v.source,v.page) for v in original}!={(v.source,v.page) for v in excerpts}:
            raise ValueError("Incomplete source coverage")
        obj=dict(schema=SCHEMA,review_reference=approval,recipient_emails=sorted(recipients),owner_index_sha256=index_sha,public_release_sha256=public_sha,public_release=d,limited_excerpts=[evidence_fields(x) for x in excerpts])
        data=canonical(obj)
        if len(data)>SIZE:raise ValueError("Recipient release size exceeded")
        verified=parse(obj,parse_public_release,email_valid)
        if {k:verified[k] for k in public_rows}!=public_rows:raise ValueError("Original public IDs changed")
        fd=os.open(output,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        secure_path(output)
        return {"source_docs":len({x.source for x in original}),"source_pages":len({(x.source,x.page) for x in original}),"original_spans":len(original),"recipient_excerpt_count":len(excerpts),"public_unchanged":len(public_rows),"combined_excerpts":len(verified),"recipient_count":len(recipients),"bytes":len(data),"release_sha256":sha(data),"creates_new_grants":False}
    finally:repo.revoke()

def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--index",type=Path,required=True);p.add_argument("--index-sha256",required=True)
    p.add_argument("--public",type=Path,required=True);p.add_argument("--public-sha256",required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--recipient",action="append",required=True)
    p.add_argument("--approval",required=True);p.add_argument("--confirm",required=True);a=p.parse_args()
    try:print(json.dumps(build(a.index,a.index_sha256,a.public,a.public_sha256,a.out,a.recipient,a.approval,a.confirm),sort_keys=True));return 0
    except Exception:p.exit(1,"Recipient-limited release refused; no recipient grants created.\n")
if __name__=="__main__":raise SystemExit(main())
