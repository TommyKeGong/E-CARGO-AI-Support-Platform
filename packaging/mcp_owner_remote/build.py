"""Build the owner-private remote candidate from one frozen public source snapshot."""
import argparse,base64,csv,hashlib,io,json,os,subprocess,tempfile,zipfile
from pathlib import Path
SOURCE="091253c388d1d01ed9eb52cc87e3fbe437f7cc83"
PACKAGE="ecargo_owner_remote"
MODULES=("__init__","identifiers","service","owner_corpus","owner_private_scope","owner_private_remote","owner_private_operator","remote_transport","issuer_introspection","protected","mcp_adapter","public_bibliography")

def sha(data):return hashlib.sha256(data).hexdigest()
def main(a):
    py=a.python.absolute()
    versions=subprocess.check_output([str(py),"-c","from importlib.metadata import version; print(version('setuptools'),version('wheel'))"]).decode().strip()
    if versions!="80.9.0 0.45.1":raise ValueError("Pinned build tools required")
    a.out.mkdir(parents=True,exist_ok=True)
    if any(a.out.iterdir()):raise ValueError("Fresh output required")
    with tempfile.TemporaryDirectory(prefix="owner-remote-wheel-") as td:
        root=Path(td);pkg=root/PACKAGE;pkg.mkdir()
        files={}
        for name in MODULES:
            data=subprocess.check_output(["git","--no-replace-objects","-C",str(a.repo),"show",f"{SOURCE}:backend/app/evidence/{name}.py"])
            (pkg/(name+".py")).write_bytes(data);files[name+".py"]=sha(data)
        template=Path(__file__).with_name("pyproject.toml").read_bytes()
        (root/"pyproject.toml").write_bytes(template)
        (pkg/"_version.py").write_text(f"__version__='1.0.0+git.{SOURCE[:12]}'\n")
        (pkg/"SOURCE_MANIFEST.json").write_text(json.dumps(dict(source_commit=SOURCE,files=files,template_sha256=sha(template)),sort_keys=True)+"\n")
        subprocess.run([str(py),"-m","pip","wheel","--no-index","--no-deps","--no-build-isolation","--wheel-dir",str(a.out),str(root)],check=True,env={**os.environ,"SOURCE_DATE_EPOCH":"315532800"})
    wheel=next(a.out.glob("ecargo_owner_remote-*.whl"))
    with zipfile.ZipFile(wheel) as z:
        names=z.namelist();assert len(names)==len(set(names))
        assert {x for x in names if x.startswith(PACKAGE+"/")}=={PACKAGE+"/"+x for x in (*files,"_version.py","SOURCE_MANIFEST.json")}
        for n,h in files.items():assert sha(z.read(PACKAGE+"/"+n))==h
        assert all(n.startswith(PACKAGE+"/") or ".dist-info/" in n for n in names)
        record=next(n for n in names if n.endswith("/RECORD"))
        rows=list(csv.reader(io.StringIO(z.read(record).decode())))
        assert {x[0] for x in rows}==set(names)
        for name,digest,size in rows:
            if name==record:assert not digest and not size
            else:
                data=z.read(name);assert size==str(len(data)) and digest=="sha256="+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
    print(json.dumps({"wheel":wheel.name,"bytes":wheel.stat().st_size,"sha256":sha(wheel.read_bytes()),"source_commit":SOURCE,"runtime_modules":len(files)}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--repo",required=True,type=Path);p.add_argument("--out",required=True,type=Path);p.add_argument("--python",required=True,type=Path);main(p.parse_args())