"""Explicit candidate profile: one independent 26-source SQL target."""
import argparse
import asyncio
from copy import deepcopy
import json
import resource
import tempfile
import time
import uuid
from pathlib import Path

from app.evidence.approval_catalog import ApprovalCatalog
from app.evidence.mcp_adapter import make_server
from app.evidence.operator_input import WIDE_REVIEW_PROFILE, WIDE_REVIEW_SOURCE_LIMIT, canonical, sha
from app.evidence.operator_runtime import state, target_from_file
from mcp import Client
from sqlalchemy import select

from run_catalog_batch_pg import ALLOWED, Target, catalog_doc, fixture, source, write


def wide_doc(deployment, sources, catalog_id=None, revision=1):
    return {**catalog_doc(deployment,sources,catalog_id,revision),
            "format":2,"review_profile":WIDE_REVIEW_PROFILE}


def run(args):
    out={"checks":[],"cli_calls":0,"sdk_calls":0,"model_calls":0,
         "fictional_only":True,"profile":WIDE_REVIEW_PROFILE,"source_limit":32,
         "default_source_limit":20,"cli_stage_elapsed_ms":{}}
    def check(label,yes):
        if not yes: raise AssertionError(label)
        out["checks"].append(label)
    def rejected(action):
        try: action()
        except ValueError: return True
        return False

    with tempfile.TemporaryDirectory(prefix="wide-catalog-",dir=args.scratch) as d, fixture.private_cluster(args.pg_bin,args.scratch) as admin:
        root=Path(d)
        artifacts=root/"artifacts"
        artifacts.mkdir()
        sources=[source(i,artifacts) for i in range(33)]
        deployment=str(uuid.uuid4())
        probe=root/"probe.json"
        def parse(doc,profile=None):
            digest=write(probe,doc)
            return ApprovalCatalog(probe,artifacts,digest,deployment,ALLOWED,review_profile=profile)
        check("default-20-accepts",len(parse(catalog_doc(deployment,sources[:20])).entries)==20)
        for n in (21,26):
            check("default-refuses-"+str(n),rejected(lambda:parse(catalog_doc(deployment,sources[:n]))))
        check("candidate-32-accepts",len(parse(wide_doc(deployment,sources[:32]),WIDE_REVIEW_PROFILE).entries)==32)
        check("candidate-33-refuses",rejected(lambda:parse(wide_doc(deployment,sources),WIDE_REVIEW_PROFILE)))
        check("candidate-catalog-without-opt-in-refused",rejected(lambda:parse(wide_doc(deployment,sources[:26]))))
        check("legacy-catalog-under-candidate-profile-refused",rejected(
            lambda:parse(catalog_doc(deployment,sources[:20]),WIDE_REVIEW_PROFILE)))
        check("arbitrary-profile-refused",rejected(lambda:parse(wide_doc(deployment,sources[:26]),"32-arbitrary")))
        doc=wide_doc(deployment,sources[:26])
        target=Target(admin,root,"wide",doc,artifacts,out,wide=True)
        out["catalog_bytes"]=target.catalog.stat().st_size
        out["fixture_artifact_bytes"]=sum((artifacts/s["artifact"]).stat().st_size for s in doc["sources"])
        try:
            expected0=[0]*8
            expected20=[20,20,20,21,0,1,0,1]
            expected26=[26,26,26,28,0,2,0,2]
            check("candidate-empty-target",target.counts()==expected0)
            check("candidate-target-default-parser-refused",rejected(lambda:target_from_file(target.target)))
            parsed_target=target_from_file(target.target,candidate_reviewed_32=True)
            check("candidate-policy-domain-separated",parsed_target.policy_sha==target.policy and
                  parsed_target.policy_sha!=sha(canonical(["operator-policy-v2",sorted(ALLOWED),target.catsha])))
            fake_legacy=root/"fake-legacy.target.json"
            legacy=dict(target.target_doc)
            legacy["format"]=2
            legacy.pop("review_profile")
            write(fake_legacy,legacy)
            add_all=json.loads(target.add.read_bytes())["add"]
            add20=root/"add20.json"
            write(add20,target.request(0,add=add_all[:20]))
            p20=root/"add20.plan.json"
            target.cli("dry-run",add20,p20,success=False,candidate_flag=False)
            check("missing-cli-opt-in-no-write",not p20.exists() and target.counts()==expected0)
            target.cli("dry-run",add20,p20,success=False,candidate_flag=False,target_path=fake_legacy)
            check("legacy-marker-policy-mismatch-no-write",not p20.exists() and target.counts()==expected0)
            target.cli("dry-run",add20,p20,success=False,candidate_flag=True,target_path=fake_legacy)
            check("legacy-target-explicit-flag-refused-no-write",not p20.exists() and target.counts()==expected0)
            def timed(label,action):
                start=time.perf_counter()
                result=action()
                out["cli_stage_elapsed_ms"][label]=(time.perf_counter()-start)*1000
                return result
            approval20=timed("dry20",lambda:target.cli("dry-run",add20,p20))["plan_sha"]
            raw20=json.loads(p20.read_bytes())
            check("plan-binds-exact-profile-cap-and-policy",raw20["review_profile"]==WIDE_REVIEW_PROFILE and
                  raw20["source_limit"]==32 and raw20["policy_sha"]==target.policy and target.counts()==expected0)
            tampered=root/"tampered-plan.json"
            bad={**raw20,"source_limit":20}
            write(tampered,bad)
            target.cli("apply",add20,tampered,sha(canonical(bad)),success=False)
            check("tampered-cap-self-digest-refused-no-write",target.counts()==expected0)
            timed("apply20",lambda:target.cli("apply",add20,p20,approval20))
            check("first-20-only-explicit-rights",target.counts()==expected20 and
                  not target.svc.search("one","tokenword25")["results"])
            add6=root/"add6.json"
            write(add6,target.request(1,add=add_all[20:]))
            p6=root/"add6.plan.json"
            approval6=timed("dry6",lambda:target.cli("dry-run",add6,p6))["plan_sha"]
            check("second-dry-run-preserves-first-20",target.counts()==expected20)
            parallel_request=root/"parallel6.json"
            parallel_plan=root/"parallel6.plan.json"
            write(parallel_request,target.request(1,add=add_all[20:]))
            stale_approval=target.cli("dry-run",parallel_request,parallel_plan)["plan_sha"]
            check("independent-parallel-dry-run-no-write",target.counts()==expected20)
            bad6=artifacts/sources[20]["artifact"]
            original=bad6.read_bytes()
            bad6.write_bytes(b"changed fictional text")
            target.cli("apply",add6,p6,approval6,success=False)
            check("changed-artifact-no-write",target.counts()==expected20)
            bad6.write_bytes(original)
            target.cli("apply",add6,p6,approval20,success=False)
            check("wrong-batch-plan-no-write",target.counts()==expected20)
            timed("apply6",lambda:target.cli("apply",add6,p6,approval6))
            check("one-target-cumulative-26-explicit-releases",target.counts()==expected26)
            target.cli("apply",parallel_request,parallel_plan,stale_approval,success=False)
            check("unapplied-stale-generation-plan-no-write",target.counts()==expected26)
            replay=target.cli("apply",add6,p6,approval6)
            check("historical-replay-no-implicit-right",replay["status"]=="historical_noop" and target.counts()==expected26)

            async def exercise():
                async with Client(make_server(target.svc,lambda:"one"),cache=None,read_timeout_seconds=15) as one, Client(
                    make_server(target.svc,lambda:"two"),cache=None,read_timeout_seconds=15) as two:
                    async def call(client,method,values,error=False):
                        out["sdk_calls"]+=1
                        response=await client.call_tool(method,values)
                        assert response.is_error==error
                        return response.structured_content
                    for i in range(26):
                        label=f"{i:02d}"
                        eid=target.ids[label]
                        q="tokenword"+label
                        result=await call(one,"search",{"query":q})
                        fetched=await call(one,"fetch",{"id":eid})
                        expected=target.expected[eid]
                        assert [r["id"] for r in result["results"]]==[eid]
                        assert fetched["text"]==expected.text and fetched["metadata"]["edition"]==expected.edition
                        assert fetched["metadata"]["locator"]==expected.locator
                        result2=await call(two,"search",{"query":q})
                        assert bool(result2["results"])==(i in (19,25))
                        if i in (19,25):
                            assert (await call(two,"fetch",{"id":eid}))["text"]==expected.text
                        else:
                            await call(two,"fetch",{"id":eid},True)
                    check("all-26-source-identities-in-one-scope",True)
                    check("unknown-term-no-hit",(await call(one,"search",{"query":"unrelatedquartz"}))=={"results":[]})
                    await call(one,"fetch",{"id":"ev1_"+"f"*64},True)
                    revoke=root/"revoke.json"
                    write(revoke,target.request(2,revoke=[{"principal":"one","item_id":target.ids["20"]}]))
                    revoke_plan=root/"revoke.plan.json"
                    approve=timed("dry-revoke",lambda:target.cli("dry-run",revoke,revoke_plan))["plan_sha"]
                    check("revoke-dry-run-no-write",target.counts()==expected26)
                    timed("apply-revoke",lambda:target.cli("apply",revoke,revoke_plan,approve))
                    expected_rev=[26,26,26,27,0,3,1,3]
                    check("explicit-revoke-single-grant",target.counts()==expected_rev)
                    check("same-session-old-grant-denied",
                          (await call(one,"search",{"query":"tokenword20"}))=={"results":[]})
                    await call(one,"fetch",{"id":target.ids["20"]},True)
                    # Narrow two to one on source19, preserve exact 26 source
                    # metadata and never restore source20's already revoked grant.
                    revised=deepcopy(sources[:26])
                    revised[19]["recipients"]=["one"]
                    revised[19]["excerpts"][0]["recipients"]=["one"]
                    new_doc=wide_doc(deployment,revised,doc["catalog_id"],2)
                    new_catalog=root/"next.catalog.json"
                    new_sha=write(new_catalog,new_doc)
                    new_target=root/"next.target.json"
                    write(new_target,{**target.target_doc,"review_catalog_sha":new_sha})
                    wrong_target=root/"downgrade.target.json"
                    wrong={**legacy,"review_catalog_sha":new_sha}
                    write(wrong_target,wrong)
                    rotation=root/"rotation.json"
                    rotation_plan=root/"rotation.plan.json"
                    rot={"format":1,"operation":str(uuid.uuid4()),"expected_generation":3,
                         "old_catalog_sha":target.catsha,"new_catalog_sha":new_sha,
                         "revoke":[{"principal":"two","item_id":target.ids["19"]}],"retire":[]}
                    write(rotation,rot)
                    target.rotate("dry-run",wrong_target,new_catalog,new_sha,rotation,rotation_plan,success=False)
                    check("cross-profile-rotation-refused-no-write",not rotation_plan.exists() and target.counts()==expected_rev)
                    auth=timed("dry-rotate",lambda:target.rotate("dry-run",new_target,new_catalog,new_sha,rotation,rotation_plan))["plan_sha"]
                    plan_raw=json.loads(rotation_plan.read_bytes())
                    check("rotation-plan-profile-cap-and-exact-retention",plan_raw["review_profile"]==WIDE_REVIEW_PROFILE and
                          plan_raw["source_limit"]==32 and not plan_raw["diff"]["retire"] and target.counts()==expected_rev)
                    timed("apply-rotate",lambda:target.rotate("apply",new_target,new_catalog,new_sha,rotation,rotation_plan,auth))
                    expected_final=[26,26,26,26,0,4,3,4]
                    check("same-profile-rotation-retains-sources-and-narrows-grants",target.counts()==expected_final)
                    # Old active target's marker must no longer match; no replay
                    # changes rights, even with previously valid plan.
                    target.cli("apply",add6,p6,approval6,success=False)
                    check("old-target-after-rotation-refused",target.counts()==expected_final)
                    check("recipient-narrowed-next-call",(await call(two,"search",{"query":"tokenword19"}))=={"results":[]})
                    await call(two,"fetch",{"id":target.ids["19"]},True)
                    check("previous-revoke-not-widened",(await call(one,"search",{"query":"tokenword20"}))=={"results":[]})
                    check("retained-other-grants-after-rotation",
                          bool((await call(one,"search",{"query":"tokenword19"}))["results"]) and
                          bool((await call(two,"search",{"query":"tokenword25"}))["results"]) and
                          bool((await call(one,"search",{"query":"tokenword00"}))["results"]))
                    with target.owner.connect() as conn:
                        current=conn.scalar(select(state.c.policy_sha))
                    check("new-marker-exact-profile-policy",current==sha(canonical(
                        ["operator-policy-v3",sorted(ALLOWED),new_sha,WIDE_REVIEW_PROFILE,WIDE_REVIEW_SOURCE_LIMIT])))
                out["final_counts"]=target.counts()
            asyncio.run(exercise())
            out["ru_maxrss_parent_kib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            out["ru_maxrss_largest_child_kib"]=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        finally:
            target.close()
    out["cluster_stopped"]=True
    out["status"]="passed"
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin",required=True,type=Path)
    p.add_argument("--scratch",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    args.pg_bin=args.pg_bin.resolve(strict=True)
    args.scratch=args.scratch.resolve(strict=True)
    result=run(args)
    args.out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
