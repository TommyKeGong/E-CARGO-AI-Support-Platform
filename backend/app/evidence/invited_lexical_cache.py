"""Immutable scoped lexical token cache: no cross-principal corpus statistics."""
from __future__ import annotations
from collections import Counter
import math
from .service import _tokens,lexical

class ScopedLexicalCache:
    """Tokenize each immutable release row once; rank only current authorized rows."""
    def __init__(self,rows):
        self.entries={}
        for row in rows:
            terms=Counter(_tokens(f"{row.title} {row.text} {row.doi or ''} {row.isbn or ''}"))
            self.entries[id(row)]=(row,row.id,terms,sum(terms.values()))

    def get(self,row):
        entry=self.entries.get(id(row))
        if entry is None or entry[0] is not row:raise KeyError("Not in immutable snapshot")
        return entry

    def __call__(self,query,rows):
        if not rows:return []
        try:entries=[self.get(r) for r in rows]
        except KeyError:return lexical(query,rows)
        terms=set(_tokens(query));n=len(entries)
        avg=max(1.0,sum(x[3] for x in entries)/n)
        idfs={t:math.log1p((n-df+.5)/(df+.5)) for t in terms if (df:=sum(t in x[2] for x in entries))}
        ranked=[]
        for _,key,freq,length in entries:
            score=sum(idf*2.2*freq[t]/(freq[t]+1.2*(.25+.75*length/avg)) for t,idf in idfs.items() if t in freq)
            if score:ranked.append((-score,key))
        return [k for _,k in sorted(ranked)]
