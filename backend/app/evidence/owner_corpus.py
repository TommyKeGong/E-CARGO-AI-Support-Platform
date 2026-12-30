"""Private on-device corpus bridge. Not an external-transfer MCP runtime.

The owner-only capability is process-local; no public/stdio server entrypoint.
Unknown source rights remain external-transfer false. This reuses the normal
EvidenceService ranker/adapter without /ask, an LLM, database mutation or a model.
"""
from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

from .identifiers import evidence_keys, validate_candidates
from .service import Evidence

SCHEMA = "ecargo-owner-corpus-v1"
PROFILE = "pypdf-7.2.0-nfkc-v1-350w50o"
SCHEMA_V2 = "ecargo-owner-corpus-v2"
PROFILE_V2 = "owner-reviewed-local-mixed-v2"
OCR_PROFILE = "winrt-en-us-216dpi-nfkc-v1-350w50o"
DDL = """
CREATE TABLE meta (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE documents (
  doc_id TEXT PRIMARY KEY, edition TEXT UNIQUE NOT NULL, filename TEXT NOT NULL,
  display_title TEXT NOT NULL, page_count INTEGER NOT NULL CHECK(page_count>0),
  authors_json TEXT NOT NULL, doi TEXT, isbn TEXT,
  local_display INTEGER NOT NULL CHECK(local_display=1),
  external_transfer INTEGER NOT NULL CHECK(external_transfer=0)
);
CREATE TABLE pages (
  doc_id TEXT NOT NULL REFERENCES documents(doc_id), page INTEGER NOT NULL,
  page_sha TEXT, chars INTEGER NOT NULL, status TEXT NOT NULL,
  historic_chunks INTEGER NOT NULL, noise_chars INTEGER NOT NULL,
  PRIMARY KEY(doc_id,page)
);
CREATE TABLE spans (
  id TEXT PRIMARY KEY, doc_id TEXT NOT NULL, page INTEGER NOT NULL,
  start_char INTEGER NOT NULL, end_char INTEGER NOT NULL,
  text TEXT NOT NULL, text_sha TEXT NOT NULL,
  external_transfer INTEGER NOT NULL CHECK(external_transfer=0),
  FOREIGN KEY(doc_id,page) REFERENCES pages(doc_id,page),
  UNIQUE(doc_id,page,start_char,end_char)
);
CREATE INDEX spans_document ON spans(doc_id,page);
"""
SELECT = """
SELECT s.id,s.doc_id,s.page,s.start_char,s.end_char,s.text,s.text_sha,
       d.edition,d.display_title,d.doi,d.isbn
FROM spans s JOIN documents d ON d.doc_id=s.doc_id
WHERE d.local_display=1 AND d.external_transfer=0 AND s.external_transfer=0
"""


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def file_digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def local_citation(doc_id: str, page: int) -> str:
    # Explicitly NON-RESOLVING diagnostic locator, not a publisher/public URL.
    # The exact owner file + edition + physical page lives in local inventory.
    return f"https://owner-local.invalid/document/{quote(doc_id, safe='')}#page={page}"


def evidence(doc_id, edition, page, start, end, title, text, doi=None, isbn=None, extraction_profile=PROFILE):
    if extraction_profile not in (PROFILE, OCR_PROFILE):
        raise ValueError("Unknown local extraction profile")
    locator=f"p{page}:{start}-{end}" if extraction_profile==PROFILE else f"{OCR_PROFILE}/p{page}:{start}-{end}"
    return Evidence(doc_id, edition, locator, title, text,
                    local_citation(doc_id, page), page, doi, isbn)


def span_ranges(text: str, target: int = 350, overlap: int = 50):
    """Preserve exact current-page character offsets with bounded excerpt size."""
    import re
    if not 0 <= overlap < target:
        raise ValueError("Invalid span layout")
    words = list(re.finditer(r"\S+", text))
    i = 0
    while i < len(words):
        j = min(i + target, len(words))
        start = words[i].start()
        while j > i+1 and words[j-1].end()-start > 3600:
            j -= 1
        end = words[j-1].end()
        if end-start > 3600:  # unusually long token
            for k in range(start, end, 3600):
                yield k, min(k+3600, end)
        else:
            yield start,end
        if j == len(words):
            break
        i = max(i+1, j-overlap)


def open_readonly(path: Path):
    con = sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    con.execute("PRAGMA query_only=ON")
    return con


def stamp(path: Path):
    s=path.stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)


class OwnerCorpusRepository:
    """A read-only exact local index, authorized by unexportable capability.

    Per call checks file identity/version and every returned Evidence identity.
    This is explicitly not an authorization source for remote recipients. Any
    normal principal (including strings) returns nothing. Revocation closes
    the capability immediately. Database bytes are immutable for the session.
    """
    def __init__(self,path: Path,expected_sha256: str):
        self.path=Path(path)
        if not self.path.is_absolute() or self.path.is_symlink():
            raise ValueError("Absolute private snapshot required")
        initial=stamp(self.path)
        if file_digest(self.path)!=expected_sha256 or stamp(self.path)!=initial:
            raise ValueError("Owner index digest mismatch")
        self.identity=initial
        with closing(open_readonly(self.path)) as con:
            metadata=dict(con.execute("SELECT name,value FROM meta"))
            if (metadata.get("schema"),metadata.get("profile")) not in ((SCHEMA,PROFILE),(SCHEMA_V2,PROFILE_V2)) or metadata.get("external_transfer")!="false":
                raise ValueError("Owner index policy mismatch")
            self.schema=metadata["schema"]
        self.capability=object()
        self.active=True

    def revoke(self):
        self.active=False

    def visible(self,principal,*,doi=None,isbn=None,item_id=None,identifiers=None):
        if principal is not self.capability or not self.active:
            return ()
        validate_candidates(identifiers)
        if identifiers is not None and any(v is not None for v in (doi,isbn,item_id)):
            raise ValueError("Ambiguous owner scope")
        try:
            if stamp(self.path)!=self.identity:
                return ()
            sql=SELECT
            if self.schema==SCHEMA_V2:
                sql=sql.replace("d.isbn\n","d.isbn,s.extraction_profile\n").replace("FROM spans s JOIN documents d ON d.doc_id=s.doc_id","FROM spans s JOIN documents d ON d.doc_id=s.doc_id JOIN pages p ON p.doc_id=s.doc_id AND p.page=s.page AND p.extraction_profile=s.extraction_profile")
            values=[]
            for column,value in (("s.id",item_id),("d.doi",doi),("d.isbn",isbn)):
                if value is not None:
                    sql+=f" AND {column}=?"
                    values.append(value)
            keys=set(identifiers or ())
            result=[]
            with closing(open_readonly(self.path)) as con:
                for r in con.execute(sql+" ORDER BY s.id",values):
                    sid,doc,page,lo,hi,text,sha,edition,title,rowdoi,rowisbn=r[:11]
                    extraction_profile=r[11] if self.schema==SCHEMA_V2 else PROFILE
                    if identifiers is not None and not (keys & evidence_keys(rowdoi,rowisbn)):
                        continue
                    if hi-lo!=len(text) or digest(text.encode())!=sha:
                        return ()
                    ev=evidence(doc,edition,page,lo,hi,title,text,rowdoi,rowisbn,extraction_profile)
                    if ev.id!=sid:
                        return ()
                    result.append(ev)
            if stamp(self.path)!=self.identity or not self.active:
                return ()
            return tuple(result)
        except (OSError,ValueError,sqlite3.Error,UnicodeError):
            return ()
