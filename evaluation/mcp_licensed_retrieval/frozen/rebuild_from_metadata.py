"""Rebuild E2 local corpus from metadata-only offsets and the exact licensed publisher PDFs.
Requires pypdf 6.21.4. Does not download files, search, rank, call AI or alter metadata.
Run in a directory containing corpus-metadata.jsonl, versions.json and agra.pdf/training.pdf.
"""
from pathlib import Path
from collections import defaultdict
import hashlib, json, re, unicodedata, argparse
import pypdf

def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
def norm(t):
    return ' '.join(unicodedata.normalize('NFKC',re.sub(r'(?<=[a-z])-\s*\n(?=[a-z])','',t)).split())
def verify(root, target):
    if pypdf.__version__!='6.21.4': raise ValueError('Require pypdf 6.21.4')
    meta=[json.loads(s) for s in (root/'corpus-metadata.jsonl').read_text().splitlines() if s]
    versions=json.loads((root/'versions.json').read_text())
    pages={}
    for key in ['agra','training']:
        path=root/(key+'.pdf')
        v=versions[key]
        if sha(path.read_bytes())!=v['sha256']: raise ValueError('Wrong edition: '+key)
        reader=pypdf.PdfReader(path)
        if len(reader.pages)!=v['pages']: raise ValueError('Wrong page count')
        pages[key]=[norm(p.extract_text()) for p in reader.pages]
    ids=set(); slices=defaultdict(list)
    for row in meta:
        key,page,lo,hi=row['paper'],row['page'],row['start_char'],row['end_char']
        assert row['id'] not in ids; ids.add(row['id'])
        assert row['edition']==versions[key]['sha256']
        assert 1<=page<=len(pages[key]) and 0<=lo<hi<=len(pages[key][page-1])
        assert row['locator']==f'p{page}:{lo}-{hi}'
        assert row['license_url']=='https://creativecommons.org/licenses/by/4.0/'
        assert all(hi<=a or lo>=b for a,b in slices[key,page])
        slices[key,page].append((lo,hi))
        body=pages[key][page-1][lo:hi]
        if sha(body)!=row['sha256']: raise ValueError('Wrong evidence hash: '+row['id'])
        row['text']=body
    target.write_text(''.join(json.dumps(r,sort_keys=True,ensure_ascii=False)+'\n' for r in meta),encoding='utf-8')
    frozen=json.loads((root/'frozen_manifest.json').read_text())
    value=sha(target.read_bytes())
    if value!=frozen['hashes']['corpus.jsonl']: raise ValueError('Wrong reconstructed corpus hash')
    print(json.dumps({'passages':len(meta),'sha256':value,'edition_checks':len(versions),'disjoint':True},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--directory',type=Path,default=Path(__file__).resolve().parent)
    p.add_argument('--output', type=Path,required=True)
    a=p.parse_args()
    verify(a.directory,a.output)
