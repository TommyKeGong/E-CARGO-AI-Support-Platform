"""Optional scoped acronym/term retrieval; no predefined E-CARGO taxonomy."""
from __future__ import annotations
from collections import defaultdict
import re
from .service import lexical

def normalize_label(query):
    q=query.strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:[-\u2010\u2011\u2013][A-Za-z0-9]+)*(?:\+{1,3})?",q) or len(q)>24:
        return None
    return re.sub(r"[-\u2010\u2011\u2013]","",q).upper()

def label_pattern(label):
    # Distinguish GRA from GRA+ and GRA++, accept hyphen-separated variants.
    chars=[re.escape(x) for x in label.rstrip("+")]
    stem=r"[-\u2010\u2011\u2013]?".join(chars)
    plus=re.escape(label[len(label.rstrip("+")):])
    return re.compile(r"(?<![A-Za-z0-9+])"+stem+plus+r"(?![A-Za-z0-9+])",re.I)

def acronym_lexical(query,rows):
    base=lexical(query,rows)
    label=normalize_label(query)
    if label is None:return base
    pattern=label_pattern(label)
    matches={x.id for x in rows if pattern.search(x.text)}
    if not matches:return base
    normalized=lexical(label,rows)
    ranking=list(dict.fromkeys(base+normalized))
    exact=[i for i in ranking if i in matches]
    exact.extend(sorted(matches-set(exact)))
    return exact+[i for i in ranking if i not in matches]

def candidate_terms(anchor,rows,limit=30):
    anchor=normalize_label(anchor)
    if not anchor or len(anchor.strip("+"))<2:raise ValueError("Use a short acronym family label")
    # Extract written uppercase tokens only, including suffix/prefix/plus.
    # Repeated candidates are not a certified taxonomy. OCR and abbreviations
    # may produce aliases; host must fetch actual passages to verify meaning.
    pat=re.compile(r"(?<![A-Za-z0-9+])[A-Z][A-Z0-9]{1,17}(?:\+{1,3})?(?![A-Za-z0-9+])")
    stats=defaultdict(lambda:[set(),set(),0])
    for row in rows:
        for term in set(pat.findall(row.text)):
            if anchor not in term:continue
            st=stats[term];st[0].add(row.source);st[1].add((row.source,row.page));st[2]+=1
    candidates=[{"term":term,"sources":len(st[0]),"pages":len(st[1]),"windows":st[2]} for term,st in stats.items() if st[2]>=2 and len(st[1])>=2]
    return sorted(candidates,key=lambda x:(-x["pages"],-x["windows"],x["term"]))[:limit]

def diversify(groups,cap=5):
    """Round-robin unique IDs across ranked subqueries; fixed total evidence cap."""
    seen=set();out=[[] for _ in groups]
    for rank in range(max((len(g) for g in groups),default=0)):
        for i,g in enumerate(groups):
            if rank>=len(g) or g[rank]["id"] in seen:continue
            row=g[rank];seen.add(row["id"]);out[i].append(row)
            if len(seen)>=cap:return out
    return out
