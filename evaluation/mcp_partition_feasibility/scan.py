"""Question-blind partition feasibility. No benchmark query/results or raw corpus I/O."""
from evaluation.mcp_candidate_depth.bank import pinned, normalize, sha, ROOT, COUNTS, SIXTH_SHA, BANK_SHA
from pathlib import Path
from collections import Counter, defaultdict
import json, re, pypdf, argparse, statistics
HERE=Path(__file__).resolve().parent
assert sha((HERE/'PROTOCOL.md').read_bytes())=='5c7478a8d74be6bbf07f5c88f908b719ce8527f55ed63dab124ebd2fb7496ce5'
assert pypdf.__version__=='6.21.4'
bank=json.loads(pinned('evaluation/mcp_external_source_pairs/bank-verified.json'))
assert bank['source_counts']==COUNTS and bank['external_transfer_authorization'] is False and bank['human_review_or_production_claim'] is False
expected={r['excerpt_id']:r for r in bank['bank']};assert len(expected)==384
scopes={x['key']:x for x in json.loads(pinned('evaluation/mcp_academic_scope/scopes.json'))['sources']}
scopes['gmraccf']={'pdf_path':'../p1-approved/gmraccf.pdf','edition':SIXTH_SHA,'pages':15,'doi':'10.26599/tst.2023.9010145','license_url':'https://creativecommons.org/licenses/by/4.0/'}
meta=[json.loads(l) for f in ('evaluation/mcp_academic_scope/approved-315-metadata.jsonl','evaluation/mcp_gmraccf_pool/approved-metadata.jsonl') for l in pinned(f).splitlines() if l]
assert len(meta)==384 and {r['id'] for r in meta}==set(expected)
abbr=re.compile(r'(?:\b(?:e\.g|i\.e|et al|etc|vs|cf|fig|eq|dr|mr|mrs|prof|no|vol|pp|al|approx|ref|sec)\.|\b[A-Za-z]\.|\d\.|\.\.\.|\]\.|\)\.)$',re.I)

def cuts_for(t):
 L=len(t)
 if not 140<=L<=800:return 'length',None
 if not re.match(r'[A-Z][a-zA-Z]+\b',t) or not re.search(r'[.!?]$',t):return 'parent_boundary',None
 cuts=[m.end() for m in re.finditer(r'(?<=\S) (?=\S)',t) if 70<=m.end()<=400 and 70<=L-m.end()<=400]
 if not cuts:return 'no_space',None
 def is_boundary(m):
  return not abbr.search(t[:m.start()+1]) and not re.search(r'\b(?:https?://|doi:)[^ ]*$',t[:m.start()+1],re.I)
 boundaries=[m.end() for m in re.finditer(r'[.!?] (?=[A-Z][A-Za-z]+\b)',t) if is_boundary(m)]
 bc=[x for x in boundaries if x in cuts]
 if not bc:return 'no_sentence_cut',None
 a=min(cuts,key=lambda k:(abs(2*k-L),k)); b=min(bc,key=lambda k:(abs(2*k-L),k))
 if not any(x<=a for x in boundaries) or not any(x>=a for x in boundaries):return 'a_intact_sentence',None
 if abs(a-b)<20 or len(re.findall(r'\b[A-Za-z]+\b',t[min(a,b):max(a,b)]))<3:return 'difference',None
 return 'manual_review_required',(a,b)

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--output',action='store_true');args=parser.parse_args()
 out={'protocol_sha256':sha((HERE/'PROTOCOL.md').read_bytes()),'bank_sha256':BANK_SHA,'question_blind':True,'source_reports':{},'parents':[]}
 for k,s in scopes.items():
  rows=[r for r in meta if r['paper']==k]; assert len(rows)==COUNTS[k]
  path=(ROOT/s['pdf_path']).resolve(strict=True); pdf=pypdf.PdfReader(path)
  source_ok=sha(path.read_bytes())==s['edition'] and len(pdf.pages)==s['pages'] and s['license_url']=='https://creativecommons.org/licenses/by/4.0/'
  cache={}; fail_pages=set(); failures=Counter(); ranges=defaultdict(list); checks={}
  for r in rows:
   br=expected[r['id']]; pg,lo,hi=r['page'],r['start_char'],r['end_char']
   assert 1<=pg<=s['pages']
   if pg not in cache:cache[pg]=normalize(pdf.pages[pg-1].extract_text())
   t=cache[pg][lo:hi]
   tests={'source_fields':r['source_key']==k and r['edition']==s['edition'] and r['doi'].casefold()==s['doi'].casefold() and r['license_url']==s['license_url'] and br['edition']==s['edition'] and br['physical_page']==pg and br['start_char']==lo and br['end_char']==hi and r['locator']==br['locator']==f'p{pg}:{lo}-{hi}',
          'interval':0<=lo<hi<=len(cache[pg]) and not any(lo<b and a<hi for a,b in ranges[pg]),
          'page_digest':sha(cache[pg].encode())==br['normalized_page_sha256'],
          'span_digest':sha(t.encode())==r['sha256']==br['excerpt_sha256'] and len(t)==br['unicode_chars'],
          'unique':cache[pg].count(t)==1}
   ranges[pg].append((lo,hi));checks[r['id']]=tests
   if not all(tests.values()):fail_pages.add(pg);failures.update(x for x,v in tests.items() if not v)
  c=Counter(); page_set=set()
  for r in rows:
   pg,lo,hi=r['page'],r['start_char'],r['end_char']; t=cache[pg][lo:hi]
   rec={'id':r['id'],'source':k,'doi':r['doi'],'edition_sha256':s['edition'],'physical_page':pg,'start':lo,'end':hi,'unicode_chars':hi-lo,'expected_text_sha256':r['sha256'],'checks':checks[r['id']]}
   if not source_ok or failures:
    cat='source_hold_provenance'; pair=None
   else:cat,pair=cuts_for(t)
   rec['status']=cat;c[cat]+=1
   if pair:
    page_set.add(pg);a,b=pair;rec['a_cut']=a;rec['b_cut']=b;rec['distance']=abs(a-b)
    for arm,cut in [('a',a),('b',b)]:
     x,y=t[:cut],t[cut:];assert x+y==t and x.encode()+y.encode()==t.encode() and 70<=len(x)<=400 and 70<=len(y)<=400
     rec[arm+'_children']=[{'start':lo,'end':lo+cut,'sha256':sha(x.encode()),'unicode_chars':len(x)},{'start':lo+cut,'end':hi,'sha256':sha(y.encode()),'unicode_chars':len(y)}]
   out['parents'].append(rec)
  out['source_reports'][k]={'source_pdf_checks_pass':source_ok,'metadata_rows':len(rows),'provenance_failed_pages':sorted(fail_pages),'provenance_failures':dict(failures),'stage_counts':dict(c),'prescreen_pages':sorted(page_set),'permission_scope':'parent-confirmed exact existing isolated local study only; no external release, author/host authority or downstream grant'}
  print(k,dict(c),'prescreen_pages',len(page_set),'provenance_failures',dict(failures))
 if args.output:
  dest=HERE/'prescreen.json';dest.write_text(json.dumps(out,indent=2)+'\n');print('prescreen_sha256',sha(dest.read_bytes()))
if __name__=='__main__':main()
