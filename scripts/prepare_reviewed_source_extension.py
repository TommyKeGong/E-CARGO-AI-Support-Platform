"""Generic offline source-intake for one explicitly double-reviewed public VOR.

It validates exact byte pins and review consistency; cannot establish a legal
license or reviewer independence from a self-asserted manifest. An operator
must actually perform those prior reviews. Produces only a private candidate;
no invitation, grant, state DB, network, model or existing release mutation.
"""
from __future__ import annotations
import argparse,json,os,re,tempfile,shutil
from contextlib import contextmanager
from pathlib import Path
from collections import Counter,defaultdict
from dataclasses import asdict
from urllib.parse import urlsplit
from build_invited_open_evidence import canonical,sha,normalize,locate,screen,write,PROFILE,SCHEMA
from app.evidence.service import Evidence
PUBLIC_SCHEMA="ecargo-public-bibliography-v1"
INTAKE="reviewed-public-vor-source-intake-v1"
LICENSES={"https://creativecommons.org/licenses/by/4.0/":"creativecommons.org/licenses/by/4.0","https://creativecommons.org/publicdomain/zero/1.0/":"creativecommons.org/publicdomain/zero/1.0"}
KEY=re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
HASH=re.compile(r"[a-f0-9]{64}")
REF=re.compile(r"[a-z0-9][a-z0-9._-]{0,95}")
DOI=re.compile(r"10\.\d{4,9}/[-._;()/:a-z0-9]+")
def digest(x):return isinstance(x,str) and bool(HASH.fullmatch(x))
def file(path,h,cap):
    p=Path(path)
    if p.is_symlink() or not p.is_file() or not digest(h) or p.stat().st_size>cap:raise ValueError("Exact bounded file required")
    raw=p.read_bytes()
    if sha(raw)!=h:raise ValueError("File digest mismatch")
    return raw
def json_unique(raw):
    def unique(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError("Duplicate JSON field")
            out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=unique)
def url(v,*,citation=False):
    u=urlsplit(v)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.fragment or any(c.isspace() for c in v) or (citation and u.query):raise ValueError("Canonical HTTPS publisher URL required")
    return v
def base(path,hashes):
    raw=file(path/"release.json",hashes["release"],1024*1024);rr=file(path/"release-receipt.json",hashes["receipt"],2*1024*1024);catraw=file(path/"catalog.json",hashes["catalog"],128*1024)
    p=json_unique(raw);r=json_unique(rr);c=json_unique(catraw)
    if set(p)!={"schema","review_reference","excerpts"} or p["schema"]!=SCHEMA or r["release_sha256"]!=hashes["release"] or r["catalog_sha256"]!=hashes["catalog"] or r["external_transfer"] is not False or r.get("actual_invitee_grants",0)!=0 or c["schema"]!=PUBLIC_SCHEMA or c["scope"]!="public_metadata_only":raise ValueError("Only separately reviewed inactive candidate base")
    old=p["excerpts"];cross=r["crosswalk"];ids=[];doi=set();sources=set();emap={}
    for x in old:
        if set(x)!={"evidence","license_review","transfer_approved"} or x["transfer_approved"] is not True:raise ValueError("Inactive reviewed candidate evidence required")
        e=Evidence(**x["evidence"]);ids.append(e.id);doi.add(e.doi);sources.add(e.source);emap[e.id]=e
        if e.license_url not in LICENSES or not 1<=len(e.text)<=520:raise ValueError("Unexpected existing evidence")
    if len(ids)!=len(set(ids)) or set(ids)!={x["id"] for x in cross} or len(cross)!=len(ids) or len(ids)>=500:raise ValueError("Base ID/cap mismatch")
    for v in cross:
        e=emap[v["id"]]
        if sha(e.text.encode())!=v["text_sha256"] or e.locator!=v["locator"] or e.edition!=v["edition"] or e.page!=v["physical_page"]:raise ValueError("Base receipt conflict")
    return old,cross,r,c,doi,sources
def source_pin(raw,pdf):
    s=json_unique(raw);fields={"schema","key","doi","title","authors","publisher","year","license_url","license_class","article_url","citation_pdf_url","resolved_pdf_url","pdf_sha256","pdf_bytes","pages","license_deposit","publisher_vor_license_reviewed","source_review"}
    if set(s)!=fields or s["schema"]!=INTAKE or not KEY.fullmatch(s["key"]) or not DOI.fullmatch(s["doi"]) or s["license_url"] not in LICENSES or s["license_class"] not in ("cc-by-4.0-vor-metadata","other-or-unverified") or s["publisher_vor_license_reviewed"] is not True or not REF.fullmatch(s["source_review"]):raise ValueError("Explicit public VOR source review required")
    if (s["license_url"]=="https://creativecommons.org/licenses/by/4.0/")!=(s["license_class"]=="cc-by-4.0-vor-metadata"):raise ValueError("Catalog license class inconsistent with approved source")
    if not isinstance(s["authors"],list) or not s["authors"] or not all(isinstance(x,str) and 1<=len(x)<=100 for x in s["authors"]) or len(s["authors"])>20 or not isinstance(s["title"],str) or not 1<=len(s["title"])<=240 or not isinstance(s["publisher"],str) or not 1<=len(s["publisher"])<=200 or type(s["year"]) is not int or not 1900<=s["year"]<=2100:raise ValueError("Exact bounded attribution required")
    for k in ("article_url","citation_pdf_url","resolved_pdf_url"):url(s[k],citation=k=="citation_pdf_url")
    l=s["license_deposit"]
    # Initial generic intake deliberately requires positive Crossref VOR
    # corroboration. A source with missing/unclear deposit stays manual HOLD.
    if not isinstance(l,list) or not l or not all(v["content-version"]=="vor" and v["URL"].replace("http://","https://").removesuffix("/legalcode").rstrip("/") == s["license_url"].rstrip("/") for v in l):raise ValueError("Exact corroborating VOR license record required")
    if not 1<=s["pdf_bytes"]<=12_000_000 or not 1<=s["pages"]<=300:raise ValueError("PDF resource cap")
    if len(file(pdf,s["pdf_sha256"],12_000_000))!=s["pdf_bytes"]:raise ValueError("Wrong exact PDF size")
    import pypdf,logging
    if pypdf.__version__!="7.2.0":raise ValueError("Patched extraction profile required")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    reader=pypdf.PdfReader(pdf)
    if len(reader.pages)!=s["pages"]:raise ValueError("Physical page mismatch")
    pages=[normalize(p.extract_text()) for p in reader.pages];first=pages[0].casefold();compact="".join(first.split())
    if s["doi"] not in compact or LICENSES[s["license_url"]] not in compact or ("creative commons" not in first and "cc0" not in first) or "creativecommons.org/licenses/by-nc" in compact or "creativecommons.org/licenses/by-nd" in compact:raise ValueError("Exact PDF DOI and permissive license notice required")
    return s,pages
def plan(a):
    old,cross,receipt,catalog,dois,sources=base(a.base,{"release":a.base_release_sha256,"receipt":a.base_receipt_sha256,"catalog":a.base_catalog_sha256})
    s,pages=source_pin(file(a.source,a.source_sha256,64*1024),a.pdf)
    if s["doi"] in dois or "oa-"+s["key"] in sources:raise ValueError("Only new source family; do not silently replace or extend an existing edition")
    rows=[json_unique(x) for x in file(a.ranges,a.ranges_sha256,256*1024).splitlines() if x]
    primary=json_unique(file(a.primary,a.primary_sha256,64*1024));secondary=json_unique(file(a.secondary,a.secondary_sha256,64*1024))
    expected={"schema","source_sha256","ranges_sha256","reviewer_reference","reviewed_aliases","approved_aliases"}
    for r in (primary,secondary):
        if set(r)!=expected or r["schema"]!=INTAKE or r["source_sha256"]!=a.source_sha256 or r["ranges_sha256"]!=a.ranges_sha256 or not REF.fullmatch(r["reviewer_reference"]) or not isinstance(r["reviewed_aliases"],list) or not isinstance(r["approved_aliases"],list) or len(set(r["reviewed_aliases"]))!=len(r["reviewed_aliases"]) or len(set(r["approved_aliases"]))!=len(r["approved_aliases"]) or not set(r["approved_aliases"])<=set(r["reviewed_aliases"]):raise ValueError("Explicit exact review references required")
    if primary["reviewer_reference"]==secondary["reviewer_reference"]:raise ValueError("Distinct review references required")
    rs={r["id"]:r for r in rows}
    if len(rs)!=len(rows) or set(rs)!=set(primary["reviewed_aliases"]) or set(rs)!=set(secondary["reviewed_aliases"]):raise ValueError("Both reviewers must review the exact candidate set")
    admitted=set(primary["approved_aliases"])&set(secondary["approved_aliases"])
    if not admitted or len(old)+len(admitted)>500:raise ValueError("Empty or excessive candidate")
    new=[];newcross=[];held=[];positions=defaultdict(list)
    reviewref="intake-"+sha(canonical([a.source_sha256,a.primary_sha256,a.secondary_sha256]))[:32]
    for x in rows:
        alias=x["id"]
        if alias not in admitted:held.append({"alias":alias,"reason":"not_double_approved"});continue
        page=x["page"];lo=x["start_char"];hi=x["end_char"]
        if not REF.fullmatch(alias) or x["source_key"]!=s["key"] or x["doi"]!=s["doi"] or x["edition"]!=s["pdf_sha256"] or x["license_url"]!=s["license_url"] or type(page) is not int or not 1<=page<=len(pages) or type(lo) is not int or type(hi) is not int or not 0<=lo<hi<=len(pages[page-1]):raise ValueError("Reviewed source geometry conflict")
        t=pages[page-1][lo:hi]
        if sha(t.encode())!=x["sha256"] or locate(pages[page-1],hi-lo,x["sha256"])!=(lo,hi) or screen(t) or any(lo<y and x0<hi for x0,y in positions[page]):raise ValueError("Exact unique screened author-prose range required; no silent substitution")
        positions[page].append((lo,hi))
        lic="CC BY 4.0" if s["license_url"].endswith("/by/4.0/") else "CC0 1.0"
        attr="; ".join(["; ".join(s["authors"]),str(s["year"]),s["title"],"DOI "+s["doi"],lic+"; Unicode and whitespace normalized from pinned publisher PDF"])
        e=Evidence("oa-"+s["key"],s["pdf_sha256"],f"{PROFILE}:p{page}:{lo}-{hi}",s["title"],t,s["citation_pdf_url"]+"#page="+str(page),page,s["doi"],None,attr,s["license_url"])
        v=asdict(e);v.pop("isbn");new.append({"evidence":v,"license_review":reviewref,"transfer_approved":True})
        newcross.append({"alias":alias,"source":s["key"],"id":e.id,"edition":e.edition,"physical_page":page,"start_char":lo,"end_char":hi,"text_sha256":sha(t.encode()),"normalized_page_sha256":sha(pages[page-1].encode()),"locator":e.locator,"url":e.url,"old_offset_matched":True,"characters":len(t)})
    allrows=[*old,*new];allcross=[*cross,*newcross]
    ids=[x["id"] for x in allcross]
    if len(ids)!=len(set(ids)):raise ValueError("Duplicate evidence ID")
    pub={k:s[k] for k in ("doi","title","authors","publisher","year","license_class")}
    existing=next((p for p in catalog["publications"] if p["doi"].casefold()==s["doi"]),None)
    conflicts=[] if existing is None else sorted(k for k,v in pub.items() if existing[k]!=v)
    if existing is None:catalog["publications"].append(pub)
    pack=canonical({"schema":SCHEMA,"review_reference":reviewref,"excerpts":allrows});cat=canonical(catalog)
    rc={"schema":INTAKE,"base_release_sha256":a.base_release_sha256,"release_sha256":sha(pack),"catalog_sha256":sha(cat),"catalog_existing_conflicts":conflicts,"source_pin_sha256":a.source_sha256,"primary_review_sha256":a.primary_sha256,"secondary_review_sha256":a.secondary_sha256,"ranges_sha256":a.ranges_sha256,"excerpts":len(ids),"new_excerpts":len(new),"source_count":receipt["source_count"]+1,"source_pages":receipt["source_pages"]+s["pages"],"characters":sum(x["characters"] for x in allcross),"all_ids_sha256":sha(canonical(sorted(ids))),"crosswalk":allcross,"held":[*receipt.get("held",[]),*held],"external_transfer":False,"actual_invitee_grants":0,"private_corpus_read":False}
    return pack,cat,canonical(rc),rc
CONFIRM="PREPARE PRIVATE SOURCE CANDIDATE"

def target(a):
    p=a.out
    if not p.parent.is_dir() or p.parent.is_symlink() or p.exists() or p.is_symlink() or not KEY.fullmatch(p.name):
        raise ValueError("Fresh specific candidate directory required")
    # The output parent is operator-controlled; never write into source/base dirs.
    if os.name=="posix" and p.parent.stat().st_mode & 0o077:raise ValueError("Dedicated private output parent required")
    if p.parent.resolve()==a.base.resolve() or p.parent.resolve()==a.pdf.parent.resolve():raise ValueError("Keep candidate staging separate from source and base")
    return p

@contextmanager
def target_lock(p):
    lock=p.parent/("."+p.name+".reviewed-intake-lock")
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
    os.close(fd)
    try:yield
    finally:lock.unlink()

def prepared(a,p):
    pack,cat,rc,r=plan(a)
    value={k:v for k,v in r.items() if k not in ("crosswalk","held")}
    if not REF.fullmatch(a.review_reference):raise ValueError("Explicit operator review reference required")
    approval={"profile":INTAKE,"review_reference":a.review_reference,"output_path_sha256":sha(str(p.resolve()).encode()),"receipt_sha256":sha(rc),"candidate":value}
    return pack,cat,rc,approval|{"plan_sha256":sha(canonical(approval))}
def atomic_publish(p,pack,cat,rc):
    # One fresh directory publish after all three immutable artifacts are staged.
    # Cooperative writers hold a per-target lock; use dedicated private parent.
    stage=Path(tempfile.mkdtemp(prefix="."+p.name+".stage-",dir=p.parent))
    try:
        for n,v in (("release.json",pack),("catalog.json",cat),("release-receipt.json",rc)):
            write(stage/n,v)
            with (stage/n).open("rb") as f:os.fsync(f.fileno())
        if os.name=="posix":
            fd=os.open(stage,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
            try:os.fsync(fd)
            finally:os.close(fd)
        if p.exists() or p.is_symlink():raise ValueError("Candidate already exists")
        os.rename(stage,p)
        if os.name=="posix":
            fd=os.open(p.parent,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
            try:os.fsync(fd)
            finally:os.close(fd)
    finally:
        if stage.exists():shutil.rmtree(stage)
def main():
    p=argparse.ArgumentParser(allow_abbrev=False)
    for n in ("base","source","pdf","ranges","primary","secondary","out"):p.add_argument("--"+n,required=True,type=Path)
    for n in ("base-release","base-receipt","base-catalog","source","ranges","primary","secondary"):p.add_argument("--"+n+"-sha256",required=True)
    p.add_argument("--mode",choices=("plan","apply"),required=True)
    p.add_argument("--review-reference",required=True)
    p.add_argument("--expect-plan-sha256");p.add_argument("--confirm")
    a=p.parse_args()
    try:
        dst=target(a)
        if a.mode=="plan":
            if a.expect_plan_sha256 is not None or a.confirm is not None:raise ValueError("Plan is read-only")
            _,_,_,approval=prepared(a,dst);print(json.dumps(approval,sort_keys=True));return
        if a.confirm!=CONFIRM or not digest(a.expect_plan_sha256):raise ValueError("Exact private candidate approval required")
        with target_lock(dst):
            dst=target(a);pack,cat,rc,approval=prepared(a,dst)
            if approval["plan_sha256"]!=a.expect_plan_sha256:raise ValueError("Stale or mismatched plan")
            atomic_publish(dst,pack,cat,rc)
        print(json.dumps(approval|{"candidate_written":True,"grants_created":False},sort_keys=True))
    except Exception:p.exit(1,"Reviewed source intake refused; no invitation or external grant created.\n")
if __name__=="__main__":main()
