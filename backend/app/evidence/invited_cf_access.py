"""Invite-only remote MCP for separately reviewed redistributable excerpts.

This profile cannot open the owner's private index. Cloudflare authenticates
an exact user, not a proven AI client; only material approved for onward
transfer to an invited user's selected host may enter this profile.
"""
from __future__ import annotations

import argparse
import contextvars
import hmac
import json
import os
import re
import sqlite3
import ssl
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import jwt
from mcp.server.auth.provider import AccessToken
from starlette.responses import JSONResponse, Response

from .owner_cf_access import Keys, secure_path
from .owner_private_remote import Admission, digest, identity, safe_filename, strict_pairs
from .owner_private_scope import canonical, sha
from .protected import protected_app
from .public_bibliography import PublicBibliography
from .remote_transport import RemoteOriginGuard, _dns_https, server_config
from .service import Evidence, EvidenceService, MemoryRepository, Release
from .invited_usage import record as record_success

PROFILE = "invited-cloudflare-mcp-v1"
RELEASE_SCHEMA = "independently-reviewed-excerpts-v1"
REQUEST = contextvars.ContextVar("invited_mcp_request", default=None)
MAX_DAYS = 7
from .invited_budget import DEFAULT as LIMITS, SafeEvidenceError, charge as budget_charge, usage as budget_usage, override as budget_override
LICENSES = {"https://creativecommons.org/licenses/by/4.0/", "https://creativecommons.org/publicdomain/zero/1.0/"}
FIELDS = {"profile","resource","issuer","audience","listen_port","catalog","catalog_sha256",
          "release","release_sha256","database","server_certificate","server_private_key"}
GUIDE_FIELDS={"guide","guide_sha256","guide_qr","guide_qr_sha256"}
ARTICLE_FIELDS={"article_navigation","article_navigation_sha256"}
ADVISOR_FIELDS={"advisor_principals","advisor_review"}

def email_valid(s):
    return isinstance(s, str) and s == s.casefold() and s.isascii() and bool(re.fullmatch(r"[^\s@]{1,128}@[^\s@]{1,128}", s))

def read_release(path, expected):
    # This is a separate reviewed pack, NOT any of the owner's index formats.
    secure_path(path)
    from .invited_limited_release import SCHEMA,SIZE,parse
    if path.stat().st_size > SIZE or not digest(expected):
        raise ValueError("Release exceeds bounds")
    raw = path.read_bytes()
    if len(raw)>SIZE or sha(raw)!=expected:
        raise ValueError("Release changed")
    doc=json.loads(raw,object_pairs_hook=strict_pairs)
    if doc.get("schema")==SCHEMA:return parse(doc,parse_public_release,email_valid)
    if len(raw)>1024*1024:raise ValueError("Public release exceeds bounds")
    return parse_public_release(doc)

def parse_public_release(doc):
    if set(doc)!={"schema","review_reference","excerpts"} or doc["schema"]!=RELEASE_SCHEMA or not identity(doc["review_reference"]) or not isinstance(doc["excerpts"],list) or len(doc["excerpts"])>500:
        raise ValueError("Explicit independent excerpt review required")
    out={}
    for item in doc["excerpts"]:
        if set(item)!={"evidence","license_review","transfer_approved"} or item["transfer_approved"] is not True or not identity(item["license_review"]):
            raise ValueError("Independent transfer approval required")
        v=item["evidence"]
        if set(v)!={"source","edition","locator","title","text","url","page","doi","attribution","license_url"}:
            raise ValueError("Exact release fields required")
        if v["license_url"] not in LICENSES or not isinstance(v["text"],str) or not 1<=len(v["text"])<=520 or not v["attribution"] or not v["doi"] or type(v["page"]) is not int:
            raise ValueError("Only reviewed CC BY/CC0 bounded excerpts")
        obj=Evidence(**v)
        if obj.id in out:raise ValueError("Duplicate released evidence")
        out[obj.id]=obj
    return out

def has_pending(c):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pending_released'").fetchone())


class Store:
    """Durable per-invitation budgets; all modifying operations serialized by SQLite.

    Only the operator controls rows. OAuth reconnects, parallel sessions and
    process restarts cannot refill the same invitation's allowance.
    """
    def __init__(self,path,authority,release_ids):
        self.path=Path(path)
        self.authority=authority
        self.release_ids=frozenset(release_ids)
        self.recipient_emails=getattr(release_ids,"recipients",None)
        self.recipient_review=getattr(release_ids,"review_reference",None)
        if not self.path.is_file():
            raise ValueError("Initialize the dedicated invitation database first")
        secure_path(self.path)
        with self.tx() as c:
            if c.execute("SELECT authority FROM deployment").fetchall()!=[(authority,)]:
                raise ValueError("Wrong deployment database")
    @staticmethod
    def initialize(path,authority):
        if Path(path).exists() or Path(path).is_symlink():
            raise ValueError("Fresh dedicated database required")
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
        os.close(fd)
        secure_path(Path(path))
        with sqlite3.connect(path) as c:
            c.executescript("""
                CREATE TABLE deployment(authority TEXT NOT NULL);
                CREATE TABLE invitations(
                    id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, subject TEXT UNIQUE,
                    expires INTEGER NOT NULL, enabled INTEGER NOT NULL,
                    approval TEXT NOT NULL, scope_review TEXT,
                    searches INTEGER NOT NULL DEFAULT 0,
                    fetches INTEGER NOT NULL DEFAULT 0,
                    characters INTEGER NOT NULL DEFAULT 0,
                    metadata INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE released(id TEXT NOT NULL, evidence TEXT NOT NULL, PRIMARY KEY(id,evidence), FOREIGN KEY(id) REFERENCES invitations(id));
                CREATE TABLE discovered(id TEXT NOT NULL, evidence TEXT NOT NULL, fetched INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(id,evidence), FOREIGN KEY(id) REFERENCES invitations(id));
            """)
            c.execute("INSERT INTO deployment VALUES (?)",(authority,))
    @contextmanager
    def tx(self):
        # mode=rw means a deleted database cannot be silently recreated.
        if self.path.is_symlink() or (hasattr(self.path,"is_junction") and self.path.is_junction()):raise ValueError("Private database required")
        c=sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw",uri=True,timeout=2,isolation_level=None)
        try:
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT authority FROM deployment").fetchall()!=[(self.authority,)]:
                raise ValueError("Wrong invitation deployment")
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()
    def invite(self,email,approval,expires):
        if not email_valid(email) or not identity(approval) or type(expires) is not int or not time.time()<expires<=time.time()+MAX_DAYS*86400:
            raise ValueError("Exact invitation identity, approval and expiry required")
        import secrets
        p=secrets.token_hex(32)
        with self.tx() as c:
            c.execute("INSERT INTO invitations(id,email,expires,enabled,approval) VALUES(?,?,?,1,?)",(p,email,expires,approval))
        return p
    def enroll(self,email,subject):
        if self.recipient_emails is not None and email not in self.recipient_emails:return None
        if not email_valid(email) or not identity(subject):
            return None
        with self.tx() as c:
            r=c.execute("SELECT id,subject,expires,enabled FROM invitations WHERE email=?",(email,)).fetchone()
            if not r or not r[3] or r[2]<=time.time() or (r[1] is not None and r[1]!=subject):
                return None
            if r[1] is None:
                if c.execute("SELECT id FROM invitations WHERE subject=?",(subject,)).fetchone():
                    return None
                pending=[]
                if has_pending(c):
                    pending=[x[0] for x in c.execute("SELECT evidence FROM pending_released WHERE id=?",(r[0],))]
                    if not set(pending)<=self.release_ids:return None
                c.execute("UPDATE invitations SET subject=? WHERE id=?",(subject,r[0]))
                if pending:
                    c.executemany("INSERT INTO released VALUES (?,?)",[(r[0],i) for i in pending])
                    c.execute("DELETE FROM pending_released WHERE id=?",(r[0],))
            return (r[0],r[2])
    def set_scope(self,email,subject,review,ids):
        if self.recipient_emails is not None and (email not in self.recipient_emails or review!=self.recipient_review):raise ValueError("Exact recipient-reviewed scope required")
        if not email_valid(email) or not identity(subject) or not identity(review) or len(ids)!=len(set(ids)) or not set(ids)<=self.release_ids:
            raise ValueError("Exact reviewed release IDs and verified subject required")
        with self.tx() as c:
            row=c.execute("SELECT id,subject,expires,enabled FROM invitations WHERE email=?",(email,)).fetchone()
            if not row or row[1]!=subject or row[2]<=time.time() or not row[3]:
                raise ValueError("Invitation is not active and bound")
            c.execute("DELETE FROM released WHERE id=?",(row[0],))
            c.executemany("INSERT INTO released VALUES (?,?)",[(row[0],i) for i in ids])
            c.execute("UPDATE invitations SET scope_review=? WHERE id=?",(review,row[0]))
    def approve_existing_release(self,emails,review):
        # Approved exact email invitations may be granted this independently
        # reviewed pack before enrollment. No subject is fabricated or changed;
        # Store.active still requires a genuine signed-identity enrollment.
        if self.recipient_emails is not None and (not set(emails)<=self.recipient_emails or review!=self.recipient_review):raise ValueError("Exact recipient-reviewed scope required")
        if not 1<=len(emails)<=10 or len(set(emails))!=len(emails) or not all(email_valid(e) for e in emails) or not identity(review) or not self.release_ids:
            raise ValueError("Exact approved invitations and nonempty reviewed release required")
        with self.tx() as c:
            selected=[]
            for email in emails:
                row=c.execute("SELECT id,subject,expires,enabled FROM invitations WHERE email=?",(email,)).fetchone()
                if not row or row[2]<=time.time() or not row[3]:raise ValueError("No active exact invitation")
                selected.append((row[0],row[1]))
            # Distinct pending table: preauthorization is NOT a released grant.
            c.execute("CREATE TABLE IF NOT EXISTS pending_released(id TEXT NOT NULL,evidence TEXT NOT NULL,PRIMARY KEY(id,evidence),FOREIGN KEY(id) REFERENCES invitations(id))")
            for pid,sub in selected:
                c.execute("DELETE FROM pending_released WHERE id=?",(pid,))
                c.execute("DELETE FROM released WHERE id=?",(pid,))
                table="released" if sub else "pending_released"
                c.executemany(f"INSERT INTO {table} VALUES (?,?)",[(pid,i) for i in sorted(self.release_ids)])
                c.execute("UPDATE invitations SET scope_review=? WHERE id=?",(review,pid))
        return {"existing_invitees":len(selected),"pending_invitees":sum(sub is None for _,sub in selected),"excerpts_per_invitee":len(self.release_ids),"identity_or_budget_changed":False}
    def revoke(self,email):
        if not email_valid(email):raise ValueError("Exact email required")
        with self.tx() as c:
            if c.execute("UPDATE invitations SET enabled=0 WHERE email=?",(email,)).rowcount!=1:
                raise ValueError("Unknown invitation")
            if has_pending(c):c.execute("DELETE FROM pending_released WHERE id IN (SELECT id FROM invitations WHERE email=?)",(email,))
    def status(self,email):
        with self.tx() as c:
            r=c.execute("SELECT id,email,subject,expires,enabled,searches,fetches,characters,metadata FROM invitations WHERE email=?",(email,)).fetchone()
            if not r:raise ValueError("Unknown invitation")
            result=dict(zip(("id","email","subject","expires","enabled","searches","fetches","characters","metadata"),r))
            result["scope_count"]=c.execute("SELECT COUNT(*) FROM released WHERE id=?",(r[0],)).fetchone()[0]
            if has_pending(c):result["pending_scope_count"]=c.execute("SELECT COUNT(*) FROM pending_released WHERE id=?",(r[0],)).fetchone()[0]
            result["usage"]=budget_usage(c,r[0])
            return result
    def set_limits(self,emails,review,limits):
        if not 1<=len(emails)<=10 or len(set(emails))!=len(emails) or not all(email_valid(e) for e in emails) or not identity(review):raise ValueError("Explicit exact invitation review required")
        if self.recipient_emails is not None and not set(emails)<=self.recipient_emails:raise ValueError("Recipient scope mismatch")
        with self.tx() as c:return budget_override(c,emails,review,limits)
    @staticmethod
    def active(c,p):
        if not isinstance(p,str) or not digest(p):return False
        row=c.execute("SELECT subject,expires,enabled FROM invitations WHERE id=?",(p,)).fetchone()
        return bool(row and row[0] and row[2] and row[1]>time.time())
    @staticmethod
    def charge(c,p,kind,n=1):
        return budget_charge(c,p,kind,n)

class Service:
    def __init__(self,store,rows,catalog,*,receipt_resource=None,article_sections=()):
        self.receipt_resource=receipt_resource
        self.store=store
        self.rows=rows
        self.catalog=catalog
        self.research_workflow=bool(getattr(rows,"limited_ids",None))
        if self.research_workflow:
            from .invited_lexical_cache import ScopedLexicalCache
            self.lexical_cache=ScopedLexicalCache(rows.values())
            from .invited_sections import build_sections
            self.sections=build_sections([rows[i] for i in rows.limited_ids])+tuple(article_sections)
    def advisor_authorize(self,p):
        if p not in getattr(self,"advisor_principals",()):
            raise SafeEvidenceError("ADVISOR_UNAVAILABLE: no separate advisor permission.")
        with self.store.tx() as c:
            if not self.store.active(c,p):raise SafeEvidenceError("ADVISOR_UNAVAILABLE: no active invitation.")
    def advisor_assess(self,p,draft):
        self.advisor_authorize(p)
        from .solution_advisor_mcp import assess
        return assess(draft)
    def advisor_solve(self,p,args):
        self.advisor_authorize(p)
        from .solution_advisor_mcp import solve
        result=solve(*args)
        self.advisor_authorize(p)
        return result
    def decorate(self,item):
        result=item.document()
        if item.id in getattr(self.rows,"limited_ids",()):
            result["metadata"]["sharing_basis"]="recipient_authorized_limited_excerpt_not_open_license"
        return result
    def usage(self,p,_unused=None):
        with self.store.tx() as c:
            if not self.store.active(c,p):raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
            return budget_usage(c,p)
    def scoped_rows(self,c,p):
        ids=[x[0] for x in c.execute("SELECT evidence FROM released WHERE id=?",(p,))]
        return [self.rows[i] for i in ids if i in self.rows]
    def rank(self,p,rows,query):
        from .invited_concepts import acronym_lexical
        repo=MemoryRepository(tuple(Release(x,frozenset({p}),True) for x in rows))
        from functools import partial
        ranker=partial(acronym_lexical,ranker=self.lexical_cache) if self.research_workflow else None
        return EvidenceService(repo,retrieval_mode="bm25",lexical_ranker=ranker).search(p,query)["results"]
    def issue(self,c,p,results):
        if not self.store.active(c,p):raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
        c.executemany("INSERT OR IGNORE INTO discovered(id,evidence) VALUES (?,?)",[(p,r["id"]) for r in results])
        if results:record_success(c,p,"evidence_search")
        if self.receipt_resource:
            for listing in results:listing["url"]=self.receipt_resource+"/receipts/"+listing["id"]
        return results
    def discover_model_terms(self,p,anchor):
        from .invited_concepts import candidate_terms
        anchor,offset=anchor if isinstance(anchor,tuple) else (anchor,0)
        with self.store.tx() as c:
            if not self.store.active(c,p):raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
            if not self.store.charge(c,p,"searches"):raise SafeEvidenceError("SEARCH_LIMIT_REACHED: no searches remaining.")
            candidates,total=candidate_terms(anchor,self.scoped_rows(c,p),with_links=True,with_total=True,offset=offset)
            issued=[v["evidence_candidate"] for v in candidates]
            self.issue(c,p,issued)
            next_offset=offset+len(candidates) if offset+len(candidates)<total else None
            return {"candidates":candidates,"candidate_total":total,"offset":offset,"next_offset":next_offset,"truncated":next_offset is not None,"scope":"candidate_written_acronyms_not_verified_taxonomy"}
    def navigate_sections(self,p,args):
        from .invited_sections import rank_sections,section_listing
        query,source_hint,offset=args
        with self.store.tx() as c:
            if not self.store.active(c,p):raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
            if not self.store.charge(c,p,"searches"):raise SafeEvidenceError("SEARCH_LIMIT_REACHED: no searches remaining.")
            allowed={x[0] for x in c.execute("SELECT evidence FROM released WHERE id=?",(p,))}
            sections,matched,visible=rank_sections(self.sections,query,allowed,source_hint,offset)
            records=[section_listing(v) for v in sections]
            self.issue(c,p,[r[k] for r in records for k in ("toc_evidence","heading_evidence") if r[k] is not None])
            next_offset=offset+len(records) if offset+len(records)<matched else None
            return {"sections":records,"matched_sections":matched,"accessible_verified_sections":visible,"offset":offset,"next_offset":next_offset,"coverage":"partial_verified_contents_navigation_not_exhaustive"}
    def search_many(self,p,queries):
        from .invited_concepts import diversify
        if not 1<=len(queries)<=4 or len(set(queries))!=len(queries) or not all(isinstance(q,str) and 1<=len(q.strip())<=512 for q in queries):raise ValueError("Use one to four distinct standalone queries")
        with self.store.tx() as c:
            if not self.store.active(c,p):raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
            if not self.store.charge(c,p,"searches",len(queries)):raise SafeEvidenceError("SEARCH_LIMIT_REACHED: insufficient search allowance for this batch; check invite usage.")
            rows=self.scoped_rows(c,p)
            groups=diversify([self.rank(p,rows,q) for q in queries],cap=5)
            self.issue(c,p,[r for g in groups for r in g])
            return {"groups":[{"query":q,"results":g} for q,g in zip(queries,groups)],"coverage":"bounded_diversified_candidates_not_complete_evidence"}
    def search(self,p,query):
        with self.store.tx() as c:
            if not self.store.active(c,p):raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
            if not self.store.charge(c,p,"searches"):raise SafeEvidenceError("SEARCH_LIMIT_REACHED: no searches remaining; use already fetched evidence or request an allowance review.")
            return {"results":self.issue(c,p,self.rank(p,self.scoped_rows(c,p),query))}
    def legacy_fetch(self,p,item_id):
        with self.store.tx() as c:
            if not self.store.active(c,p) or not self.store.charge(c,p,"fetches"):
                raise LookupError("Evidence unavailable")
            row=c.execute("SELECT d.fetched FROM discovered d JOIN released r ON r.id=d.id AND r.evidence=d.evidence WHERE d.id=? AND d.evidence=?",(p,item_id)).fetchone()
            item=self.rows.get(item_id)
            if not row or row[0] or item is None or not self.store.charge(c,p,"characters",len(item.text)):
                # Return a non-disclosing error. Charge denied attempts, too.
                result=None
            else:
                c.execute("UPDATE discovered SET fetched=1 WHERE id=? AND evidence=?",(p,item_id))
                result=self.decorate(item) if self.store.active(c,p) else None
                if result is not None:record_success(c,p,"evidence_fetch")
        if result is None:raise LookupError("Evidence unavailable")
        if self.receipt_resource:
            result["url"]=self.receipt_resource+"/receipts/"+result["id"]
            if result["metadata"].get("doi"):
                result["metadata"]["publisher_doi_url"]="https://doi.org/"+result["metadata"]["doi"]
        return result
    def fetch(self,p,item_id):
        if not getattr(self.rows,"limited_ids",None):return self.legacy_fetch(p,item_id)
        with self.store.tx() as c:
            if not self.store.active(c,p):raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
            remaining=budget_usage(c,p)["remaining"]
            if remaining["fetches"]<=0:raise SafeEvidenceError("FETCH_LIMIT_REACHED: no fetches remaining; do not retry IDs. Use existing evidence or request an allowance review.")
            row=c.execute("SELECT d.fetched FROM discovered d JOIN released r ON r.id=d.id AND r.evidence=d.evidence WHERE d.id=? AND d.evidence=?",(p,item_id)).fetchone()
            item=self.rows.get(item_id)
            if not row or item is None:raise SafeEvidenceError("EVIDENCE_UNAVAILABLE: use an ID from your latest authorized search; no unsupported claim.")
            if row[0]:raise SafeEvidenceError("ALREADY_FETCHED: reuse the previously read excerpt or its protected receipt; no new transfer was charged.")
            if remaining["characters"]<len(item.text):raise SafeEvidenceError("CHARACTER_LIMIT_REACHED: this bounded excerpt exceeds the remaining character allowance; do not retry the same ID.")
            if not self.store.charge(c,p,"fetches") or not self.store.charge(c,p,"characters",len(item.text)):
                raise SafeEvidenceError("INVITATION_UNAVAILABLE: no transfer was charged; try again only if still authorized.")
            c.execute("UPDATE discovered SET fetched=1 WHERE id=? AND evidence=?",(p,item_id))
            result=self.decorate(item) if self.store.active(c,p) else None
            if result is None:raise SafeEvidenceError("INVITATION_UNAVAILABLE: current invitation is unavailable.")
            record_success(c,p,"evidence_fetch")
        if self.receipt_resource:
            result["url"]=self.receipt_resource+"/receipts/"+result["id"]
            if result["metadata"].get("doi"):
                result["metadata"]["publisher_doi_url"]="https://doi.org/"+result["metadata"]["doi"]
        return result
    def view_receipt(self,p,item_id):
        # Browser readback is limited to the same authenticated principal and
        # its previously delivered, still-granted excerpt. Never marks fetched,
        # extends scope, consumes another LLM fetch, or exposes a neighboring row.
        if not self.receipt_resource:raise LookupError("Evidence unavailable")
        with self.store.tx() as c:
            ok=self.store.active(c,p) and c.execute("SELECT 1 FROM discovered d JOIN released r ON r.id=d.id AND r.evidence=d.evidence WHERE d.id=? AND d.evidence=? AND d.fetched=1",(p,item_id)).fetchone()
            item=self.rows.get(item_id)
            if not ok or item is None:raise LookupError("Evidence unavailable")
            return self.decorate(item)
    def discover(self,p,query):
        with self.store.tx() as c:
            if not self.store.active(c,p) or not self.store.charge(c,p,"metadata"):
                return {"scope":"public_metadata_only","publications":[]}
            result=self.catalog.discover(p,query)
            if result["publications"] and self.store.active(c,p):record_success(c,p,"metadata_discover")
            return result
    def describe(self,p,doi):
        with self.store.tx() as c:
            if not self.store.active(c,p) or not self.store.charge(c,p,"metadata"):
                return {"scope":"public_metadata_only","publication":None}
            result=self.catalog.describe(p,doi)
            if result["publication"] is not None and self.store.active(c,p):record_success(c,p,"metadata_describe")
            return result

class Verifier:
    def __init__(self,s):self.policy=SimpleNamespace(issuer=s.issuer,resource=s.resource)
    async def verify_token(self,token):
        x=REQUEST.get()
        if not x or not hmac.compare_digest(x["token"],token):return None
        return AccessToken(token=token,client_id="invited-access-identity",subject=x["sub"],scopes=["evidence:read"],resource=self.policy.resource,expires_at=x["exp"],claims={"evidence_principal":x["id"]})

class Gate:
    def __init__(self,app,s,keys,store,*,inline_receipts=False):
        self.app=app;self.s=s;self.keys=keys;self.store=store;self.inline_receipts=inline_receipts
    async def __call__(self,scope,receive,send):
        path=scope.get("path","")
        if scope["type"]!="http" or not (path=="/mcp" or self.inline_receipts and re.fullmatch(r"/mcp/receipts/ev1_[0-9a-f]{64}",path)):
            return await self.app(scope,receive,send)
        h=scope.get("headers",())
        try:
            assertions=[v for k,v in h if k.lower()==b"cf-access-jwt-assertion"]
            if len(assertions)!=1 or len(assertions[0])>16384:raise ValueError("Invalid assertion")
            token=assertions[0].decode("ascii")
            auth=[v.decode("ascii") for k,v in h if k.lower()==b"authorization"]
            if len(auth)>1 or auth and not re.fullmatch(r"Bearer oauth:[A-Za-z0-9._~-]{12,2048}",auth[0]):
                raise ValueError("Unexpected external Authorization")
            head=jwt.get_unverified_header(token)
            if head.get("alg")!="RS256" or not identity(head.get("kid")) or set(head)-{"alg","kid","typ"}:
                raise ValueError("Invalid JWT header")
            x=jwt.decode(token,await self.keys(head["kid"]),algorithms=["RS256"],audience=self.s.audience,issuer=self.s.issuer,options={"require":["exp","iat","nbf","aud","iss","sub","email","type"]})
            if x["aud"]!=[self.s.audience] or x["type"]!="app" or type(x["exp"]) is not int or x["exp"]<=time.time() or not isinstance(x["email"],str) or not x["email"].isascii():
                raise ValueError("Invalid Access claims")
            p=self.store.enroll(x["email"].casefold(),x["sub"])
            if not p:raise ValueError("Invitation unavailable")
            internal=sha((token+":"+p[0]).encode("ascii"))
            mark=REQUEST.set(dict(token=internal,sub=x["sub"],id=p[0],exp=min(x["exp"],p[1])))
            scope=dict(scope,headers=[(k,v) for k,v in h if k.lower()!=b"authorization"]+[(b"authorization",("Bearer "+internal).encode("ascii"))])
        except Exception:
            if self.inline_receipts and path.startswith("/mcp/receipts/"):
                from .receipts import STANDARD
                from starlette.responses import PlainTextResponse
                return await PlainTextResponse("Sign in with your invited account to view this excerpt.",status_code=401,headers=STANDARD)(scope,receive,send)
            return await JSONResponse({"status":"unauthorized"},status_code=401,headers={"Cache-Control":"no-store, private"})(scope,receive,send)
        try:await self.app(scope,receive,send)
        finally:REQUEST.reset(mark)

class InlineReceipts:
    def __init__(self,app,service):
        from threading import BoundedSemaphore
        self.app=app;self.service=service;self.slots=BoundedSemaphore(4)
    async def __call__(self,scope,receive,send):
        from .receipts import STANDARD,render
        from starlette.responses import HTMLResponse,PlainTextResponse
        import anyio
        match=re.fullmatch(r"/mcp/receipts/(ev1_[0-9a-f]{64})",scope.get("path",""))
        if not match:return await self.app(scope,receive,send)
        ctx=REQUEST.get()
        if scope.get("method")!="GET" or scope.get("query_string"):
            out=PlainTextResponse("Evidence unavailable",status_code=404,headers=STANDARD)
        elif not ctx or ctx["exp"]<=time.time():
            out=PlainTextResponse("Evidence unavailable",status_code=401,headers=STANDARD)
        elif not self.slots.acquire(blocking=False):
            out=PlainTextResponse("Service unavailable",status_code=503,headers=STANDARD)
        else:
            try:
                doc=await anyio.to_thread.run_sync(self.service.view_receipt,ctx["id"],match.group(1))
                if ctx["exp"]<=time.time():raise LookupError("Evidence unavailable")
                out=HTMLResponse(render(doc,publisher_link=False),headers=STANDARD)
            except LookupError:
                out=PlainTextResponse("Evidence unavailable or permission expired. Sign in with the original invited account.",status_code=404,headers=STANDARD)
            except Exception:
                out=PlainTextResponse("Service unavailable",status_code=503,headers=STANDARD)
            finally:self.slots.release()
        return await out(scope,receive,send)


class GuideAssets:
    """Only two hash-pinned static files behind the same invitation identity."""
    def __init__(self,app,s):
        self.app=app
        self.assets={}
        if hasattr(s,"guide"):
            for path,digest_value,route,media in ((s.guide,s.guide_sha256,"/connect","text/html"),(s.guide_qr,s.guide_qr_sha256,"/Connect-QR.svg","image/svg+xml")):
                raw=path.read_bytes()
                if not 1<=len(raw)<=65536 or sha(raw)!=digest_value:raise ValueError("Connection guide changed")
                self.assets[route]=(raw,media)
    async def __call__(self,scope,receive,send):
        route=scope.get("ecargo_invited_guide")
        if route is None:return await self.app(scope,receive,send)
        if scope["type"]!="http" or scope["method"]!="GET" or route not in self.assets:
            return await JSONResponse({"status":"unavailable"},status_code=404)(scope,receive,send)
        raw,media=self.assets[route]
        return await Response(raw,media_type=media,headers={
            "Cache-Control":"no-store, private","X-Content-Type-Options":"nosniff",
            "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            "Referrer-Policy":"no-referrer"})(scope,receive,send)

class GuideRoutes:
    """Map only named static routes through the unchanged canonical TLS guard
    and the exact JWT/DB gate. No bypass or alternate authentication path."""
    def __init__(self,app,enabled):self.app=app;self.enabled=enabled
    async def __call__(self,scope,receive,send):
        path=scope.get("path")
        if self.enabled and scope.get("type")=="http" and path in {"/connect","/Connect-QR.svg"}:
            scope=dict(scope,path="/mcp",raw_path=b"/mcp",ecargo_invited_guide=path)
        return await self.app(scope,receive,send)

def read_config(path):
    root=secure_path(path.parent,directory=True);secure_path(path)
    if path.stat().st_size>16384:raise ValueError("Config too large")
    doc=json.loads(path.read_bytes(),object_pairs_hook=strict_pairs)
    if set(doc) not in tuple(FIELDS|g|a|v for g in (set(),GUIDE_FIELDS) for a in (set(),ARTICLE_FIELDS) for v in (set(),ADVISOR_FIELDS)) or doc["profile"]!=PROFILE:raise ValueError("Exact invited profile required")
    if "advisor_principals" in doc:
        p=doc["advisor_principals"]
        if not isinstance(p,list) or not 1<=len(p)<=3 or not all(digest(x) for x in p) or len(set(p))!=len(p) or not identity(doc["advisor_review"]):raise ValueError("Explicit advisor scope review required")
    _dns_https(doc["resource"],resource=True)
    if not re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,62}\.cloudflareaccess\.com",doc["issuer"]):
        raise ValueError("Exact Access issuer required")
    if not all(digest(doc[k]) for k in ("audience","catalog_sha256","release_sha256")) or type(doc["listen_port"]) is not int or not 1024<=doc["listen_port"]<=65535:
        raise ValueError("Explicit audience/hash/port required")
    authority=sha(canonical({k:doc[k] for k in ("profile","resource","issuer","audience","catalog_sha256","release_sha256")}))
    guide_keys=("guide","guide_qr") if "guide" in doc else ()
    if guide_keys and not all(digest(doc[k]) for k in ("guide_sha256","guide_qr_sha256")):raise ValueError("Pinned guide hashes required")
    article_keys=("article_navigation",) if "article_navigation" in doc else ()
    if article_keys and not digest(doc["article_navigation_sha256"]):raise ValueError("Pinned article structure hash required")
    file_keys=("catalog","release","database","server_certificate","server_private_key")+guide_keys+article_keys
    for k in file_keys:
        if not safe_filename(doc[k]):raise ValueError("Exact dedicated filenames required")
        doc[k]=root/doc[k]
        if k!="database" or doc[k].exists():secure_path(doc[k])
    if len({doc[k] for k in file_keys})!=len(file_keys):
        raise ValueError("Distinct files required")
    return SimpleNamespace(**doc,authority=authority)

def require_not_retired(config):
    """Local accidental-start guard, NOT a distributed lease.

    Any marker directory entry (even a dangling link or malformed file) blocks
    starts. Never implicitly remove it or restore a retired state snapshot.
    """
    if os.path.lexists(Path(config).parent/"retired-origin.json"):
        raise ValueError("Retired origin directory must not be started")


def assemble(s,store,rows,catalog,*,key_loader=None,bounded_queue=False,inline_receipts=False,stream_compat=False,transport_diagnostics=None):
    if getattr(rows,"limited_ids",None) and not inline_receipts:raise ValueError("Private excerpts require inline citation route")
    article_sections=()
    if hasattr(s,"article_navigation"):
        if not getattr(rows,"limited_ids",None):raise ValueError("Recipient-specific structure requires limited release")
        from .invited_article_structure import read_article_structure
        article_sections=read_article_structure(s.article_navigation,s.article_navigation_sha256,rows,s.release_sha256)
    service=Service(store,rows,catalog,receipt_resource=s.resource if inline_receipts else None,article_sections=article_sections)
    if hasattr(s,"advisor_principals"):
        service.advisor_principals=frozenset(s.advisor_principals)
        with store.tx() as c:
            known={x[0] for x in c.execute("SELECT id FROM invitations")}
        if not service.advisor_principals<=known:raise ValueError("Advisor permission requires exact existing invitation IDs")
    def resolve(token):
        if token is None or token.client_id!="invited-access-identity" or token.resource!=s.resource:return None
        return (token.claims or {}).get("evidence_principal")
    app=protected_app(service,Verifier(s),access_context=resolve,public_bibliography=service,related_evidence_guidance=True,streaming_post=stream_compat)
    import anyio
    async def check_active():
        ctx=REQUEST.get()
        if not ctx or ctx["exp"]<=time.time():return False
        def current():
            with store.tx() as c:return store.active(c,ctx["id"])
        try:return await anyio.to_thread.run_sync(current)
        except Exception:return False
    if bounded_queue:
        from .invited_admission import BoundedQueuedAdmission
        app.add_middleware(BoundedQueuedAdmission,check_active=check_active)
    else:app.add_middleware(Admission)
    if stream_compat:
        from .invited_stream_compat import StandaloneGetStream
        app=StandaloneGetStream(app,s.resource,check_active)
    assets=GuideAssets(app,s)
    inner=InlineReceipts(assets,service) if inline_receipts else assets
    outer=GuideRoutes(RemoteOriginGuard(Gate(inner,s,key_loader or Keys(s.issuer),store,inline_receipts=inline_receipts),s.resource),bool(assets.assets))
    if transport_diagnostics is not None:
        from .invited_stream_compat import AggregateTransportDiagnostics
        outer=AggregateTransportDiagnostics(outer,transport_diagnostics)
    return outer

def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument("--config",required=True,type=Path);p.add_argument("--enable-invited-origin",action="store_true")
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("init");serve=sub.add_parser("serve",allow_abbrev=False);serve.add_argument("--enable-bounded-invited-queue",action="store_true");serve.add_argument("--enable-inline-receipts",action="store_true");serve.add_argument("--enable-stream-compat",action="store_true")
    inv=sub.add_parser("invite");inv.add_argument("--email",required=True);inv.add_argument("--approval",required=True);inv.add_argument("--hours",type=int,required=True);inv.add_argument("--confirm",required=True)
    sc=sub.add_parser("scope");sc.add_argument("--email",required=True);sc.add_argument("--subject",required=True);sc.add_argument("--review",required=True);sc.add_argument("--evidence-id",action="append",default=[]);sc.add_argument("--confirm",required=True)
    apr=sub.add_parser("approve-existing-release",allow_abbrev=False);apr.add_argument("--email",action="append",required=True);apr.add_argument("--review",required=True);apr.add_argument("--expect-release-sha256",required=True);apr.add_argument("--confirm",required=True)
    rv=sub.add_parser("revoke");rv.add_argument("--email",required=True);rv.add_argument("--confirm",required=True)
    st=sub.add_parser("status");st.add_argument("--email",required=True)
    lim=sub.add_parser("set-invitation-limits",allow_abbrev=False);lim.add_argument("--email",action="append",required=True);lim.add_argument("--searches",type=int,required=True);lim.add_argument("--fetches",type=int,required=True);lim.add_argument("--characters",type=int,required=True);lim.add_argument("--review",required=True);lim.add_argument("--confirm",required=True)
    a=p.parse_args()
    try:
        if not a.enable_invited_origin:raise ValueError("Explicit opt-in required")
        s=read_config(a.config)
        if a.action=="serve":require_not_retired(a.config)
        rows=read_release(s.release,s.release_sha256);catalog=PublicBibliography(s.catalog,s.catalog_sha256);catalog.ready()
        if a.action=="init":Store.initialize(s.database,s.authority);return 0
        store=Store(s.database,s.authority,rows)
        if a.action=="invite":
            if a.confirm!="APPROVE INVITATION":raise ValueError("Confirmation required")
            store.invite(a.email,a.approval,int(time.time())+a.hours*3600)
        elif a.action=="scope":
            if a.confirm!="APPROVE EXCERPT SCOPE":raise ValueError("Confirmation required")
            store.set_scope(a.email,a.subject,a.review,a.evidence_id)
        elif a.action=="approve-existing-release":
            if a.confirm!="APPROVE EXISTING INVITED RELEASE" or a.expect_release_sha256!=s.release_sha256:raise ValueError("Exact release approval required")
            print(json.dumps(store.approve_existing_release(a.email,a.review)))
        elif a.action=="revoke":
            if a.confirm!="REVOKE INVITATION":raise ValueError("Confirmation required")
            store.revoke(a.email)
        elif a.action=="status":print(json.dumps(store.status(a.email)))
        elif a.action=="set-invitation-limits":
            if a.confirm!="APPROVE EXACT INVITATION LIMITS":raise ValueError("Exact explicit allowance approval required")
            print(json.dumps(store.set_limits(a.email,a.review,dict(searches=a.searches,fetches=a.fetches,characters=a.characters,metadata=100))))
        elif a.action=="serve":
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(str(s.server_certificate),str(s.server_private_key),password="")
            from uvicorn import Server
            Server(server_config(assemble(s,store,rows,catalog,bounded_queue=a.enable_bounded_invited_queue,inline_receipts=a.enable_inline_receipts,stream_compat=a.enable_stream_compat,transport_diagnostics=a.config.parent/"transport-diagnostics.json" if a.enable_stream_compat else None),SimpleNamespace(managed=s,listen_port=s.listen_port))).run()
        return 0
    except Exception:p.exit(1,"Invited origin or operator action refused.\n")
if __name__=="__main__":raise SystemExit(main())
