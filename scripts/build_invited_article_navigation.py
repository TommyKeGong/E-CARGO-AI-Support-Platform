"""Offline exact local PDF layout heading audit; emits private metadata only."""
from __future__ import annotations
import argparse,hashlib,json,os,re,statistics,logging
from collections import defaultdict
from pathlib import Path
import pymupdf as fitz
from app.evidence.invited_article_structure import SCHEMA,ROMAN,normalize,key,validated
from app.evidence.invited_cf_access import read_release
from app.evidence.owner_cf_access import secure_path
from app.evidence.owner_private_scope import canonical,sha

PAT=re.compile(r"^(?P<num>(?:[IVX]{1,5}|\d{1,2}(?:\.\d{1,2}){0,3}))\.?\s+(?P<title>[A-Za-z][^\n]{2,120})$")

def build(root,release,release_sha,out):
    secure_path(out.parent,directory=True)
    if out.exists() or out.is_symlink():raise ValueError("Fresh private structure output required")
    rows=read_release(release,release_sha);by=defaultdict(list)
    for i in rows.limited_ids:
        r=rows[i]
        if not r.isbn:by[(r.edition,r.page)].append(r)
    editions={h for h,_ in by};paths={}
    for path in root.rglob("*.pdf"):
        if path.is_symlink():continue
        with path.open("rb") as f:h=hashlib.file_digest(f,"sha256").hexdigest()
        if h in editions:paths.setdefault(h,path)
    records=[];raw_count=0;exact_count=0;held_sources=0
    for h,path in sorted(paths.items()):
        groups=defaultdict(list)
        with fitz.open(path) as doc:
            if len(doc)!=max(pg for ed,pg in by if ed==h):raise ValueError("Exact source physical page range mismatch")
            for pg,page in enumerate(doc,1):
                layout=page.get_text("dict",flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
                lines=[l for b in layout["blocks"] if b.get("type")==0 for l in b.get("lines",[]) if l.get("spans")]
                sizes=[x["size"] for l in lines for x in l["spans"] if len(x.get("text","").strip())>20]
                med=statistics.median(sizes) if sizes else 0
                for line in lines:
                    spans=line["spans"];txt="".join(x["text"] for x in spans).strip();m=PAT.fullmatch(txt)
                    if not m:continue
                    n,title=m["num"],m["title"].strip()
                    try:style,order=key(n)
                    except ValueError:continue
                    if title.endswith((".",",",";",":")) or not re.search(r"[A-Za-z]+",title):continue
                    size=max(x["size"] for x in spans)
                    bold=any(x["flags"]&16 or "bold" in x["font"].casefold() for x in spans)
                    upper=sum(x.isupper() for x in title if x.isalpha())/max(1,sum(x.isalpha() for x in title))
                    if not (size>=med*.98 and (bold or upper>=.75 or size>=med*1.12)):continue
                    raw_count+=1;wanted=normalize(n+" "+title)
                    eligible=[r for r in by[(h,pg)] if wanted in normalize(r.text)]
                    if not eligible:continue
                    exact_count+=1;r=min(eligible,key=lambda x:x.id)
                    groups[style].append((order,pg,line["bbox"][1],title,r,n))
        selected=[]
        for style,items in groups.items():
            slots=defaultdict(list)
            for v in items:slots[v[0]].append(v)
            # Keep only unique heading title and actual page per section.
            clean=[min(v,key=lambda x:(x[1],x[2],x[4].id)) for v in slots.values() if len({(x[1],x[3]) for x in v})==1]
            top={x[0][0] for x in clean if len(x[0])==1}
            if not {1,2,3}<=top:continue
            clean=[x for x in clean if len(x[0])==1 or x[0][0] in top]
            ordered=sorted(clean,key=lambda x:x[0])
            if any((ordered[j][1],ordered[j][2])>(ordered[j+1][1],ordered[j+1][2]) for j in range(len(ordered)-1)):continue
            selected.append(ordered)
        # Hold conflicting numbering styles rather than combining ambiguous
        # schemas. Typical papers have one main Roman or decimal sequence.
        if len(selected)!=1:held_sources+=1;continue
        for order,pg,y,title,r,n in selected[0]:
            records.append(dict(number=n,title=title,source=r.source,edition=r.edition,page=pg,evidence_id=r.id,verification="numbered_layout_exact_body"))
    doc=dict(schema=SCHEMA,release_sha256=release_sha,records=records)
    v=validated(doc,rows,release_sha);data=canonical(doc)
    fd=os.open(out,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
    secure_path(out)
    return {"exact_editions":len(paths),"raw_numbered_layout_candidates":raw_count,"exact_window_matches":exact_count,"accepted_records":len(v),"accepted_sources":len({x.target.source for x in v}),"held_sources":held_sources,"metadata_sha256":sha(data),"bytes":len(data),"external_transfer":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--papers-root",type=Path,required=True);p.add_argument("--release",type=Path,required=True);p.add_argument("--release-sha256",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();print(json.dumps(build(a.papers_root,a.release,a.release_sha256,a.out),sort_keys=True))
if __name__=="__main__":main()
