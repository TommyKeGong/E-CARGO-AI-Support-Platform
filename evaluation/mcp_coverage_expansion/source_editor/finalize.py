from pathlib import Path
import json,collections,hashlib,re,math
D=Path(__file__).parent; BASE=D.parent
rows=[json.loads(l) for l in (D/'screen-private.jsonl').read_text().splitlines()]
old=[json.loads(l) for l in (BASE/'mcp-managed-work/evaluation/mcp_academic_scope/approved-315-metadata.jsonl').read_text().splitlines()]
# Explicit editor decisions from question-blind review. Start offsets refer to screened
# complete sentence candidates; every accepted start is paired with exact hashed text.
# Adjacent full sentences are packed together solely on their natural source sequence.
select={
 'training':{
  2:[3621,3866],3:[105,1918,2356,2457,3690],4:[658,2245],
  5:[181],7:[]},
 'offload':{
  1:[1693,1885,2063,2923,3235,3306,3456,3611,3690,3807],
  2:[162,255,406,481,788,982,1137,1519,1672,1820,1916,2076,2164,2245,2377,2520,2852,2994,3116,3295,3360,3449,3598,3875,4401],
  3:[185,595,922,1054,1235,1357,1679,1760,1947,2146],
  4:[1689,1841,1963,2082,2505,2630,2746,2925,3359,3443,3708,3836,3925],
  5:[811,980,1357,2118,2265,2716,3428,3583,3676,3810,3961,4154],
  6:[2643,2740,2810,2968],
  7:[46,168,305,421,504,623,765,874,1035,4145,4249],
  8:[803,918,1041,1206,1278,1444,1611,1644,2285,2404,2554],
  9:[2167],10:[2476,2654,2769,3176],
  11:[160,867,1035,1185,1351],12:[1607],
  13:[1398,1523,1637,1974],14:[2665],
  15:[126,272],16:[2192,2296,2687],17:[150,1902,2176,2810,2891,2961],19:[463,1242]}}
# Explicit exclusions grouped by transparent generic editorial reasons.
specific={}
def reasons(k,p,starts,reason):
 for start in starts:specific[k,p,start]=reason
reasons('training',2,[0],'page-fragment-header')
reasons('training',2,[2501,2549,2594,2685,2780],'article-navigation')
reasons('training',3,[0],'page-fragment-header')
reasons('training',3,[2538,3220,3251],'table-caption-or-merged-table')
reasons('training',4,[0,157],'running-header-or-heading-contamination')
reasons('training',4,[340,364,483,531,637,1311,1911,2161,2223,2891],'heading-or-context-dependent-method-signpost')
reasons('training',5,[0,37],'header-or-heading')
reasons('offload',1,[2258,2402],'experimental-result')
reasons('offload',2,[0,111],'page-fragment-or-lead-in')
reasons('offload',3,[0],'running-header')
reasons('offload',3,[2927,3788],'dependent-or-experimental-result')
reasons('offload',3,[3973,4055,4137],'article-navigation')
reasons('offload',4,[0,61,161,210,322],'page-fragment-or-navigation-or-heading')
reasons('offload',5,[0],'page-fragment')
reasons('offload',5,[2786],'table-reference')
reasons('offload',6,[0,890,2026],'fragment-or-heading-caption')
reasons('offload',7,[0],'page-fragment')
reasons('offload',7,[1163,1373,1470,1540,1698,1829,1999,2121,2259,2375,2458,2577,2719,2831,2993,3120,3334,3395,3539,3722,3759,3820,3964],'duplicate-embedded-peer-review-layer-or-caption')
reasons('offload',8,[738],'dependent-fragment')
reasons('offload',8,[2010,2685,2885,3138,3391,3704,3876],'table-example-or-caption')
reasons('offload',9,[0,43,102,482,531,841,908,1203,1273,1532,1588,1843],'table-or-heading')
reasons('offload',10,[0,520,2630],'page-fragment-or-heading-table')
reasons('offload',11,[0,265,1277,2338,2768,2867],'table-example-heading-or-context-dependent')
reasons('offload',13,[471,535,647,718,870],'heading-or-math-adjacent')
reasons('offload',14,[0,40,1765,2046,2200,2368,2579],'heading-or-numeric-table-example')
reasons('offload',15,[0,949],'page-header-or-generic-lead-in')
reasons('offload',16,[0,956],'page-header-or-pseudocode')
reasons('offload',17,[0,270,452,836,1211,1784],'page-fragment-or-pseudocode')
reasons('offload',18,[0,2040],'pseudocode-or-generic-non-domain')
reasons('offload',19,[1311,1469],'table-reference-or-caption')
# Reject standalone sentences that cannot carry enough meaning without the
# preceding excluded sentence. We make conservative removals rather than
# clip/rewrite author text.
for k,p,starts in [
 ('training',3,[2356]),('training',4,[2245]),('training',5,[181]),
 ('offload',2,[1519,1672,2076,2520,3295,3360,4401]),
 ('offload',3,[1679,1760]),('offload',4,[1689,2746]),
 ('offload',5,[1357,2716,3583,4154]),('offload',6,[2643,2740]),
 ('offload',7,[4145]),('offload',8,[803,1206,1278,1611,1644,2404,2554]),
 ('offload',11,[160,1185,1351]),('offload',12,[1607]),
 ('offload',13,[1974]),('offload',14,[2665]),('offload',15,[272]),
 ('offload',16,[2192,2296]),('offload',17,[1902,2891,2961]),('offload',19,[463,1242])]:
 for a in starts:
  if a in select[k].get(p,[]):select[k][p].remove(a);specific[k,p,a]='context-dependent-without-complete-local-antecedent'
for z in rows:
 k,p,start=z['source_key'],z['page'],z['start_char']
 if z['mechanical_reason']: z['decision']=z['mechanical_reason']
 elif start in select[k].get(p,[]): z['decision']='eligible-authorial-prose'
 elif (k,p,start) in specific:z['decision']=specific[k,p,start]
 elif re.search(r'[=×≤≥∑∆∈∗Φαβσ]|\b[QPRWT]\[|\bAlgorithm \d:|\bStep \d:',z['text']):z['decision']='formula-or-formal-pseudocode'
 else:z['decision']='nonstandalone-lead-in-or-formal-example-or-noise'
eligible=[z for z in rows if z['decision']=='eligible-authorial-prose']
assert all(z['mechanical_reason'] is None for z in eligible)
def sha(t):return hashlib.sha256(t.encode()).hexdigest()
# Keep individual complete sentences as source units; group adjacent only if no
# paragraph / explicit concept break is evident from the screen. For robustness
# use one sentence per excerpt -- source-order natural sentence boundaries --
# avoiding guessing paragraph structure from normalized text.
groups=[]
for z in eligible:groups.append(z)
result=[]
for k in select:
 g=[z for z in groups if z['source_key']==k]; N=len(g)
 chosen=set(range(N)) if N<=58 else {((2*i+1)*N)//116 for i in range(58)}
 for ix,z in enumerate(g):
  z['sampling']='selected' if ix in chosen else 'eligible-systematic-not-selected'
  if ix not in chosen:continue
  m=next(t for t in old if t['source_key']==k)
  row={i:m[i] for i in ['attribution','doi','edition','license_url','paper','publisher','source_key','title']}
  a,b,p=z['start_char'],z['end_char'],z['page'];s=z['text']
  row.update(id=f'expansion-{z["id"]}',page=p,pdf_page=p,start_char=a,end_char=b,normalized_page_sha256=z['page_sha256'],sha256=z['sha256'],unicode_chars=len(s),loc=f'p{p}:{a}-{b}',locator=f'p{p}:{a}-{b}',url=m['publisher']+f'/pdf#page={p}',selection='question-blind-authorial-complete-sentence',text=s)
  assert 0<len(s)<=640 and len(s)==b-a and sha(s)==row['sha256']
  assert all(not (o['edition']==row['edition'] and o['page']==p and a<o['end_char'] and b>o['start_char']) for o in old)
  result.append(row)
assert len(result)<=116 and all(sum(x['source_key']==k for x in result)<=58 for k in select)
assert len(set(x['id'] for x in result))==len(result)
for i,z in enumerate(result):
 assert all(not (o['edition']==z['edition'] and o['page']==z['page'] and z['start_char']<o['end_char'] and z['end_char']>o['start_char']) for o in result[:i])
def jsonl(path,items):path.write_text(''.join(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n' for x in items))
jsonl(D/'expansion-private.jsonl',result)
jsonl(D/'expansion-metadata.jsonl',[{k:v for k,v in z.items() if k!='text'} for z in result])
jsonl(D/'screen-decisions-metadata.jsonl',[{k:v for k,v in z.items() if k!='text'} for z in rows])
print('Candidate decisions:',collections.Counter(z['decision'] for z in rows))
print('Eligible:',collections.Counter(z['source_key'] for z in eligible))
print('Selected:',collections.Counter(z['source_key'] for z in result))
print('Selected chars:',{k:sum(z['unicode_chars'] for z in result if z['source_key']==k) for k in select})
