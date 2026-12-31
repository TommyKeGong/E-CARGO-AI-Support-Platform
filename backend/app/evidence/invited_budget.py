"""Safe, fixed diagnostics and per-invitation durable limit overrides."""
from __future__ import annotations
import time

DEFAULT={"searches":30,"fetches":12,"characters":6240,"metadata":100}
MAX={"searches":100,"fetches":60,"characters":31200,"metadata":100}

from .service import SafeEvidenceError

def has_overrides(c):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='invitation_limits'").fetchone())

def limits(c,p):
    if has_overrides(c):
        r=c.execute("SELECT searches,fetches,characters,metadata FROM invitation_limits WHERE id=?",(p,)).fetchone()
        if r:return dict(zip(DEFAULT,r))
    return dict(DEFAULT)

def usage(c,p):
    r=c.execute("SELECT searches,fetches,characters,metadata,expires FROM invitations WHERE id=?",(p,)).fetchone()
    if r is None:raise SafeEvidenceError("INVITATION_UNAVAILABLE: current authenticated invitation is unavailable.")
    cap=limits(c,p);used=dict(zip(DEFAULT,r[:4]))
    return {"used":used,"limits":cap,"remaining":{k:max(0,cap[k]-used[k]) for k in cap},"expires_epoch":r[4]}

def charge(c,p,kind,n=1):
    assert kind in DEFAULT and type(n) is int and n>=0
    cap=limits(c,p)[kind]
    return c.execute(f"UPDATE invitations SET {kind}={kind}+? WHERE id=? AND enabled=1 AND expires>? AND {kind}+?<=?",(n,p,time.time(),n,cap)).rowcount==1

def override(c,emails,review,new):
    if set(new)!=set(DEFAULT) or any(type(new[k]) is not int or not DEFAULT[k]<=new[k]<=MAX[k] for k in new) or new["characters"]!=new["fetches"]*520:
        raise ValueError("Exact bounded approved allowance required")
    rows=[]
    for email in emails:
        r=c.execute("SELECT id,expires,enabled,searches,fetches,characters,metadata FROM invitations WHERE email=?",(email,)).fetchone()
        if not r or r[1]<=time.time() or not r[2]:raise ValueError("No active exact invitation")
        old=limits(c,r[0]);used=dict(zip(DEFAULT,r[3:]))
        if any(new[k]<max(old[k],used[k]) for k in new):raise ValueError("No reset/reduction of existing allowance")
        rows.append(r[0])
    c.execute("CREATE TABLE IF NOT EXISTS invitation_limits(id TEXT PRIMARY KEY REFERENCES invitations(id),searches INTEGER NOT NULL,fetches INTEGER NOT NULL,characters INTEGER NOT NULL,metadata INTEGER NOT NULL,review TEXT NOT NULL)")
    c.executemany("INSERT INTO invitation_limits VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET searches=excluded.searches,fetches=excluded.fetches,characters=excluded.characters,metadata=excluded.metadata,review=excluded.review",[(pid,*[new[k] for k in DEFAULT],review) for pid in rows])
    return {"updated_invitees":len(rows),"limits":new,"counters_reset":False,"expiry_changed":False}
