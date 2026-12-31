"""Deterministic synthetic scoped lexical parity / cached ID controls."""
from dataclasses import replace
from random import Random
from app.evidence.service import Evidence,lexical
from app.evidence.invited_lexical_cache import ScopedLexicalCache
from app.evidence.invited_concepts import acronym_lexical,candidate_terms

def run():
    words=["alpha","beta","gamma","role","AGRA+","AGRA++","AGRA-CAR","AGRACAR","matrix","assignment"]
    rng=Random(91);rows=[]
    for i in range(100):
        body=" ".join(rng.choices(words,k=17+i%5))
        rows.append(Evidence(f"s{i%3}","edition",f"p{i+1}:0-{len(body)}",f"source {i%3}",body,f"https://example.invalid/p{i+1}",i+1))
    cache=ScopedLexicalCache(rows)
    queries=["AGRA+","AGRA++","AGRA-CAR","alpha beta","matrix","unseen"]
    count=0
    for subset in (rows,rows[:1],rows[:13],rows[::3],[]):
        for q in queries:
            assert lexical(q,subset)==cache(q,subset)
            assert acronym_lexical(q,subset)==acronym_lexical(q,subset,cache)
            count+=2
    x=rows[0];old=x.id;changed=replace(x,text=x.text+" alpha",locator="new-locator");assert old!=changed.id and x.id==old
    assert cache("alpha",[changed])==lexical("alpha",[changed])
    # A fresh unknown object falls back to scoped computation, not cached
    # global statistics. Candidate pagination must be deterministic.
    a,t=candidate_terms("AGRA",rows,limit=2,with_links=True,with_total=True)
    b,t2=candidate_terms("AGRA",rows,limit=2,with_links=True,with_total=True,offset=len(a))
    assert t==t2 and not {v["term"] for v in a}&{v["term"] for v in b}
    assert all(v["evidence_candidate"]["id"] in {x.id for x in rows} for v in a+b)
    print({"parity_controls":count,"cached_id_stable":True,"changed_id_distinct":True,"authorization_subset_parity":True,"candidate_page_nonoverlap":True})
if __name__=="__main__":run()
