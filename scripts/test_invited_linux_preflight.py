"""Static service draft + offline readiness for private synthetic public state."""
from __future__ import annotations
import argparse,getpass,json,os,shlex,socket,subprocess,sys,tempfile
from pathlib import Path
from hashlib import sha256
from test_owner_private_remote import certs
from test_invited_cf_access import private_dir,write
from test_invited_open_evidence import HOST,RESOURCE,ISSUER,AUD,A,SUBA
from app.evidence.invited_cf_access import PROFILE,Store,read_config,read_release
from app.evidence.owner_private_scope import canonical
ROOT=Path(__file__).resolve().parents[1]
H=lambda p:sha256(p.read_bytes()).hexdigest()

def run(candidate):
    counts={"preflight_cli":0,"renderer_cli":0,"static_unit_verify":0,"preflight_execstartpre":0};checks=[]
    with tempfile.TemporaryDirectory(prefix="invited-linux-preflight-") as td:
        root=Path(td);private_dir(root);state=root/"state";meta=root/"metadata";state.mkdir(mode=0o700);meta.mkdir(mode=0o700)
        ca,res,_=certs(root)
        for p in root.iterdir():
            if p.is_file():p.chmod(0o600)
        lock=ROOT/"packaging/mcp_owner_remote/requirements-linux-py312-runtime.txt"
        def setup(directory,body):
            c=directory/"catalog.json";catsha=write(c,(candidate/"catalog.json").read_bytes())
            r=directory/"release.json";rs=write(r,body)
            for n,src in (("origin-ca.pem",ca),("leaf.pem",res[0]),("leaf-key.pem",res[1]),("runtime-lock.txt",lock)):
                write(directory/n,src.read_bytes())
            with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
            f=directory/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog="catalog.json",catalog_sha256=catsha,release="release.json",release_sha256=rs,database="state.sqlite",server_certificate="leaf.pem",server_private_key="leaf-key.pem")))
            cfg=read_config(f);rows=read_release(r,rs);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
            import time
            store.invite(A,"linux-fixture",int(time.time())+3600);assert store.enroll(A,SUBA)
            if rows:store.set_scope(A,SUBA,"fixture",[next(iter(rows))])
            return {"config":f,"release":r,"catalog":c,"ca":directory/"origin-ca.pem","lock":directory/"runtime-lock.txt","cfg":cfg,"rows":len(rows)}
        d=setup(state,(candidate/"release.json").read_bytes())
        m=setup(meta,canonical({"schema":"independently-reviewed-excerpts-v1","review_reference":"metadata-fixture","excerpts":[]}))
        before={x["cfg"].database:H(x["cfg"].database) for x in (d,m)}
        def args(x,profile):
            return ["--config",str(x["config"]),"--config-sha256",H(x["config"]),"--release-sha256",H(x["release"]),"--catalog-sha256",H(x["catalog"]),"--runtime-lock",str(x["lock"]),"--runtime-lock-sha256",H(x["lock"]),"--origin-ca",str(x["ca"]),"--origin-ca-sha256",H(x["ca"]),"--origin-tls-name","127.0.0.1","--content-profile",profile]
        def pre(x,profile,override=None,ok=True):
            counts["preflight_cli"]+=1
            flags=args(x,profile)
            for k,v in (override or {}).items():flags[flags.index(k)+1]=str(v)
            p=subprocess.run([sys.executable,"-B","-m","app.evidence.invited_linux_preflight",*flags],env=os.environ|{"PYTHONPATH":str(ROOT/"backend")},capture_output=True,text=True,timeout=15)
            assert (p.returncode==0)==ok,(p.returncode,p.stderr[:160]);return json.loads(p.stdout) if ok else None
        a=pre(d,"reviewed-evidence");b=pre(m,"metadata-only")
        assert a["reviewed_excerpts"]==317 and b["reviewed_excerpts"]==0 and a["aggregate_state"]["scope_rows"]==1 and b["aggregate_state"]["scope_rows"]==0
        assert a["offline_ready"] and b["offline_ready"] and not a["external_issuer_dns_access_host_verified"]
        assert A not in json.dumps(a) and SUBA not in json.dumps(a)
        checks.append("metadata-only-and-reviewed-evidence-distinct-private-authority-and-tls-offline")
        pre(d,"metadata-only",ok=False);pre(m,"reviewed-evidence",ok=False)
        for k,v in (("--config-sha256","0"*64),("--release-sha256","0"*64),("--catalog-sha256","0"*64),("--runtime-lock-sha256","0"*64),("--origin-ca-sha256","0"*64),("--origin-tls-name","wrong.example.invalid")):
            pre(d,"reviewed-evidence",{k:v},ok=False)
        # Version mismatch with otherwise matching runtime lock hash.
        alternate=state/"bad-version.txt";raw=d["lock"].read_bytes().replace(b"anyio==4.16.0",b"anyio==0.0.1");write(alternate,raw)
        pre(d,"reviewed-evidence",{"--runtime-lock":alternate,"--runtime-lock-sha256":H(alternate)},ok=False)
        # A live or other local listener must block fresh-start preflight.
        with socket.socket() as s:s.bind(("127.0.0.1",d["cfg"].listen_port));s.listen(2);pre(d,"reviewed-evidence",ok=False)
        # Configuration swapped to a different state authority; all file pins
        # themselves valid, but DB is still the original authority.
        doc=json.loads(d["config"].read_bytes());doc["audience"]="1"*64
        altered=state/"other-config.json";write(altered,canonical(doc))
        pre(d,"reviewed-evidence",{"--config":altered,"--config-sha256":H(altered)},ok=False)
        # Local accidental-start guard rejects any retirement marker without
        # reading it; cannot be mistaken for a distributed fence.
        marker=state/"retired-origin.json"
        write(marker,b"malformed-marker-still-blocks")
        pre(d,"reviewed-evidence",ok=False)
        rr=subprocess.run([sys.executable,"-B","-m","app.evidence.invited_cf_access","--config",str(d["config"]),"--enable-invited-origin","serve"],env=os.environ|{"PYTHONPATH":str(ROOT/"backend")},capture_output=True,text=True,timeout=15)
        assert rr.returncode!=0
        counts["retired_direct_serve"]=1
        marker.unlink()
        marker.symlink_to(state/"nonexistent")
        pre(d,"reviewed-evidence",ok=False)
        marker.unlink()
        checks.append("retired_marker_and_dangling_link_refused_preflight_and_direct_serve")
        assert all(H(path)==h for path,h in before.items())
        checks.append("wrong-profile-digest-dependency-san-listener-and-database-authority-refused")
        def render(x,profile,out,queue=False,over=None,ok=True):
            counts["renderer_cli"]+=1
            flags=["--install-root",str(ROOT),"--state-dir",str(x["config"].parent),"--venv",str(Path(sys.executable).parent.parent.resolve()),"--out",str(out),"--run-user",getpass.getuser(),"--config-sha256",H(x["config"]),"--release-sha256",H(x["release"]),"--catalog-sha256",H(x["catalog"]),"--runtime-lock-sha256",H(x["lock"]),"--origin-ca-sha256",H(x["ca"]),"--origin-tls-name","127.0.0.1","--content-profile",profile]
            if queue:flags.append("--enable-bounded-queue")
            for k,v in (over or {}).items():flags[flags.index(k)+1]=str(v)
            p=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/render_invited_linux_unit.py"),*flags],capture_output=True,text=True,timeout=15)
            assert (p.returncode==0)==ok,(p.returncode,p.stderr[:160]);return json.loads(p.stdout) if ok else None
        imm=root/"ecargo-trial-immediate.service";queue=root/"ecargo-trial-queued.service"
        assert not render(m,"metadata-only",imm)["bounded_queue"]
        assert render(d,"reviewed-evidence",queue,queue=True)["bounded_queue"]
        for path in (imm,queue):
            txt=path.read_text()
            p=subprocess.run(["systemd-analyze","verify","--man=no",str(path)],capture_output=True,text=True,timeout=30)
            assert p.returncode==0,p.stderr[:300];counts["static_unit_verify"]+=1
            preline=next(line.removeprefix("ExecStartPre=") for line in txt.splitlines() if line.startswith("ExecStartPre="))
            # Run only the verified **read-only** command, never ExecStart or systemctl.
            r=subprocess.run(shlex.split(preline),env=os.environ|{"PYTHONPATH":str(ROOT/"backend")},capture_output=True,text=True,timeout=15)
            assert r.returncode==0 and json.loads(r.stdout)["offline_ready"];counts["preflight_execstartpre"]+=1
            assert "ProtectSystem=strict" in txt and "CapabilityBoundingSet=" in txt and "ReadWritePaths=" in txt
        assert "--enable-bounded-invited-queue" not in imm.read_text() and "--enable-bounded-invited-queue" in queue.read_text()
        render(d,"reviewed-evidence",root/"root.service",over={"--run-user":"root"},ok=False)
        render(d,"reviewed-evidence",root/"nested.service",over={"--state-dir":ROOT/"bad"},ok=False)
        render(d,"reviewed-evidence",queue,ok=False)
        assert all(H(path)==h for path,h in before.items())
        checks.append("actual-static-systemd-verify-and-only-execstartpre-default-queue-draft")
        return {"counts":counts,"checks":checks,"metadata_excerpts":0,"body_excerpts":317,"runtime_versions":a["runtime_versions"],"actual_service_started":False,"aws_provisioned":False,"external_endpoint_verified":False,"private_actual_corpus_read":False,"actual_grants_created":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=run(a.candidate)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
