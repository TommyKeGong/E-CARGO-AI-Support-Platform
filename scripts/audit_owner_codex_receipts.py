"""Reconcile private receipt hashes against the on-device corpus, without text output."""
import argparse,json,re,sys,unicodedata
from pathlib import Path
from owner_codex_private import OwnerCorpusRepository,sha

def norm(text):return "".join(c for c in unicodedata.normalize("NFKC",text).casefold() if c.isalnum())
def main(a):
    records=[]
    for path in a.inputs:records.extend(json.loads(path.read_text(encoding="utf-8")))
    paper={x["id"]:x for x in json.loads(a.paper.read_text(encoding="utf-8-sig"))}
    repo=OwnerCorpusRepository(a.index,a.index_sha)
    by={}
    try:
        for x in repo.visible(repo.capability):by.setdefault((x.source,x.page),[]).append(x)
        summary=[]
        for row in records:
            checked=[];cited=[]
            for r in row.get("fetch_receipts",[]):
                m=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",r["locator"]);assert m
                matches=[]
                for s in by[(r["source"],r["page"])]:
                    n=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",s.locator)
                    if n and n[1]==m[1] and s.edition==r["edition"] and int(n[2])<=int(m[2])<int(m[3])<=int(n[3]):
                        text=s.text[int(m[2])-int(n[2]):int(m[3])-int(n[2])]
                        if sha(text.encode())==r["excerpt_sha256"] and len(text)==r["chars"]:matches.append(text)
                assert matches and len(set(matches))==1
                checked.append(matches[0])
                if r["id"] in row.get("cited_ids",[]):cited.append(matches[0])
            rec={k:row.get(k) for k in ("id","status","actual_turn","trace_exact","sdk_calls","fetches","chars_transferred","citation_count","target_pages","fetched_target_pages","cited_target_pages","elapsed_seconds","ram_gib_before","ram_gib_after")}
            rec["exact_private_receipts_reconciled"]=len(checked)
            p=paper.get(row["id"])
            if p and row.get("trace_exact"):
                anchors=[norm(x) for x in p["anchors"]]
                current=[norm(s.text) for s in by[(p["doc"],p["page"])]]
                rec.update(anchor_total=len(anchors),anchor_available=sum(any(x in s for s in current) for x in anchors),
                    fetched_anchors=sum(any(x in norm(s) for s in checked) for x in anchors),
                    cited_anchors=sum(any(x in norm(s) for s in cited) for x in anchors))
            summary.append(rec)
        a.output.write_text(json.dumps(summary,indent=2),encoding="utf-8")
        print(json.dumps(summary))
    finally:repo.revoke()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--index",type=Path,required=True);p.add_argument("--index-sha",required=True);p.add_argument("--paper",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("inputs",nargs="+",type=Path);main(p.parse_args())