"""Conservative section navigation from approved extracted TOC + body headings.

No raw source file access is required at runtime. A record is constructed only
when a numbered contents entry has one exact matching body heading and both
the TOC entry and body heading occur in already released evidence windows.
This is a limited structure index, not a complete table of contents.
"""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
import re
from .service import Evidence
from .identifiers import evidence_keys,candidates,occurrences
from .invited_concepts import label_pattern

SECTION=re.compile(r"(?<![\d.])(?P<sec>\d{1,2}(?:\.\d{1,2}){1,3})\s+")
LOC=re.compile(r"(?:[a-z0-9.-]+/)?p(\d+):(\d+)-(\d+)")
STOP={"all","the","of","a","an","for","and","in","on","what","which","are","is","show","list","sections","section","submodels","submodel","models","model","give","me","about"}

def norm(t):
    return " ".join(re.findall(r"[\w+\u2010\u2011\u2013-]+",t.casefold()))

def reconstruct(group):
    chars=[None]*max(hi for _,hi,_ in group)
    for lo,hi,row in group:
        if hi-lo!=len(row.text):raise ValueError("Invalid page window")
        for i,ch in enumerate(row.text,lo):
            if chars[i] is not None and chars[i]!=ch:raise ValueError("Overlapping passage mismatch")
            chars[i]=ch
    return "".join(ch or " " for ch in chars)

def quoted(s):
    return re.escape(s).replace(r"\ ",r"\s+")

@dataclass(frozen=True)
class Section:
    number:str
    title:str
    printed:int|None
    toc:Evidence|None
    target:Evidence
    verification:str="exact_contents_entry_and_unique_body_heading"

def build_sections(rows):
    groups=defaultdict(lambda:defaultdict(list))
    for r in rows:
        m=LOC.fullmatch(r.locator)
        if not m or r.page!=int(m[1]) or int(m[3])-int(m[2])!=len(r.text):continue
        groups[(r.source,r.edition)][r.page].append((int(m[2]),int(m[3]),r))
    sections=[]
    for pages in groups.values():
        # Contents are normally early, and must occupy multiple dense
        # numbered pages with an explicit contents marker.
        if len(pages)<15:continue
        try:
            early={p:reconstruct(v) for p,v in pages.items() if p<=15}
        except ValueError:continue
        toc_pages={p:t for p,t in early.items() if len(list(SECTION.finditer(t)))>=5}
        if len(toc_pages)<2 or not any(re.search(r"\bcontents\b",t,re.I) for t in toc_pages.values()):continue
        try:
            body={p:" "+norm(reconstruct(v)[:1800])+" " for p,v in pages.items() if p>max(toc_pages)}
        except ValueError:continue
        for toc_page,text in sorted(toc_pages.items()):
            markers=list(SECTION.finditer(text))
            for i,m in enumerate(markers):
                end=markers[i+1].start() if i+1<len(markers) else min(len(text),m.end()+200)
                hit=re.fullmatch(r"(.{3,140}?)\s+(\d{1,3})",text[m.end():end].strip(),re.S)
                if not hit:continue
                title=hit[1].strip();printed=int(hit[2]);number=m["sec"]
                if not 1<=printed<=max(pages) or re.search(r"\b\d{1,3}\b",title) or "http" in title.casefold():continue
                want=" "+norm(number+" "+title)+" "
                targets=[p for p,v in body.items() if want in v]
                if len(targets)!=1:continue
                target=targets[0]
                raw=r"(?<![\d.])"+re.escape(number)+r"\s+"+quoted(title)+r"(?![A-Za-z0-9])"
                body_re=re.compile(raw,re.I)
                toc_re=re.compile(raw+r"\s+"+str(printed)+r"(?!\d)",re.I)
                toc_matches=[(l,r) for l,h,r in pages[toc_page] if toc_re.search(r.text)]
                target_matches=[(l,r) for l,h,r in pages[target] if body_re.search(r.text)]
                if not toc_matches or not target_matches:continue
                sections.append(Section(number,title,printed,min(toc_matches,key=lambda v:(v[0],v[1].id))[1],min(target_matches,key=lambda v:(v[0],v[1].id))[1]))
    # Reject inconsistent duplicate chapter/section entries, not arbitrary
    # selection by first match. Same target ID can legitimately support more
    # than one heading if the underlying passage includes both.
    slots=defaultdict(list)
    for v in sections:slots[(v.target.source,v.target.edition,v.number)].append(v)
    result=[]
    for group in slots.values():
        keys={(x.title,x.printed,x.target.page) for x in group}
        if len(keys)==1:result.append(min(group,key=lambda x:(x.toc.id,x.target.id)))
    return tuple(sorted(result,key=lambda x:(x.target.source,x.target.edition,tuple(map(int,x.number.split("."))))))

def source_matches(section,hint):
    if hint is None:return True
    selected=candidates(occurrences(hint))
    return bool(set(selected)&evidence_keys(section.target.doi,section.target.isbn)) if selected else False

def words(t):
    # Normalize simple inflection and hyphens; no domain synonym mapping.
    def stem(v):
        if len(v)>4 and v.endswith("ies"):return v[:-3]+"y"
        if len(v)>3 and v.endswith("s") and not v.endswith("ss"):return v[:-1]
        return v
    return {stem(v) for v in re.findall(r"[A-Za-z0-9+]+",t.casefold())}

def rank_sections(sections,query,allowed,source_hint=None,offset=0,limit=10):
    if not isinstance(query,str) or not 1<=len(query.strip())<=512 or type(offset) is not int or not 0<=offset<=10000 or not 1<=limit<=10:
        raise ValueError("Invalid bounded navigation query")
    if source_hint is not None and (not isinstance(source_hint,str) or not 1<=len(source_hint)<=256):raise ValueError("Use exact DOI or ISBN")
    visible=[x for x in sections if (x.toc is None or x.toc.id in allowed) and x.target.id in allowed and source_matches(x,source_hint)]
    terms=words(query)-STOP-words(" ".join(STOP))
    score=[]
    for v in visible:
        title_words=words(v.title)
        acronyms=re.findall(r"(?<!\w)[A-Z][A-Z0-9]{1,17}(?:\+{1,3})?(?!\w)",v.title)
        # Generic term/family matching only; no predeclared case names.
        hit=terms&title_words
        family={t for t in terms if 2<=len(t)<=12 and any(t.upper() in a for a in acronyms)}
        source_words=words(v.target.title)
        value=3*len(hit)+2*len(family-hit)+len(terms&source_words)
        if not hit and not family and source_hint is None:value=0
        if not terms or value>0:score.append((-value,v))
    def order(v):
        if v.number.isalpha():return (v.target.page,v.number)
        return (v.target.page,v.number)
    score.sort(key=lambda x:(x[0],x[1].target.source,order(x[1])))
    result=[v for _,v in score[offset:offset+limit]]
    return result,len(score),len(visible)

def listing(row):
    return row.listing()|{"physical_page":row.page or 0,"doi":row.doi or "","isbn":row.isbn or ""}

def section_listing(v):
    return {"section_number":v.number,"section_title":v.title,"printed_page":v.printed,"physical_page":v.target.page,"toc_evidence":listing(v.toc) if v.toc else None,"heading_evidence":listing(v.target),"verification":v.verification}
