"""Prepare/revoke exactly one operator-reviewed private remote answer lease.

No source content is read beyond verifying the pinned snapshot hash, no model,
network, database, or public gateway change. Operators must independently
establish the intended receiving host/account/recipient and scope authority.
"""
from __future__ import annotations
import argparse
import json
import os
import secrets
import time
from pathlib import Path

from .owner_private_remote import (
    FIELDS,PROFILE,Settings,binding,private_dir,private_file,safe_filename,
    strict_pairs,tls_context,validate_authority,
)
from .owner_private_scope import RECIPIENT,REMOTE_SCHEMA,TTL,canonical,sha
from .owner_corpus import OwnerCorpusRepository
from .public_bibliography import PublicBibliography

TEMPLATE_FIELDS=FIELDS-{"grant","grant_sha256","receipt"}

def read_object(path):
    p=private_file(path)
    if p.stat().st_size>16384:raise ValueError("Operator document too large")
    return json.loads(p.read_bytes(),object_pairs_hook=strict_pairs)

def exclusive(path,data):
    flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0)
    with os.fdopen(os.open(path,flags,0o600),"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())

def sync_dir(root):
    fd=os.open(root,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
    try:os.fsync(fd)
    finally:os.close(fd)

def create(template,question_file,prefix,approval,consent):
    if consent is not True or not safe_filename(prefix) or not isinstance(approval,str) or not 1<=len(approval)<=128:raise ValueError("Explicit operator review required")
    root=private_dir(template.parent);doc=read_object(template)
    if set(doc)!=TEMPLATE_FIELDS or doc["profile"]!=PROFILE:raise ValueError("Exact remote template required")
    question=private_file(question_file)
    if question.parent.resolve()!=root or not 1<=question.stat().st_size<=4096:raise ValueError("Private local question input required")
    question_bytes=question.read_bytes()
    # Only a hash (not question text) is put into the signed-off lease.
    if not question_bytes.strip() or len(question_bytes)>4096:raise ValueError("Invalid question")
    cfg=root/(prefix+"-config.json");grant=root/(prefix+"-grant.json");receipt=root/(prefix+"-receipt.jsonl")
    if any(x.exists() or x.is_symlink() for x in (cfg,grant,receipt)):raise ValueError("New lease files required")
    values=dict(doc);del values["profile"]
    for key in ("index","catalog","issuer_ca","server_certificate","server_private_key"):
        if not safe_filename(values[key]):raise ValueError("Invalid reviewed input filename")
        values[key]=private_file(root/values[key])
    if question in (cfg,grant,receipt,*[values[k] for k in ("index","catalog","issuer_ca","server_certificate","server_private_key")]):raise ValueError("Distinct private question required")
    s=validate_authority(Settings(**values,grant=grant,grant_sha256="0"*64,receipt=receipt))
    tls_context(s);PublicBibliography(s.catalog,s.catalog_sha256).ready()
    repo=OwnerCorpusRepository(s.index,s.index_sha256);repo.revoke()
    lease=dict(schema=REMOTE_SCHEMA,recipient=RECIPIENT,index_sha256=s.index_sha256,approval=approval,question_sha256=sha(question_bytes),nonce=secrets.token_hex(32),expires_at=int(time.time())+TTL,authority_sha256=s.authority_sha)
    raw=canonical(lease);configuration=canonical(doc|{"grant":grant.name,"grant_sha256":sha(raw),"receipt":receipt.name})
    exclusive(grant,raw)
    try:
        exclusive(cfg,configuration);sync_dir(root)
    except BaseException:
        # Revoke only the newly created grant. Never replace another operator's file.
        grant.write_bytes(b"{}")
        raise
    return {"status":"reviewed_lease_created_not_started","config":cfg.name,"grant":grant.name,"lease_expires_at":lease["expires_at"],"authority_sha256":s.authority_sha,"grant_sha256":sha(raw)}

def revoke(config):
    root=private_dir(config.parent);doc=read_object(config)
    if set(doc)!=FIELDS or doc["profile"]!=PROFILE or not safe_filename(doc["grant"]):raise ValueError("Exact remote configuration required")
    grant=private_file(root/doc["grant"]);raw=grant.read_bytes()
    if raw==b"{}":return {"status":"already_revoked"}
    if len(raw)>2048 or sha(raw)!=doc["grant_sha256"]:raise ValueError("Grant mismatch; runtime already refuses changed bytes")
    tmp=root/("revoked-"+secrets.token_hex(16)+".json")
    exclusive(tmp,b"{}");os.replace(tmp,grant);sync_dir(root)
    return {"status":"revoked","grant":grant.name}

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--template",type=Path);g.add_argument("--revoke-config",type=Path)
    p.add_argument("--question-file",type=Path);p.add_argument("--prefix");p.add_argument("--approval");p.add_argument("--approve-private-remote",action="store_true")
    a=p.parse_args()
    try:
        if a.revoke_config:result=revoke(a.revoke_config)
        elif a.question_file and a.prefix and a.approval:result=create(a.template,a.question_file,a.prefix,a.approval,a.approve_private_remote)
        else:raise ValueError("Explicit inputs required")
        print(json.dumps(result));return 0
    except Exception:p.exit(1,"Private owner lease operation refused. Review explicit authority and private files.\n")
if __name__=="__main__":raise SystemExit(main())