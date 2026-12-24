"""Deterministic author-prose candidate preparation, no question or qrels input.

All output spans require independent source/right/semantic review before indexing;
automated risk markers do not prove absence of third-party material. PDF paths
come only from the fixed five-source benchmark scope. No production or model calls.
"""
from __future__ import annotations
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[2]
SCOPE=Path(__file__).with_name("scopes.json")
OLD=ROOT.parent/"e3-frozen/corpus.jsonl"
EXPECTED_SCOPE="ee19dec9ea745bdd83749e74f24c3bd731766316ed8e6e02efa0545e1ee6de3c"
EXPECTED_OLD="f2d76d51c5d316a3963674c008bb12312d8d15f749f8c0c7c67c98ecbb5ad3c6"
# Candidate rules apply to all sources; never use question terms.
HEADER=re.compile(r"^Electronics\s+2024,\s*13,\s*313\s+\d+\s+of\s+31\s*")
RISK=re.compile(r"(?:\b(?:Table|Figure|Algorithm)\s+\d+[.:]|\b(?:References|Author Contributions|Funding|Data Availability Statement|Conflicts of Interest|Institutional Review Board Statement|Informed Consent Statement|Acknowledgments|Publisher[’']s Note)\s*[:.]|FOR PEER REVIEW|https?://|\bdoi\s*:|\bCitation:|\bKeywords:|\bCopyright:|@|\bCreative Commons\b|\bLicensee\b)",re.I)
MATH=re.compile(r"[=≤≥∑∏∫√≔∈∀∃<>|{}\\^]")
# A sentence boundary heuristic, deliberately conservative around abbreviations.
SPLIT=re.compile(r"(?<=[.!?])\s+(?=[A-Z][a-z])")


def hashbytes(b): return sha256(b).hexdigest()
def normalize(s):
    s=re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])","",s)
    return " ".join(unicodedata.normalize("NFKC",s).split())


def risk_reason(s):
    if not 200<=len(s)<=3600:return "length"
    if not s[0].isupper():return "not_sentence_start"
    if s[-1] not in ".!?":return "not_sentence_end"
    if RISK.search(s):return "metadata_caption_or_contact_marker"
    if MATH.search(s):return "formula_or_code_symbol"
    if any(unicodedata.category(c) in ("Co","Cc") for c in s):return "bad_encoding"
    if len(re.findall(r"[A-Za-z]",s)) < .65*len(s):return "low_prose_density"
    if s.count('"') or s.count('“') or s.count('”'):return "quoted_material_risk"
    return None


def make_row(source,page,lo,hi,t,id_):
    return dict(id=id_,paper=source["key"],title=source["title"],doi=source["doi"],
                page=page,pdf_page=page,source_key=source["key"],edition=source["edition"],
                start_char=lo,end_char=hi,locator=f"p{page}:{lo}-{hi}",loc=f"p{page}:{lo}-{hi}",
                publisher=source["publisher"],url=source["publisher"]+f"/pdf#page={page}",
                sha256=hashbytes(t.encode()),license_url=source["license_url"],
                attribution=f"{source['authors']}; {source['title']}; CC BY 4.0; normalized whitespace, Unicode and line-break hyphens from pinned publisher PDF",text=t)


def new_candidates(source,pages):
    output=[]
    holds=Counter()
    # First page includes marginal front matter; restrict to the abstract and
    # introduction only after Abstract marker, skip after Keywords to section 1.
    # Last pages contain bibliography and administrative metadata, exclude all
    # after page 28 before Author Contributions. Page-specific cutoffs are
    # structural, not question-specific. Mixed figures/charts still require review.
    for i,p in enumerate(pages,1):
        if i>=29:
            holds["administrative_bibliography_page"]+=1
            continue
        if i==7 or 22<=i<=28:
            holds["ambiguous_embedded_peer_review_overlay_page"]+=1
            continue
        start=0; end=len(p)
        if i==1:
            ab=re.search(r"\bAbstract\s*:",p)
            kw=re.search(r"\bKeywords\s*:",p)
            if not ab or not kw or kw.start()<=ab.end():
                holds["ambiguous_page1"]+=1
                continue
            # Only abstract is extracted here; introduction may interleave margin text.
            start=ab.end(); end=kw.start()
        else:
            h=HEADER.match(p)
            if not h:
                holds["unrecognized_header"]+=1
                continue
            start=h.end()
            if i==28:
                m=re.search(r"Author Contributions\s*:",p)
                if m:end=m.start()
        a=start
        segments=[]
        for m in SPLIT.finditer(p,start,end):
            segments.append((a,m.start()))
            a=m.end()
        segments.append((a,end))
        # Drop first sentence of every body page to avoid continuation, and last
        # partial sentence. Abstract begins after explicit marker so may keep first.
        if i!=1 and segments:
            segments=segments[1:]
        serial=0
        for lo,hi in segments:
            while lo<hi and p[lo].isspace():lo+=1
            while hi>lo and p[hi-1].isspace():hi-=1
            t=p[lo:hi]
            reason=risk_reason(t)
            if reason:holds[reason]+=1;continue
            # A complete sentence or short contiguous prose block; oversized
            # sentences are held rather than splitting at arbitrary offsets.
            if len(t)>800:holds["preferred_800char_cap"]+=1;continue
            serial+=1
            output.append(make_row(source,i,lo,hi,t,f"offload-p{i:02d}-s{serial:02d}"))
    return output,holds


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--metadata",type=Path,required=True)
    p.add_argument("--receipt",type=Path,required=True)
    p.add_argument("--private-candidates",type=Path,required=True)
    a=p.parse_args()
    assert hashbytes(SCOPE.read_bytes())==EXPECTED_SCOPE
    assert hashbytes(OLD.read_bytes())==EXPECTED_OLD
    scope=json.loads(SCOPE.read_text()); by={x["key"]:x for x in scope["sources"]}
    assert len(by)==5
    source_pages={}
    for key,s in by.items():
        f=(ROOT/s["pdf_path"]).resolve()
        assert hashbytes(f.read_bytes())==s["edition"]
        pdf=PdfReader(f); assert len(pdf.pages)==s["pages"]
        source_pages[key]=[normalize(p.extract_text()) for p in pdf.pages]
    old=[json.loads(x) for x in OLD.read_text().splitlines() if x]
    holds=Counter(); rows=[]
    for row in old:
        key=row["paper"]; t=row["text"]; page=row["page"]
        assert key!="offload" and row["edition"]==by[key]["edition"]
        assert source_pages[key][page-1][row["start_char"]:row["end_char"]]==t
        assert hashbytes(t.encode())==row["sha256"]
        reason=risk_reason(t)
        if reason:holds[reason]+=1
        elif len(t)>800:holds["preferred_800char_cap"]+=1
        # Keep the previously independently frozen E3 release pool unchanged;
        # machine risk flags above are diagnostic, not a new release decision.
        rows.append(row)
    candidates,new_holds=new_candidates(by["offload"],source_pages["offload"])
    rows+=candidates
    assert len(rows)==len({r["id"] for r in rows})
    for row in rows:
        assert source_pages[row["paper"]][row["page"]-1][row["start_char"]:row["end_char"]]==row["text"]
        assert hashbytes(row["text"].encode())==row["sha256"]
    intervals={}
    for row in rows:
        intervals.setdefault((row["paper"],row["page"]),[]).append((row["start_char"],row["end_char"]))
    assert all(all(a[1]<=b[0] for a,b in zip(sorted(x), sorted(x)[1:])) for x in intervals.values())
    assert a.private_candidates.resolve().is_relative_to((ROOT.parent/"p1-approved").resolve())
    def jsonl(path,data):
        with path.open("x") as f:
            for x in data:f.write(json.dumps(x,ensure_ascii=False,sort_keys=True)+"\n")
    jsonl(a.private_candidates,rows)
    jsonl(a.metadata,[{k:v for k,v in r.items() if k!="text"} for r in rows])
    receipt={"scope_sha256":EXPECTED_SCOPE,"old_corpus_sha256":EXPECTED_OLD,"candidate_metadata_sha256":hashbytes(a.metadata.read_bytes()),
             "private_candidates_sha256":hashbytes(a.private_candidates.read_bytes()),
             "counts":dict(Counter(r["paper"] for r in rows)),"old_risk_flags_not_excluded":dict(holds),"new_held":dict(new_holds),
             "text_rights_and_semantic_review":"PENDING independent agent span check; no human review, no production grant, no ranking",
             "new_algorithm":"sentence-boundary candidate enumeration using fixed structural limits and common prose risk screen; hold physical p7 and p22–28 entirely because of prior-layer/overlay ambiguity",
             "limitations":"Question author wrote deterministic rules but no question or qrels inputs; prior E3 265 unchanged; prior curation differs, new per-page conservative filter may omit legitimate material. Candidate pool not automatically approved.",
             "source_pdfs_in_repository":False}
    with a.receipt.open("x") as f:
        json.dump(receipt,f,indent=2);f.write("\n")
    print(json.dumps(receipt,indent=2))

if __name__=="__main__":main()
