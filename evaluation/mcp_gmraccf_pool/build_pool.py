"""One pinned CC BY PDF only, no question/label/ranking input. Metadata-only repo output."""
from __future__ import annotations
import argparse
from collections import Counter
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import subprocess
import unicodedata

import pypdf
logging.getLogger("pypdf").setLevel(logging.ERROR)
ROOT=Path(__file__).resolve().parents[2]
LOCAL=ROOT.parent/"p2-frozen-local"
SRC=ROOT.parent/"p1-approved/gmraccf.pdf"
PROTOCOL=Path(__file__).with_name("protocol.json")
PROTOCOL_SHA="8cc455259ee781ef2328ff3b4d7e2f403c703ab97da41fb82335f2d6a7199d2a"
EDITION="774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167"
TITLE="Improve GMRACCF Qualifications via Collaborative Filtering in Vehicle Sales Chain"
AUTHORS="Beiteng Yang; Haibin Zhu; Dongning Liu"
DOI="10.26599/TST.2023.9010145"
LANDING="https://www.sciopen.com/article/"+DOI
PDF_URL="https://www.sciopen.com/local/article_pdf/"+DOI+".pdf"
LICENSE="https://creativecommons.org/licenses/by/4.0/"
SPLIT=re.compile(r"(?<=[.!?])\s+(?=[A-Z][a-z])")
CITATION=re.compile(r"\[\s*\d+|\bet al\.|\baccording to [A-Z][a-z]+ et\b|\bquoted\b",re.I)
STRUCTURE=re.compile(r"\b(?:Table|Fig(?:ure)?\.?|Algorithm|Definition|Theorem|Lemma|Proof|Equation|Eq\.?)\s*\d+|\b(?:Acknowledg(?:e)?ment|References|Author Contributions|Conflicts of Interest|Data Availability|Funding|Biography|Copyright|Licensee|Keywords|Citation)\b\s*[:：]?|\bTsinghua Science and Technology\b|\bCreative Commons\b|https?://|\bdoi\s*:|@",re.I)
FORMULA=re.compile(r"[=≤≥∑∏∫√≔∈∀∃<>|{}\\^®]|\(\s*\d+\s*\)|\b[\w]+\s*\[\s*[a-z]\s*,")
def h(data):return sha256(data).hexdigest()
def norm(text):
    # Exactly L1/academic_scope implementation order (dehyphenation before NFKC).
    return " ".join(unicodedata.normalize("NFKC",re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])","",text)).split())
def write_jsonl(path,rows):
    with path.open("x",encoding="utf-8") as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n")
def risk(t):
    if not 80<=len(t)<=640:return "length"
    if not t[0].isupper() or t[-1] not in ".!?":return "boundary"
    if CITATION.search(t):return "citation_or_attribution_risk"
    if STRUCTURE.search(t):return "figure_table_heading_admin_contact_or_header"
    if FORMULA.search(t):return "formula_or_missing_glyph_risk"
    if any(unicodedata.category(c) in ("Co","Cc","Cn") or c=="�" for c in t):return "invalid_encoding"
    if len(re.findall(r"[A-Za-z]",t))<0.65*len(t):return "low_prose_density"
    if any(c in t for c in ('"','“','”')):return "quotation_risk"
    return None
def meta(page,lo,hi,txt,k):
    return dict(id=k,paper="gmraccf",source_key="gmraccf",edition=EDITION,title=TITLE,doi=DOI,
                publisher=LANDING,url=PDF_URL+f"#page={page}",page=page,pdf_page=page,
                start_char=lo,end_char=hi,locator=f"p{page}:{lo}-{hi}",loc=f"p{page}:{lo}-{hi}",
                sha256=h(txt.encode()),license_url=LICENSE,
                attribution=f"{AUTHORS}; {TITLE}; CC BY 4.0; normalized line-break hyphens, whitespace and Unicode from pinned publisher PDF")
def enumerate_spans(pages):
    candidates=[];held=[]; regions=[]
    for i,page in enumerate(pages,1):
        start,end=0,len(page)
        if i>=14:
            regions.append({"page":i,"start_char":0,"end_char":end,"reason":"references_admin_biography_page"});continue
        if i==1:
            a=re.search(r"\bAbstract\s*:",page)
            k=re.search(r"\bKey\s*words\s*:",page,re.I)
            if not a or not k or k.start()<=a.end():
                regions.append({"page":i,"start_char":0,"end_char":end,"reason":"uncertain_abstract_boundary"});continue
            start=a.end();end=k.start()
            regions.append({"page":i,"start_char":0,"end_char":start,"reason":"front_matter"})
            regions.append({"page":i,"start_char":end,"end_char":len(page),"reason":"mixed_frontmatter_intro_contact_not_cleanly_separated"})
        if i==13:
            m=re.search(r"\bAcknowledg(?:e)?ment\b",page)
            if m:
                end=m.start()
                regions.append({"page":i,"start_char":end,"end_char":len(page),"reason":"acknowledgment_admin"})
            else:
                regions.append({"page":i,"start_char":0,"end_char":end,"reason":"uncertain_ack_boundary"});continue
        segments=[]; a=start
        for m in SPLIT.finditer(page,start,end):
            segments.append((a,m.start()));a=m.end()
        segments.append((a,end))
        for j,(lo,hi) in enumerate(segments):
            while lo<hi and page[lo].isspace():lo+=1
            while hi>lo and page[hi-1].isspace():hi-=1
            if not lo<hi:continue
            t=page[lo:hi];k=f"gmraccf-p{i:02d}-s{j+1:03d}"
            r=meta(i,lo,hi,t,k)
            # Page starts are often continuations; first abstract is an exception.
            reason="leading_fragment_risk" if i!=1 and j==0 else risk(t)
            if reason:
                held.append({"id":k,"page":i,"locator":r["locator"],"sha256":r["sha256"],"reason":reason})
            else:
                candidates.append({**r,"text":t})
    return candidates,held,regions

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("enumerate","freeze"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--metadata",type=Path,required=True)
    p.add_argument("--receipt",type=Path,required=True)
    p.add_argument("--decisions",type=Path)
    a=p.parse_args()
    assert a.out.resolve().is_relative_to(LOCAL.resolve())
    assert h(PROTOCOL.read_bytes())==PROTOCOL_SHA and h(SRC.read_bytes())==EDITION
    assert pypdf.__version__=="6.21.4"
    pdf=pypdf.PdfReader(SRC);assert len(pdf.pages)==15
    pages=[norm(pg.extract_text()) for pg in pdf.pages]
    candidates,held,regions=enumerate_spans(pages)
    assert len({r["id"] for r in candidates})==len(candidates)
    for r in candidates:
        assert r["text"]==pages[r["page"]-1][r["start_char"]:r["end_char"]]
        assert h(r["text"].encode())==r["sha256"] and len(r["text"])<=640
    if a.action=="enumerate":
        rows=candidates
        receipt={"protocol_sha256":PROTOCOL_SHA,"source_sha256":EDITION,"pypdf":pypdf.__version__,
                 "status":"mechanically screened, NOT reviewed or approved","candidate_count":len(candidates),
                 "mechanical_held_count":len(held),"held_reasons":dict(Counter(x["reason"] for x in held)),
                 "mechanical_holds":held,"excluded_regions":regions,
                 "page_hashes":[h(t.encode()) for t in pages]}
    else:
        assert a.decisions is not None
        d=json.loads(a.decisions.read_text())
        assert d["protocol_sha256"]==PROTOCOL_SHA and d["source_sha256"]==EDITION
        expected_previous=Path(__file__).with_name("candidate-metadata.jsonl")
        assert h(expected_previous.read_bytes())==d["candidate_metadata_sha256"]
        assert h((LOCAL/"gmraccf-candidates.jsonl").read_bytes())==d["candidate_private_sha256"]
        decisions={x["id"]:x for x in d["decisions"]}
        assert len(decisions)==len(candidates)==len(d["decisions"])
        assert set(decisions)=={r["id"] for r in candidates}
        for r in candidates:
            v=decisions[r["id"]]
            assert v["sha256"]==r["sha256"] and v["locator"]==r["locator"]
            assert v["status"] in ("accepted-local-benchmark","hold")
        rows=[r for r in candidates if decisions[r["id"]]["status"]=="accepted-local-benchmark"]
        groups={}
        for r in rows:groups.setdefault(r["page"],[]).append((r["start_char"],r["end_char"]))
        assert all(all(x[1]<=y[0] for x,y in zip(sorted(v),sorted(v)[1:])) for v in groups.values())
        assert len({r["sha256"] for r in rows})==len(rows)
        assert len(rows)==d["accepted_count"] and len(candidates)-len(rows)==d["hold_count"]
        def compact(t):return re.sub(r"\s+","",unicodedata.normalize("NFKC",t)).replace("\u00ad","")
        secondary={i:compact(subprocess.check_output(["pdftotext","-raw","-f",str(i),"-l",str(i),str(SRC),"-"],text=True)) for i in {r["page"] for r in rows}}
        assert all(decisions[r["id"]]["second_extractor_whitespace_insensitive_exact"] and compact(r["text"]) in secondary[r["page"]] for r in rows)
        receipt={"protocol_sha256":PROTOCOL_SHA,"source_sha256":EDITION,"pypdf":pypdf.__version__,
                 "review_sha256":h(a.decisions.read_bytes()),"status":"independent AI-reviewed local benchmark only; not human/expert/production/external authorization",
                 "candidate_count":len(candidates),"accepted_count":len(rows),"review_held_count":len(candidates)-len(rows),
                 "mechanical_held_count":len(held),"mechanical_held_reasons":dict(Counter(x["reason"] for x in held)),
                 "review_held_reasons":dict(Counter(x["reason"] for x in decisions.values() if x["status"]=="hold")),
                 "pages":dict(Counter(r["page"] for r in rows)),"excluded_regions":regions,
                 "page_hashes":[h(t.encode()) for t in pages]}
    write_jsonl(a.out,rows)
    write_jsonl(a.metadata,[{k:v for k,v in r.items() if k!="text"} for r in rows])
    receipt.update(metadata_sha256=h(a.metadata.read_bytes()),private_sha256=h(a.out.read_bytes()),
                   qrels_access=False,ranking_calls=0,provider_calls=0,source_fulltext_in_git=False)
    with a.receipt.open("x") as f:json.dump(receipt,f,indent=2);f.write("\n")
    print({k:v for k,v in receipt.items() if k not in ("page_hashes","mechanical_holds","excluded_regions")})

if __name__=="__main__":main()
