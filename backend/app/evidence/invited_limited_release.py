"""Recipient-specific, operator-authorized bounded evidence; never public licensing.

This is an explicitly distinct immutable manifest, not the owner-only index.
The read-only source capability remains unchanged. A private release is usable
only by its exact named approved recipients, after signed identity binding.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from .owner_private_scope import canonical, sha
from .owner_private_remote import digest, identity, strict_pairs
from .service import Evidence

SCHEMA="invited-recipient-limited-excerpts-v1"
SIZE=8*1024*1024
MAX=10000
LIMIT=520

class RecipientRows(dict):
    def __init__(self, *args, recipients, review_reference, limited_ids, **kwargs):
        super().__init__(*args,**kwargs)
        self.recipients=frozenset(recipients)
        self.review_reference=review_reference
        self.limited_ids=frozenset(limited_ids)

def parse(doc, public_parser, email_valid):
    expected={"schema","review_reference","recipient_emails","owner_index_sha256","public_release_sha256","public_release","limited_excerpts"}
    if set(doc)!=expected or doc["schema"]!=SCHEMA or not identity(doc["review_reference"]) or not digest(doc["owner_index_sha256"]) or not digest(doc["public_release_sha256"]):
        raise ValueError("Separate explicit recipient release required")
    emails=doc["recipient_emails"]
    if not isinstance(emails,list) or not 1<=len(emails)<=10 or len(set(emails))!=len(emails) or not all(email_valid(e) for e in emails):
        raise ValueError("Exact approved identities required")
    pub=doc["public_release"]
    if sha(canonical(pub))!=doc["public_release_sha256"]:
        raise ValueError("Embedded public release hash mismatch")
    public=public_parser(pub)
    entries=doc["limited_excerpts"]
    if not isinstance(entries,list) or not 1<=len(entries)<=MAX or len(public)+len(entries)>MAX:
        raise ValueError("Bounded release required")
    out=dict(public); limited=set()
    for row in entries:
        if set(row)!={"source","edition","locator","title","text","url","page","doi","isbn"}:
            raise ValueError("Exact limited excerpt fields required")
        loc=re.fullmatch(r"(?:[a-z0-9.-]+/)?p([1-9]\d*):(\d+)-(\d+)",row["locator"])
        if not loc or type(row["page"]) is not int or row["page"]!=int(loc[1]) or int(loc[3])-int(loc[2])!=len(row["text"]) or not 1<=len(row["text"])<=LIMIT or not (row["doi"] or row["isbn"]):
            raise ValueError("Exact bounded source offset and provenance required")
        # Only a local sentinel URL; actual wire always replaces it with receipt.
        if row["url"]!=f"https://owner-local.invalid/document/{row['source']}#page={row['page']}":
            raise ValueError("No external or local file body URL")
        ev=Evidence(**row)
        if ev.id in out:raise ValueError("Duplicate/inconsistent evidence")
        out[ev.id]=ev;limited.add(ev.id)
    return RecipientRows(out,recipients=emails,review_reference=doc["review_reference"],limited_ids=limited)

def windowed(source):
    """Exact word-boundary bounded windows; no invented or normalized passage."""
    loc=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",source.locator)
    if not loc or int(loc[3])-int(loc[2])!=len(source.text):raise ValueError("Invalid signed index locator")
    t=source.text; n=len(t); lo=0
    while lo<n:
        while lo<n and t[lo].isspace():lo+=1
        if lo>=n:break
        hi=min(lo+LIMIT,n)
        if hi<n and not t[hi].isspace():
            split=max(t.rfind(" ",lo+LIMIT//2,hi),t.rfind("\n",lo+LIMIT//2,hi),t.rfind("\t",lo+LIMIT//2,hi))
            if split>lo:hi=split
        while hi>lo and t[hi-1].isspace():hi-=1
        if hi<=lo:raise ValueError("No bounded source window")
        a=int(loc[2])+lo; b=int(loc[2])+hi
        yield Evidence(source.source,source.edition,f"{loc[1]}{a}-{b}",source.title,t[lo:hi],source.url,source.page,source.doi,source.isbn)
        if hi>=n:break
        lo=hi

def records(repo):
    """Local-only deterministic build; never exposes source document paths."""
    result={}
    for source in repo.visible(repo.capability):
        for row in windowed(source):
            result[row.id]=row
    return tuple(result[k] for k in sorted(result))

def evidence_fields(e):
    return {k:getattr(e,k) for k in ("source","edition","locator","title","text","url","page","doi","isbn")}
