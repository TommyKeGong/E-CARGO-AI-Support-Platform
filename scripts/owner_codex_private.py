"""Bounded one-answer owner-authorized private MCP STDIO; never public or bulk export."""
from __future__ import annotations
import argparse
import asyncio
import hashlib
import json
import logging
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_corpus import OwnerCorpusRepository
from app.evidence.service import Evidence, EvidenceService
from app.evidence.mcp_adapter import make_server

RECIPIENT="owner-signed-in-openai-codex-private-research"
SCHEMA="owner-codex-one-answer-v1"
MAX_SEARCH=6
MAX_FETCH=4
MAX_CALLS=10
MAX_CHARS=520
MAX_TOTAL=2080
TTL=240


def sha(raw):return hashlib.sha256(raw).hexdigest()


def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()


def excerpt(source,query):
    """Produce an exact contiguous, bounded slice; never postprocess source text."""
    text=source.text
    if len(text)<=MAX_CHARS:lo,hi=0,len(text)
    else:
        words={w.casefold() for w in re.findall(r"[^\W_]+",query) if len(w)>=3}
        hits=[m.start() for m in re.finditer(r"[^\W_]+",text) if m.group().casefold() in words]
        choices={0,*[max(0,min(len(text)-MAX_CHARS,i-MAX_CHARS//3)) for i in hits]}
        def score(i):
            chunk=text[i:i+MAX_CHARS]
            terms=[w.casefold() for w in re.findall(r"[^\W_]+",chunk)]
            return (len(words.intersection(terms)),sum(w in words for w in terms),-i)
        lo=max(choices,key=score);hi=min(len(text),lo+MAX_CHARS)
    match=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",source.locator)
    if not match or int(match[3])-int(match[2])!=len(text):raise ValueError("Invalid source locator")
    locator=f"{match[1]}{int(match[2])+lo}-{int(match[2])+hi}"
    url="https://doi.org/"+quote(source.doi,safe="/.:()-_") if source.doi else source.url
    return Evidence(source.source,source.edition,locator,source.title,text[lo:hi],url,source.page,source.doi,source.isbn)


class BoundedService:
    def __init__(self,index,index_sha,grant,grant_sha,receipt):
        self.repo=OwnerCorpusRepository(index,index_sha)
        self.index_sha=index_sha
        self.base=EvidenceService(self.repo,retrieval_mode="bm25")
        self.grant=grant;self.digest=grant_sha;self.receipt=receipt
        self.lock=threading.Lock();self.calls=0;self.searches=0;self.fetches=0;self.chars=0
        self.candidates={};self.sent=set()
        if not self.active():raise ValueError("No exact active grant")

    def active(self):
        try:
            if self.grant.is_symlink() or self.grant.stat().st_size>2048:return False
            raw=self.grant.read_bytes()
            if sha(raw)!=self.digest:return False
            x=json.loads(raw)
            if set(x)!={"schema","recipient","index_sha256","approval","question_sha256","nonce","expires_at"}:return False
            return (x["schema"]==SCHEMA and x["recipient"]==RECIPIENT and x["index_sha256"]==self.index_sha
                and isinstance(x["approval"],str) and 1<=len(x["approval"])<=128
                and all(isinstance(x[k],str) and re.fullmatch(r"[0-9a-f]{64}",x[k]) for k in ("question_sha256","nonce"))
                and type(x["expires_at"]) is int and time.time()<x["expires_at"]<=time.time()+TTL+5)
        except (OSError,ValueError,TypeError,UnicodeError):return False

    def append(self,obj):
        # Local metadata-only receipt. The STDIO host receives no receipt path.
        with self.receipt.open("a",encoding="utf-8") as f:f.write(json.dumps(obj,sort_keys=True)+"\n")

    def search(self,principal,query):
        with self.lock:
            if principal!=RECIPIENT or not self.active() or self.calls>=MAX_CALLS or self.searches>=MAX_SEARCH:return {"results":[]}
            self.calls+=1;self.searches+=1
            try:rank=self.base.search(self.repo.capability,query)["results"]
            except ValueError:return {"results":[]}
            result=[]
            for r in rank:
                raw=self.repo.visible(self.repo.capability,item_id=r["id"])
                if len(raw)!=1:continue
                x=excerpt(raw[0],query);self.candidates[x.id]=(r["id"],x)
                result.append(x.listing())
            if not self.active():return {"results":[]}
            self.append({"tool":"search","candidate_ids":[r["id"] for r in result],"count":len(result)})
            return {"results":result}

    def deny(self,item_id,reason):
        if self.active():
            self.append({"tool":"fetch_denied","id_sha256":sha(str(item_id).encode()),"reason":reason})
        raise LookupError("Evidence unavailable")

    def fetch(self,principal,item_id):
        with self.lock:
            if principal!=RECIPIENT or not self.active():raise LookupError("Evidence unavailable")
            if self.calls>=MAX_CALLS or self.fetches>=MAX_FETCH:self.deny(item_id,"budget")
            self.calls+=1
            if item_id in self.sent or item_id not in self.candidates:self.deny(item_id,"unknown-or-repeated")
            original,expected=self.candidates[item_id]
            rows=self.repo.visible(self.repo.capability,item_id=original)
            if len(rows)!=1:raise LookupError("Evidence unavailable")
            src=rows[0];m=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",src.locator);n=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",expected.locator)
            if not m or not n or m[1]!=n[1] or src.edition!=expected.edition:raise LookupError("Evidence unavailable")
            lo=int(n[2])-int(m[2]);hi=int(n[3])-int(m[2])
            if not (0<=lo<hi<=len(src.text)) or src.text[lo:hi]!=expected.text or len(expected.text)>MAX_CHARS or self.chars+len(expected.text)>MAX_TOTAL or not self.active():
                raise LookupError("Evidence unavailable")
            self.fetches+=1;self.chars+=len(expected.text);self.sent.add(item_id)
            self.append({"tool":"fetch","id":item_id,"source":src.source,"doi":expected.doi,"page":expected.page,"edition":expected.edition,
                         "locator":expected.locator,"excerpt_sha256":sha(expected.text.encode()),"chars":len(expected.text)})
            return expected.document()

    def close(self):self.repo.revoke()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index",required=True,type=Path);p.add_argument("--index-sha",required=True)
    p.add_argument("--grant",required=True,type=Path);p.add_argument("--grant-sha",required=True);p.add_argument("--receipt",required=True,type=Path)
    a=p.parse_args();logging.disable(logging.CRITICAL)
    try:
        if not all(x.is_absolute() for x in (a.index,a.grant,a.receipt)) or a.receipt.parent!=a.grant.parent or a.receipt.exists():
            raise ValueError("New private session required")
        s=BoundedService(a.index,a.index_sha,a.grant,a.grant_sha,a.receipt)
        try:asyncio.run(make_server(s,lambda:RECIPIENT).run_stdio_async())
        finally:s.close()
    except KeyboardInterrupt:return 0
    except Exception:
        p.exit(1,"Private evidence session unavailable.\n")
    return 0

if __name__=="__main__":raise SystemExit(main())