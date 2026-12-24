import json,re,hashlib,unicodedata,pypdf,logging
from pathlib import Path
logging.getLogger('pypdf').setLevel(logging.ERROR)
BASE=Path(__file__).resolve().parent.parent
SOURCE=BASE/'mcp-managed-work/evaluation/mcp_academic_scope/approved-315-metadata.jsonl'
old=[json.loads(l) for l in SOURCE.read_text().splitlines()]
PAPERS={'training':('e3-frozen/training.pdf',{1:[(1178,2539),(2660,4436)],2:[(0,4570)],3:[(0,3794)],4:[(0,3031)],5:[(0,2302)],6:[(0,1872)],7:[(0,1384)]}),'offload':('p1-approved/offload-v2.pdf',{1:[(1229,2811),(2923,4335)],**{i:[(0,100000)] for i in range(2,19)},19:[(0,1725)]})}
def norm(t): return " ".join(unicodedata.normalize("NFKC",re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])","",t)).split())
def hash_text(t):return hashlib.sha256(t.encode()).hexdigest()
out=[]
for k,(f,pages) in PAPERS.items():
 m=[z for z in old if z['source_key']==k]
 reader=pypdf.PdfReader(BASE/f)
 assert hashlib.sha256((BASE/f).read_bytes()).hexdigest()==m[0]['edition']
 for i,p in enumerate(reader.pages,1):
  t=norm(p.extract_text())
  oo=[z for z in m if z['page']==i]
  for z in oo:
   assert hash_text(t[z['start_char']:z['end_char']])==z['sha256'], (k,i,z['id'])
  if i not in pages: continue
  for lo,hi in pages[i]:
   hi=min(hi,len(t))
   # retain only bounds aligned with complete sentence, manual review follows
   cuts=[lo]+[a.end() for a in re.finditer(r'(?<=[.!?])\s+(?=[A-Z])',t[lo:hi],re.ASCII)]
   cuts=[lo]+[lo+a for a in cuts[1:]]+[hi]
   for start,end in zip(cuts,cuts[1:]):
    while start<end and t[start].isspace():start+=1
    while end>start and t[end-1].isspace():end-=1
    if not start<end:continue
    s=t[start:end]
    reason=None
    if any(start<z['end_char'] and end>z['start_char'] for z in oo):reason='old-overlap'
    elif len(s)>640:reason='overlong-individual-candidate'
    elif len(s)<20 or not s.endswith(('.', '?','!')):reason='fragment-or-short'
    out.append(dict(id=f'{k}-p{i:02d}-{start:04d}-{end:04d}',source_key=k,page=i,start_char=start,end_char=end,sha256=hash_text(s),page_sha256=hash_text(t),text=s,mechanical_reason=reason))
Path(__file__).with_name('screen-private.jsonl').write_text(''.join(json.dumps(z,ensure_ascii=False)+'\n' for z in out))
for z in out:
 if not z['mechanical_reason']:print(z['id'],z['text'])
