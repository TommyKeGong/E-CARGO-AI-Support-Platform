"""Actual independently reviewed public B→D intake plan/apply + guard controls."""
from __future__ import annotations
import argparse,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from prepare_reviewed_source_extension import atomic_publish,CONFIRM
ROOT=Path(__file__).resolve().parents[1]
E=ROOT/"evaluation/mcp_public_vor_intake"
R=ROOT/"evaluation/mcp_invited_adjacent/interface-candidates.jsonl"
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def run(base,pdf,d):
    count=0;checks=[]
    before={n:H(base/n) for n in ("release.json","catalog.json","release-receipt.json")}
    with tempfile.TemporaryDirectory(prefix="vor-generic-intake-") as td:
        root=Path(td)
        if os.name=="posix":root.chmod(0o700)
        source=E/"source.json";primary=E/"primary.json";secondary=E/"secondary.json"
        out=root/"candidate-a"
        def call(mode,*,target=out,src=source,pri=primary,sec=secondary,ranges=R,src_hash=None,expected=None,confirm=CONFIRM,base_hash=None,ok=True):
            nonlocal count;count+=1
            args=[sys.executable,"-B",str(ROOT/"scripts/prepare_reviewed_source_extension.py"),"--mode",mode,"--review-reference","fixture-operator","--base",str(base),"--base-release-sha256",base_hash or before["release.json"],"--base-receipt-sha256",before["release-receipt.json"],"--base-catalog-sha256",before["catalog.json"],"--source",str(src),"--source-sha256",src_hash or H(src),"--pdf",str(pdf),"--ranges",str(ranges),"--ranges-sha256",H(ranges),"--primary",str(pri),"--primary-sha256",H(pri),"--secondary",str(sec),"--secondary-sha256",H(sec),"--out",str(target)]
            if mode=="apply":args.extend(["--expect-plan-sha256",expected or "0"*64,"--confirm",confirm])
            p=subprocess.run(args,env=os.environ|{"PYTHONPATH":str(ROOT/"backend")},capture_output=True,text=True,timeout=90)
            assert (p.returncode==0)==ok,(mode,p.returncode,p.stderr[:200]);return json.loads(p.stdout) if ok else None
        p=call("plan");assert not out.exists() and p["candidate"]["new_excerpts"]==33
        call("apply",expected="0"*64,ok=False);assert not out.exists()
        call("apply",expected=p["plan_sha256"],confirm="NO",ok=False);assert not out.exists()
        call("apply",expected=p["plan_sha256"],target=root/"wrong-output",ok=False);assert not (root/"wrong-output").exists()
        a=call("apply",expected=p["plan_sha256"]);assert a["grants_created"] is False and out.is_dir()
        call("apply",expected=p["plan_sha256"],ok=False)
        checks.append("read-only-plan-target-bound-approval-stale-refused-atomic-publish-no-overwrite")
        second=root/"candidate-b";p2=call("plan",target=second);call("apply",target=second,expected=p2["plan_sha256"])
        assert all((out/n).read_bytes()==(second/n).read_bytes() for n in before)
        actual=json.loads((out/"release.json").read_bytes());expected=json.loads((d/"release.json").read_bytes())
        # Operator review reference differs, but exact content, edition, locator,
        # attribution, IDs and catalog parity are the same as frozen D.
        assert [x["evidence"] for x in actual["excerpts"]]==[x["evidence"] for x in expected["excerpts"]]
        assert (out/"catalog.json").read_bytes()==(d/"catalog.json").read_bytes()
        assert json.loads((out/"release-receipt.json").read_bytes())["all_ids_sha256"]==json.loads((d/"release-receipt.json").read_bytes())["all_ids_sha256"]
        checks.append("two-publishes-identical-and-exact-D-evidence-catalog-identity-parity")
        for n in ("wrong-base","wrong-source"):
            call("plan",target=root/n,base_hash="0"*64 if n=="wrong-base" else None,src_hash="0"*64 if n=="wrong-source" else None,ok=False);assert not (root/n).exists()
        # Wrong VOR licensing claim.
        s=json.loads(source.read_bytes());s["license_deposit"][0]["content-version"]="am"
        bad=root/"bad-source.json";bad.write_text(json.dumps(s))
        call("plan",target=root/"bad-license",src=bad,ok=False);assert not (root/"bad-license").exists()
        # Identical author/secondary references invalid even when file hashes match.
        call("plan",target=root/"same-review",sec=primary,ok=False);assert not (root/"same-review").exists()
        # Mismatching candidate range metadata and review bindings fail.
        badranges=root/"bad-ranges.jsonl";rr=[json.loads(x) for x in R.read_bytes().splitlines()];rr[0]["end_char"]-=1;badranges.write_text("".join(json.dumps(x)+"\n" for x in rr))
        call("plan",target=root/"changed-range",ranges=badranges,ok=False);assert not (root/"changed-range").exists()
        # Correctly re-bound review manifests still cannot hide an invalid range.
        def rebind(src):
            q=json.loads(src.read_bytes());q["ranges_sha256"]=H(badranges);dst=root/("changed-"+src.name);dst.write_text(json.dumps(q));return dst
        call("plan",target=root/"wrong-span",ranges=badranges,pri=rebind(primary),sec=rebind(secondary),ok=False);assert not (root/"wrong-span").exists()
        checks.append("fresh-source-rights-review-binding-and-span-geometry-fail-closed")
        target=root/"held-candidate";pp=call("plan",target=target)
        lock=root/("."+target.name+".reviewed-intake-lock");lock.write_text("")
        call("apply",target=target,expected=pp["plan_sha256"],ok=False);assert not target.exists();lock.unlink()
        # Failure during staged write leaves no output or partial temp content.
        real_write=None
        from prepare_reviewed_source_extension import write
        real_write=write
        def fail(path,data):
            if path.name=="catalog.json":raise OSError("fixture interrupted")
            return real_write(path,data)
        dest=root/"failed-write"
        try:
            with patch("prepare_reviewed_source_extension.write",side_effect=fail):atomic_publish(dest,b"fixture",b"fixture",b"fixture")
        except OSError:pass
        else:raise AssertionError("Injected failure not raised")
        assert not dest.exists() and not list(root.glob(".failed-write.stage-*"))
        checks.append("cooperative-writer-lock-and-failed-staging-leave-no-partial-candidate")
        assert {n:H(base/n) for n in before}==before
        return {"checks":checks,"cli_processes":count,"negative_cli_controls":11,"injected_staging_failure_controls":1,"generic_candidate_sha256":H(out/"release.json"),"exact_D_evidence_parity":True,"base_unchanged":True,"actual_grants":0}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("base","pdf","d","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=run(a.base,a.pdf,a.d)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
