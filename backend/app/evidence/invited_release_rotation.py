"""Offline, explicit release rotation for the independent invited MCP origin.

No network calls, invitation additions, new grants or budget resets. Stage an
immutable new config next to the original. Switch authority in one SQLite
transaction while holding the origin's local port; rollback is the same
operation in the other direction, NOT restoring a stale DB backup.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import socket
from contextlib import contextmanager

from .invited_cf_access import has_pending,read_config,read_release,Store
from .invited_budget import has_overrides
from .owner_cf_access import secure_path
from .owner_private_remote import digest,identity,safe_filename,strict_pairs
from .owner_private_scope import canonical,sha
from .public_bibliography import PublicBibliography
from .invited_catalog_merge import compatible,frozen

CONFIRM="ROTATE INVITED RELEASE"
PROFILE="invited-release-rotation-v1"

def raw_config(p):
    settings=read_config(p)
    raw=Path(p).read_bytes();doc=json.loads(raw,object_pairs_hook=strict_pairs)
    # Recheck raw config against resolved settings; dangerous changes after the
    # initial read are caught by revalidation immediately before applying.
    if not Path(p).name or not safe_filename(Path(p).name) or len(raw)>16384:
        raise ValueError("Simple immutable config filename required")
    return settings,raw,doc

def stage(current,target,release,expected_sha,catalog=None,catalog_sha=None):
    current=Path(current);target=Path(target);release=Path(release)
    root=secure_path(current.parent,directory=True)
    if target.parent.resolve()!=root or release.parent.resolve()!=root or not safe_filename(target.name) or not safe_filename(release.name) or not digest(expected_sha):
        raise ValueError("Exact dedicated files required")
    if target.exists() or target.is_symlink():raise ValueError("Fresh target configuration required")
    old,_,doc=raw_config(current)
    old_release=read_release(old.release,old.release_sha256)
    PublicBibliography(old.catalog,old.catalog_sha256).ready()
    new_release=read_release(release,expected_sha)
    if (catalog is None)!=(catalog_sha is None):raise ValueError("Exact catalog path and digest required together")
    catalog_update={}
    if catalog is not None:
        catalog=Path(catalog)
        if catalog.parent.resolve()!=root or not safe_filename(catalog.name) or not digest(catalog_sha):raise ValueError("Exact same-directory catalog required")
        compatible(frozen(old.catalog,old.catalog_sha256),frozen(catalog,catalog_sha))
        catalog_update={"catalog":catalog.name,"catalog_sha256":catalog_sha}
    if expected_sha==old.release_sha256 and (not catalog_update or catalog_sha==old.catalog_sha256):raise ValueError("No authority change")
    Store(old.database,old.authority,old_release)
    new=doc|{"release":release.name,"release_sha256":expected_sha}|catalog_update
    # All unchanged fields are strict; target filename is not a resource alias.
    if target.name in {new[k] for k in ("catalog","release","database","server_certificate","server_private_key", "guide","guide_qr") if k in new}:raise ValueError("Distinct config required")
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
    with os.fdopen(fd,"wb") as f:f.write(canonical(new));f.flush();os.fsync(f.fileno())
    s,_,_=raw_config(target)
    if s.authority==old.authority:raise ValueError("No authority change")
    return {"new_config_sha256":sha(target.read_bytes()),"target_release_sha256":expected_sha,"target_catalog_sha256":s.catalog_sha256,"candidate_excerpt_count":len(new_release),"database_changed":False}

def validate_pair(current,target):
    current,target=Path(current),Path(target)
    if current.resolve()==target.resolve() or current.parent.resolve()!=target.parent.resolve():raise ValueError("Separate config in same dedicated directory required")
    old,oldraw,olddoc=raw_config(current);new,newraw,newdoc=raw_config(target)
    if {k:v for k,v in olddoc.items() if k not in ("release","release_sha256","catalog","catalog_sha256")}!={k:v for k,v in newdoc.items() if k not in ("release","release_sha256","catalog","catalog_sha256")} or new.authority==old.authority:
        raise ValueError("Only reviewed release or additive catalog may change")
    old_rows=read_release(old.release,old.release_sha256);new_rows=read_release(new.release,new.release_sha256)
    compatible(frozen(old.catalog,old.catalog_sha256),frozen(new.catalog,new.catalog_sha256))
    if old.database!=new.database:raise ValueError("Shared durable state required")
    return old,new,oldraw,newraw,old_rows,new_rows

def snapshot(c,old,new,oldraw,newraw,old_rows,new_rows,review):
    if not identity(review):raise ValueError("Exact operator review reference required")
    if c.execute("SELECT authority FROM deployment").fetchall()!=[(old.authority,)]:raise ValueError("Wrong current authority")
    inv=c.execute("SELECT id,email,subject,expires,enabled,approval,scope_review,searches,fetches,characters,metadata FROM invitations ORDER BY id").fetchall()
    rel=c.execute("SELECT id,evidence FROM released ORDER BY id,evidence").fetchall()
    discovered=c.execute("SELECT id,evidence,fetched FROM discovered ORDER BY id,evidence").fetchall()
    pending=c.execute("SELECT id,evidence FROM pending_released ORDER BY id,evidence").fetchall() if has_pending(c) else []
    overrides=c.execute("SELECT id,searches,fetches,characters,metadata,review FROM invitation_limits ORDER BY id").fetchall() if has_overrides(c) else []
    # Digest only, never serialize private rows, query or contents to output.
    # State binding refuses stale approval if any invitation/counter changes.
    cat_added,cat_removed=compatible(frozen(old.catalog,old.catalog_sha256),frozen(new.catalog,new.catalog_sha256))
    release_changed=old.release_sha256!=new.release_sha256
    return {"schema":PROFILE,"review":review,"catalog_additions":cat_added,"catalog_removals":cat_removed,"release_changed":release_changed,"source_config_sha256":sha(oldraw),"target_config_sha256":sha(newraw),"source_authority":old.authority,"target_authority":new.authority,"source_release_sha256":old.release_sha256,"target_release_sha256":new.release_sha256,"source_excerpts":len(old_rows),"target_excerpts":len(new_rows),"state_sha256":sha(canonical([inv,rel,discovered,pending,overrides])),"invitations":len(inv),"scope_rows_to_withdraw":len(rel) if release_changed else 0,"pending_rows_to_withdraw":len(pending) if release_changed else 0,"scope_rows_to_preserve":0 if release_changed else len(rel),"unfetched_discoveries_to_clear":sum(not v[2] for v in discovered) if release_changed else 0,"prior_fetched_ids_preserved":sum(bool(v[2]) for v in discovered),"counters_preserved":True,"invitation_identity_expiry_revocation_preserved":True,"creates_new_grants":False}

@contextmanager
def retired_origin_port(port):
    # Hold a local exclusive bind (not listener) during apply. An existing
    # origin/other listener blocks the transition. No network packets sent.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        else:s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:s.bind(("127.0.0.1",port))
        except OSError:raise ValueError("Stop the dedicated origin before rotation") from None
        yield

def plan(current,target,review):
    pair=validate_pair(current,target);old,new,*_=pair
    store=Store(old.database,old.authority,pair[4])
    with store.tx() as c:
        value=snapshot(c,*pair,review)
    return value|{"plan_sha256":sha(canonical(value))}

def apply(current,target,review,expected,confirm):
    if not digest(expected) or confirm!=CONFIRM:raise ValueError("Exact plan and confirmation required")
    pair=validate_pair(current,target);old,new,*_=pair
    store=Store(old.database,old.authority,pair[4])
    with retired_origin_port(old.listen_port),store.tx() as c:
        # Revalidate immutable inputs while SQLite serialization is held.
        pair=validate_pair(current,target)
        old2,new2,*_=pair
        if old2.authority!=old.authority or new2.authority!=new.authority or old2.database!=old.database:raise ValueError("Configuration changed")
        value=snapshot(c,*pair,review)
        if sha(canonical(value))!=expected:raise ValueError("Stale or wrong rotation plan")
        # Revocation, identity, expiry, original approval and all counters
        # survive unchanged. Fetched IDs remain non-replayable even if an
        # older release is later activated; all new scopes require review.
        if old.release_sha256!=new.release_sha256:
            c.execute("DELETE FROM released")
            if has_pending(c):c.execute("DELETE FROM pending_released")
            c.execute("UPDATE invitations SET scope_review=NULL")
            c.execute("DELETE FROM discovered WHERE fetched=0")
        if c.execute("UPDATE deployment SET authority=? WHERE authority=?",(new.authority,old.authority)).rowcount!=1:raise ValueError("Wrong deployment authority")
    # Store.tx has committed atomically. The old config now refuses the DB.
    # No file-pointer replacement can strand the database or reset a budget.
    Store(new.database,new.authority,pair[5])
    return {"plan_sha256":expected,"target_authority":new.authority,"target_release_sha256":new.release_sha256,"database_rotated":True,"old_config_rejected":True,"creates_new_grants":False,"counters_preserved":True}

def main():
    p=argparse.ArgumentParser(allow_abbrev=False,description=__doc__)
    p.add_argument("--current",required=True,type=Path);p.add_argument("--target",required=True,type=Path)
    sub=p.add_subparsers(dest="command",required=True)
    s=sub.add_parser("stage",allow_abbrev=False);s.add_argument("--release",type=Path,required=True);s.add_argument("--release-sha256",required=True);s.add_argument("--catalog",type=Path);s.add_argument("--catalog-sha256")
    for mode in ("plan","apply"):
        cmd=sub.add_parser(mode,allow_abbrev=False);cmd.add_argument("--review",required=True)
        if mode=="apply":cmd.add_argument("--expect-plan-sha256",required=True);cmd.add_argument("--confirm",required=True)
    a=p.parse_args()
    try:
        if a.command=="stage":res=stage(a.current,a.target,a.release,a.release_sha256,a.catalog,a.catalog_sha256)
        elif a.command=="plan":res=plan(a.current,a.target,a.review)
        else:res=apply(a.current,a.target,a.review,a.expect_plan_sha256,a.confirm)
        print(json.dumps(res,sort_keys=True))
        return 0
    except Exception:
        p.exit(1,"Invited release rotation refused. No new recipient grants created.\n")
if __name__=="__main__":raise SystemExit(main())
