"""Explicit public bibliographic discovery, separate from evidence permission.

An operator may curate public DOI/title/author/publisher/year/license labels.
No source texts, abstracts, local IDs, files, edition hashes, recipients or
evidence membership are accepted. This catalog never creates a grant.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from .identifiers import candidates, occurrences

SCHEMA="ecargo-public-bibliography-v1"
SCOPE="public_metadata_only"
LICENSE_CLASSES=frozenset({
    "publisher-standard-vor","cc-by-nc-nd-4.0-vor","tdm-record-not-redistribution",
    "cc-by-4.0-vor-metadata","other-or-unverified",
})
FIELDS=frozenset({"doi","title","authors","publisher","year","license_class"})
MAX_PUBLICATIONS=128
MAX_BYTES=128*1024

def _unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError("Duplicate bibliographic field")
        out[key]=value
    return out


def _invalid_constant(_):
    raise ValueError("Non-finite metadata value")


def _stamp(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns,info.st_mode,info.st_uid)


def _read_file(path):
    # Windows may briefly expose inconsistent change timestamps after close.
    # Never accept the unstable read. Retry with a new handle and the full
    # original stable-read requirements; callers still check the reviewed SHA.
    for attempt in range(3 if os.name == "nt" else 1):
        try:
            return _read_file_once(path)
        except _TransientCatalogTimestamp:
            if attempt == 2 or os.name != "nt":
                raise ValueError("Catalog changed during read") from None
            import time
            time.sleep(0.05)
    raise ValueError("Catalog changed during read")


class _TransientCatalogTimestamp(ValueError):
    pass


def _read_file_once(path):
    # Same bounded stable read policy as other protected operator files, but no
    # dependency on the local stdio evidence pack or its transfer entrypoint.
    if path.is_symlink():raise ValueError("Invalid catalog file")
    flags=os.O_RDONLY | getattr(os,"O_BINARY",0) | getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0)
    with os.fdopen(os.open(path,flags),"rb") as stream:
        first=os.fstat(stream.fileno())
        if (not stat.S_ISREG(first.st_mode) or first.st_size>MAX_BYTES
                or (os.name=="posix" and (first.st_uid!=os.getuid() or first.st_mode&0o077))):
            raise ValueError("Invalid private operator catalog")
        data=stream.read(MAX_BYTES+1)
        last=os.fstat(stream.fileno())
        current=path.stat(follow_symlinks=False)
        stamps=tuple(_stamp(x) for x in (first,last,current))
        if len(data)!=first.st_size or len(data)>MAX_BYTES:
            raise ValueError("Catalog changed during read")
        if not stamps[0]==stamps[1]==stamps[2]:
            # Only isolated st_ctime_ns disagreement can trigger a fresh read.
            # No other metadata change is retried; no mismatch is accepted.
            if os.name == "nt" and len({s[:4]+s[5:] for s in stamps})==1:
                raise _TransientCatalogTimestamp("Catalog timestamp unsettled")
            raise ValueError("Catalog changed during read")
    return data


def _text(v,limit):
    return isinstance(v,str) and 1<=len(v)<=limit and v.strip()==v and v.isprintable()

def _tokens(v):
    return set(re.findall(r"[^\W_]+",v.casefold()))

def parse_catalog(raw):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:
        raise ValueError("Public bibliography exceeds bounds")
    doc=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique,parse_constant=_invalid_constant)
    if (not isinstance(doc,dict) or set(doc)!={"schema","scope","publications"}
            or doc["schema"]!=SCHEMA or doc["scope"]!=SCOPE
            or not isinstance(doc["publications"],list)
            or len(doc["publications"])>MAX_PUBLICATIONS):
        raise ValueError("Invalid bibliography policy")
    out={}
    for row in doc["publications"]:
        if not isinstance(row,dict) or set(row)!=FIELDS:
            raise ValueError("Only public bibliographic fields allowed")
        doi=row["doi"]
        if (not _text(doi,256) or doi!=doi.casefold() or not re.fullmatch(r"10\.\d{4,9}/[A-Za-z0-9._;()/:\-]+",doi)
                or doi in out or not _text(row["title"],512)
                or not isinstance(row["authors"],list) or not 1<=len(row["authors"])<=64
                or not all(_text(x,256) for x in row["authors"])
                or not _text(row["publisher"],160)
                or type(row["year"]) is not int or not 1800<=row["year"]<=2100
                or row["license_class"] not in LICENSE_CLASSES):
            raise ValueError("Invalid bibliographic metadata")
        out[doi]=dict(row,landing_url="https://doi.org/"+doi,
                      access_scope=SCOPE,passage_access="not_conveyed_by_catalog")
    return out

class PublicBibliography:
    def __init__(self,path,expected_sha256):
        self.path=Path(path)
        if not self.path.is_absolute() or not isinstance(expected_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_sha256):
            raise ValueError("Explicit reviewed bibliographic digest required")
        self.expected_sha256=expected_sha256

    def _snapshot(self):
        raw=_read_file(self.path)
        if len(raw)>MAX_BYTES or hashlib.sha256(raw).hexdigest()!=self.expected_sha256:
            raise ValueError("Bibliography changed; re-review required")
        return parse_catalog(raw)

    def ready(self):
        self._snapshot()

    def discover(self,principal,query):
        if principal is None:return {"scope":SCOPE,"publications":[]}
        if not isinstance(query,str) or not 1<=len(query.strip())<=512 or len(query)>512:
            raise ValueError("Invalid publication query")
        try:rows=self._snapshot()
        except (OSError,ValueError,TypeError,UnicodeError):
            return {"scope":SCOPE,"publications":[]}
        explicit=occurrences(query)
        if explicit:
            keys={value for kind,value in candidates(explicit) if kind=="doi"}
            selected=[rows[k] for k in sorted(keys&set(rows))]
        else:
            q=_tokens(query);scores=[]
            for k,row in rows.items():
                title=_tokens(row["title"]);authors=_tokens(" ".join(row["authors"]))
                score=2*len(q&title)+len(q&authors)+len(q&_tokens(row["publisher"]))
                if score:scores.append((-score,k))
            selected=[rows[k] for _,k in sorted(scores)]
        return {"scope":SCOPE,"publications":selected[:10]}

    def describe(self,principal,doi):
        if principal is None:return {"scope":SCOPE,"publication":None}
        if not isinstance(doi,str) or len(doi)>256:
            raise ValueError("Invalid publication identifier")
        try:record=self._snapshot().get(doi.strip().casefold())
        except (OSError,ValueError,TypeError,UnicodeError):record=None
        return {"scope":SCOPE,"publication":record}
