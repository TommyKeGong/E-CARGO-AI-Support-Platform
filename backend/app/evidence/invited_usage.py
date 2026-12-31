"""Optional, local administrative delivery counters; never retain prompt/body data.

A server-side nonempty response successfully committed is not proof that a
remote host received it or that a human/model used the result. Legacy
invitation allowance counters are preserved, not reinterpreted as deliveries.
"""
from __future__ import annotations
import argparse,json,time
from pathlib import Path
from .owner_private_remote import digest,identity
from .owner_private_scope import canonical,sha

KINDS=("metadata_discover","metadata_describe","evidence_search","evidence_fetch")
TABLES={"invited_usage_epoch","invited_usage_success"}
PROFILE="invited-usage-v1"
CONFIRM="ENABLE INVITED COUNTERS"

def state(c):
    names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE name IN ('invited_usage_epoch','invited_usage_success')")}
    if not names:return None
    if names!=TABLES:raise ValueError("Incomplete usage schema")
    rows=c.execute("SELECT version,started_at FROM invited_usage_epoch").fetchall()
    if len(rows)!=1 or rows[0][0]!=PROFILE or type(rows[0][1]) is not int or rows[0][1]<=0:raise ValueError("Unexpected usage epoch")
    return rows[0][1]

def record(c,p,kind):
    if kind not in KINDS:raise ValueError("Invalid success type")
    if state(c) is None:return
    c.execute(f"INSERT INTO invited_usage_success(id,{kind}) VALUES(?,1) ON CONFLICT(id) DO UPDATE SET {kind}={kind}+1",(p,))

def snapshot(c,cfg,raw,review):
    if not identity(review):raise ValueError("Exact review required")
    if state(c) is not None:raise ValueError("Usage counters already enabled; never reset")
    inv=c.execute("SELECT * FROM invitations ORDER BY id").fetchall()
    rel=c.execute("SELECT * FROM released ORDER BY id,evidence").fetchall()
    dis=c.execute("SELECT * FROM discovered ORDER BY id,evidence").fetchall()
    return {"schema":PROFILE,"review":review,"configuration_sha256":sha(raw),"authority":cfg.authority,
            "state_sha256":sha(canonical([inv,rel,dis])),"invitation_count":len(inv),"scope_rows":len(rel),"discovery_rows":len(dis),
            "retroactive":False,"captures_queries_or_text":False,"counts_response_commits_only":True}

def config(path):
    from .invited_cf_access import read_config,read_release,Store
    cfg=read_config(path); rows=read_release(cfg.release,cfg.release_sha256)
    return cfg,Path(path).read_bytes(),Store(cfg.database,cfg.authority,rows)

def plan(path,review):
    cfg,raw,store=config(path)
    with store.tx() as c:value=snapshot(c,cfg,raw,review)
    return value|{"plan_sha256":sha(canonical(value))}

def enable(path,review,expected,confirm):
    from .invited_release_rotation import retired_origin_port
    if confirm!=CONFIRM or not digest(expected):raise ValueError("Exact review and confirmation required")
    cfg,raw,store=config(path)
    with retired_origin_port(cfg.listen_port),store.tx() as c:
        # Validate the original configuration is still authoritative.
        from .invited_cf_access import read_config
        if read_config(path).authority!=cfg.authority or Path(path).read_bytes()!=raw:raise ValueError("Configuration changed")
        value=snapshot(c,cfg,raw,review)
        if sha(canonical(value))!=expected:raise ValueError("Stale plan")
        # Avoid executescript, which commits before DDL and would break atomicity.
        c.execute("CREATE TABLE invited_usage_epoch(version TEXT NOT NULL,started_at INTEGER NOT NULL)")
        c.execute("CREATE TABLE invited_usage_success(id TEXT PRIMARY KEY,"+",".join(f"{x} INTEGER NOT NULL DEFAULT 0 CHECK({x}>=0)" for x in KINDS)+",FOREIGN KEY(id) REFERENCES invitations(id))")
        now=int(time.time());c.execute("INSERT INTO invited_usage_epoch VALUES(?,?)",(PROFILE,now))
    return {"schema":PROFILE,"started_at":now,"enabled":True,"retroactive":False,"plan_sha256":expected}

def summary(path):
    cfg,_,store=config(path)
    with store.tx() as c:
        # Never select identities or query/body data into the summary.
        start=state(c)
        bound,active,total=c.execute("SELECT COALESCE(SUM(subject IS NOT NULL),0),COALESCE(SUM(subject IS NOT NULL AND enabled=1 AND expires>?),0),COUNT(*) FROM invitations",(time.time(),)).fetchone()
        attempts=dict(zip(("metadata","evidence_search","evidence_fetch","characters"),c.execute("SELECT COALESCE(SUM(metadata),0),COALESCE(SUM(searches),0),COALESCE(SUM(fetches),0),COALESCE(SUM(characters),0) FROM invitations").fetchone()))
        result={"schema":PROFILE,"tracking_available":start is not None,"since":start,"invitation_total":total,"bound_invitations":bound,"bound_active_invitations":active,"lifetime_charged_attempts_and_characters":attempts,"response_commits":None,"distinct_invitation_response_commits":None,"client_receipt_or_model_usage_verified":False}
        if start is not None:
            counts=c.execute("SELECT "+",".join(f"COALESCE(SUM({x}),0)" for x in KINDS)+" FROM invited_usage_success").fetchone()
            distinct=c.execute("SELECT "+",".join(f"COALESCE(SUM({x}>0),0)" for x in KINDS)+" FROM invited_usage_success").fetchone()
            result|={"response_commits":dict(zip(KINDS,counts)),"distinct_invitation_response_commits":dict(zip(KINDS,distinct))}
    return result

def main():
    p=argparse.ArgumentParser(allow_abbrev=False,description=__doc__);p.add_argument("--config",required=True,type=Path)
    sub=p.add_subparsers(dest="action",required=True);sub.add_parser("summary",allow_abbrev=False)
    for mode in ("plan","enable"):
        q=sub.add_parser(mode,allow_abbrev=False);q.add_argument("--review",required=True)
        if mode=="enable":q.add_argument("--expect-plan-sha256",required=True);q.add_argument("--confirm",required=True)
    a=p.parse_args()
    try:
        r=summary(a.config) if a.action=="summary" else plan(a.config,a.review) if a.action=="plan" else enable(a.config,a.review,a.expect_plan_sha256,a.confirm)
        print(json.dumps(r,sort_keys=True));return 0
    except Exception:p.exit(1,"Invited usage action refused. No invitations or grants created.\n")
if __name__=="__main__":raise SystemExit(main())
