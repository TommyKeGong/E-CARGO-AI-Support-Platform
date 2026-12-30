"""Actual disposable 20+6 independently scoped SQL target audit."""
import argparse
import asyncio
import json
import os
import secrets
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from app.evidence.approval_catalog import ApprovalCatalog, CC0
from app.evidence.approval_input import ReviewedLoader
from app.evidence.excerpt_embeddings import provision_excerpt_store, vectors
from app.evidence.mcp_adapter import make_server
from app.evidence.operator_input import WIDE_REVIEW_PROFILE, WIDE_REVIEW_SOURCE_LIMIT, canonical, parse_request, sha
from app.evidence.operator_runtime import events, operator_metadata, state, tombs
from app.evidence.service import EvidenceService
from app.evidence.sql_repository import SQLRepository, chunks, exports, grants, manifest_metadata, papers
from app.models import Base
from mcp import Client
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL

from catalog_batch_check import inspect_batch_set
from run_sql_handoff_pg import fixture

ROOT = Path(__file__).resolve().parents[2]
ALLOWED = frozenset({"one", "two"})


def write(path, obj):
    path.write_bytes(canonical(obj))
    path.chmod(0o600)
    return sha(path.read_bytes())


def source(i, artifacts):
    label=f"{i:02d}"
    name="synthetic-batch-"+label
    body=f"Fictional source {label} contains tokenword{label}."
    artifact=name+".txt"
    (artifacts/artifact).write_bytes(body.encode())
    base="http://127.0.0.1/synthetic/reviewed-"+name
    recipients=["one","two"] if i in (19,25) else ["one"]
    return {
        "approval_id":"review-"+label,"source_type":"synthetic-text",
        "source_identity":name,"doi":None,"title":"Fictional batch source "+label,
        "authors":"Fictional reviewer","year":2026,"publisher":base,"citation_base":base,
        "license_url":CC0,"rights_basis":"operator-authored-synthetic-CC0",
        "license_evidence":"operator-authored-fixture","artifact":artifact,
        "artifact_sha":sha(body.encode()),"page_count":1,"normalization":"utf8-exact-v1",
        "external_transfer":True,"recipients":recipients,"excerpts":[{
            "excerpt_id":"span-"+label,"page":1,"start":0,"end":len(body),
            "text_sha":sha(body.encode()),"external_transfer":True,"recipients":recipients,
            "scope":"reviewed-synthetic-prose"}]}


def catalog_doc(deployment,sources,catalog_id=None,revision=1):
    return {"format":1,"catalog_id":catalog_id or str(uuid.uuid4()),"revision":revision,
            "deployment":deployment,"reviewed_at":"2026-12-30T08:00:00Z",
            "reviewer":"fictional-batch-operator","purpose":"reviewed-excerpt-external-transfer",
            "sources":sources}


class Target:
    def __init__(self, admin, root, tag, doc, artifact_dir, receipt, *, wide=False):
        self.root, self.tag, self.artifacts, self.outcome = root,tag,artifact_dir,receipt
        self.deployment=doc["deployment"]
        self.wide=wide
        self.catalog=root/(tag+".catalog.json")
        self.catsha=write(self.catalog,doc)
        self.policy=sha(canonical(["operator-policy-v3",sorted(ALLOWED),self.catsha,
                                   WIDE_REVIEW_PROFILE,WIDE_REVIEW_SOURCE_LIMIT]
                                  if wide else ["operator-policy-v2",sorted(ALLOWED),self.catsha]))
        self.doc=doc
        suffix=self.deployment.replace("-","")[:12]
        self.op,self.reader="mcp_op_"+suffix,"mcp_read_"+suffix
        self.database="mcp_candidate_"+self.deployment.replace("-","")
        self.op_pw,self.reader_pw=secrets.token_hex(32),secrets.token_hex(32)
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"CREATE ROLE {self.op} LOGIN PASSWORD '{self.op_pw}'")
            conn.exec_driver_sql(f"CREATE ROLE {self.reader} LOGIN PASSWORD '{self.reader_pw}'")
            conn.exec_driver_sql(f"CREATE DATABASE {self.database} OWNER {self.op}")
            conn.exec_driver_sql(f"ALTER ROLE {self.reader} SET default_transaction_read_only=on")
        def engine(username,password):
            return create_engine(URL.create("postgresql+psycopg",username=username,password=password,
                host="127.0.0.1",port=admin.url.port,database=self.database),hide_parameters=True)
        bootstrap=engine(admin.url.username,admin.url.password)
        self.owner=engine(self.op,self.op_pw)
        self.client_engine=engine(self.reader,self.reader_pw)
        try:
            with bootstrap.begin() as conn:
                conn.exec_driver_sql("CREATE EXTENSION vector")
                conn.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {self.reader}")
                conn.exec_driver_sql(f"REVOKE ALL ON DATABASE {self.database} FROM PUBLIC")
                conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE {self.database} TO {self.reader}")
                receipt["postgres_version"]=conn.scalar(text("SHOW server_version"))
                receipt["pgvector_version"]=conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
        finally:
            bootstrap.dispose()
        Base.metadata.create_all(self.owner)
        manifest_metadata.create_all(self.owner)
        provision_excerpt_store(self.owner)
        operator_metadata.create_all(self.owner)
        with self.owner.begin() as conn:
            conn.execute(state.insert().values(singleton=1,deployment=self.deployment,
                                               policy_sha=self.policy,generation=0))
            conn.exec_driver_sql(f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {self.reader}")
        self.target_doc={"format":2,"deployment":self.deployment,"host":"127.0.0.1",
                         "port":admin.url.port,"database":self.database,"operator":self.op,
                         "reader":self.reader,"allowed_principals":sorted(ALLOWED),
                         "review_catalog_sha":self.catsha}
        if wide:
            self.target_doc.update(format=3,review_profile=WIDE_REVIEW_PROFILE)
        self.target=root/(tag+".target.json")
        write(self.target,self.target_doc)
        self.add=root/(tag+".add.json")
        request=self.request(0,add=[{"kind":"reviewed","catalog_sha":self.catsha,
          "approval_id":s["approval_id"],"excerpt_id":s["excerpts"][0]["excerpt_id"],
          "edition":s["artifact_sha"],"excerpt_sha":s["excerpts"][0]["text_sha"],
          "principals":s["recipients"]} for s in doc["sources"]])
        write(self.add,request)
        parsed=parse_request(request,ALLOWED,reviewed_loader=ReviewedLoader(self.fresh_catalog()))
        self.ids={r.evidence.source[-2:]:r.evidence.id for r in parsed.edits}
        self.expected={r.evidence.id:r.evidence for r in parsed.edits}
        self.svc=EvidenceService(SQLRepository(self.client_engine),retrieval_mode="bm25")

    def fresh_catalog(self):
        return ApprovalCatalog(self.catalog,self.artifacts,self.catsha,self.deployment,ALLOWED,
                               review_profile=WIDE_REVIEW_PROFILE if self.wide else None)

    def request(self,generation,add=(),revoke=(),retire=()):
        return {"format":1,"operation":str(uuid.uuid4()),"expected_generation":generation,
                "policy_sha":self.policy,"add":list(add),"revoke":list(revoke),
                "retire":list(retire),"replace":[]}

    def counts(self):
        with self.owner.connect() as conn:
            return [len(conn.execute(select(t)).all()) for t in
                    (papers,chunks,exports,grants,vectors,events,tombs)]+[conn.scalar(select(state.c.generation))]

    def run_cli(self,module,args,success):
        self.outcome["cli_calls"]+=1
        p=subprocess.run([sys.executable,"-B","-m",module,*map(str,args)],cwd=ROOT,
            env={**os.environ,"MCP_OPERATOR_PASSWORD":self.op_pw},capture_output=True,text=True,timeout=45)
        if (p.returncode==0)!=success:
            raise AssertionError((module,args[0],p.returncode))
        return json.loads(p.stdout if success else p.stderr)

    def cli(self,mode,request,plan,approved=None,success=True,*,candidate_flag=None,target_path=None):
        args=[mode,"--target",target_path or self.target,"--manifest",request,"--plan",plan,
              "--review-catalog",self.catalog,"--review-catalog-sha",self.catsha,"--pdf-dir",self.artifacts]
        if approved is not None: args+=["--plan-sha",approved]
        if self.wide if candidate_flag is None else candidate_flag:
            args+=["--candidate-reviewed-32"]
        return self.run_cli("app.evidence.operator_cli",args,success)

    def rotate(self,mode,new_target,new_catalog,new_sha,request,plan,approved=None,success=True):
        args=[mode,"--target",self.target,"--new-target",new_target,
              "--old-catalog",self.catalog,"--new-catalog",new_catalog,
              "--old-source-dir",self.artifacts,"--new-source-dir",self.artifacts,
              "--approved-catalog-sha",new_sha,"--manifest",request,"--plan",plan]
        if approved is not None: args+=["--plan-sha",approved]
        if self.wide:
            args+=["--candidate-reviewed-32"]
        return self.run_cli("app.evidence.approval_rotation_cli",args,success)

    def close(self):
        self.client_engine.dispose()
        self.owner.dispose()


def run(args):
    result={"status":"running","checks":[],"cli_calls":0,"sdk_calls":0,"model_calls":0,
            "fictional_only":True,"unified_search_tested":False}
    def check(name,yes):
        if not yes: raise AssertionError(name)
        result["checks"].append(name)
    def rejected(action):
        try: action()
        except ValueError: return True
        return False
    with tempfile.TemporaryDirectory(prefix="catalog-batch-",dir=args.scratch) as directory, fixture.private_cluster(args.pg_bin,args.scratch) as admin:
        root=Path(directory)
        artifacts=root/"artifacts"
        artifacts.mkdir()
        sources=[source(i,artifacts) for i in range(26)]
        dep_a,dep_b=str(uuid.uuid4()),str(uuid.uuid4())
        doc_a,doc_b=catalog_doc(dep_a,sources[:20]),catalog_doc(dep_b,sources[20:])
        full=root/"full.json"
        h=write(full,catalog_doc(dep_a,sources))
        check("single-26-source-catalog-refused",rejected(lambda:ApprovalCatalog(full,artifacts,h,dep_a,ALLOWED)))
        a=Target(admin,root,"a",doc_a,artifacts,result)
        b=Target(admin,root,"b",doc_b,artifacts,result)
        try:
            combined=inspect_batch_set([(dep_a,a.fresh_catalog()),(dep_b,b.fresh_catalog())])
            check("two-reviewed-batches-distinct",combined["total_sources"]==26 and
                  combined["unified_search_supported"] is False and not combined["release_authority"])
            duplicate=root/"duplicate.json"
            duplicate_doc=catalog_doc(dep_b,[sources[0]])
            digest=write(duplicate,duplicate_doc)
            dup=ApprovalCatalog(duplicate,artifacts,digest,dep_b,ALLOWED)
            check("cross-batch-duplicate-source-denied",rejected(lambda:inspect_batch_set(
                   [(dep_a,a.fresh_catalog()),(dep_b,dup)])))
            # Same canonical source but changed artifact version in separate catalog; no
            # assumption that independently named catalogs can alias different editions.
            conflict=dict(sources[20])
            conflict.update({k:sources[0][k] for k in ("source_identity","publisher","citation_base")})
            digest=write(duplicate,catalog_doc(dep_b,[conflict]))
            dup=ApprovalCatalog(duplicate,artifacts,digest,dep_b,ALLOWED)
            check("cross-batch-conflicting-edition-denied",rejected(lambda:inspect_batch_set(
                   [(dep_a,a.fresh_catalog()),(dep_b,dup)])))
            artifact_dup=dict(sources[20])
            artifact_dup["artifact"]=sources[0]["artifact"]
            artifact_dup["artifact_sha"]=sources[0]["artifact_sha"]
            artifact_dup["excerpts"]=sources[0]["excerpts"]
            digest=write(duplicate,catalog_doc(dep_b,[artifact_dup]))
            dup=ApprovalCatalog(duplicate,artifacts,digest,dep_b,ALLOWED)
            check("cross-batch-same-artifact-denied",rejected(lambda:inspect_batch_set(
                   [(dep_a,a.fresh_catalog()),(dep_b,dup)])))

            check("both-targets-empty",a.counts()==b.counts()==[0]*8)
            p_a=root/"a.plan.json"
            init_a=a.cli("dry-run",a.add,p_a)["plan_sha"]
            check("a-dry-run-no-grants",a.counts()==[0]*8)
            a.cli("apply",a.add,p_a,init_a)
            expected_a=[20,20,20,21,0,1,0,1]
            check("a-explicit-20-source-release",a.counts()==expected_a)
            # Replaying historical approval can never create another grant.
            replay=a.cli("apply",a.add,p_a,init_a)
            check("a-replay-idempotent",replay["status"]=="historical_noop" and a.counts()==expected_a)

            rotation_catalog=root/"a-next-catalog.json"
            rotation_sha=write(rotation_catalog,catalog_doc(dep_a,sources[20:],doc_a["catalog_id"],2))
            new_target=root/"a-next-target.json"
            write(new_target,{**a.target_doc,"review_catalog_sha":rotation_sha})
            rotation_request=root/"a-rotation.json"
            rotation_plan=root/"a-rotation.plan.json"
            rot={"format":1,"operation":str(uuid.uuid4()),"expected_generation":1,
                 "old_catalog_sha":a.catsha,"new_catalog_sha":rotation_sha,"revoke":[],"retire":[]}
            write(rotation_request,rot)
            a.rotate("dry-run",new_target,rotation_catalog,rotation_sha,rotation_request,rotation_plan,success=False)
            check("disjoint-rotation-without-retirement-refused",
                  not rotation_plan.exists() and a.counts()==expected_a)
            rot["retire"]=list(a.ids.values())
            write(rotation_request,rot)
            approved_rotation=a.rotate("dry-run",new_target,rotation_catalog,rotation_sha,rotation_request,rotation_plan)["plan_sha"]
            recorded_rotation=json.loads(rotation_plan.read_bytes())
            check("rotation-plan-computed-retire-exact-20",
                  set(recorded_rotation["diff"]["retire"])==set(a.ids.values()))
            check("explicit-retire-20-plan-not-applied",a.counts()==expected_a)
            a.rotate("apply",new_target,rotation_catalog,rotation_sha,rotation_request,rotation_plan,"f"*64,success=False)
            check("wrong-rotation-plan-preserves-a",a.counts()==expected_a)
            result["rotation_required_retire_count"]=len(recorded_rotation["diff"]["retire"])

            p_b=root/"b.plan.json"
            init_b=b.cli("dry-run",b.add,p_b)["plan_sha"]
            check("b-dry-run-independent-empty",b.counts()==[0]*8 and a.counts()==expected_a)
            unexpected=artifacts/sources[20]["artifact"]
            original=unexpected.read_bytes()
            unexpected.write_bytes(b"Changed fictional artifact")
            b.cli("apply",b.add,p_b,init_b,success=False)
            check("changed-b-source-refused-a-unchanged",a.counts()==expected_a and b.counts()==[0]*8)
            unexpected.write_bytes(original)
            b.cli("apply",b.add,p_b,init_b)
            expected_b=[6,6,6,7,0,1,0,1]
            check("b-explicit-6-source-release-a-unchanged",b.counts()==expected_b and a.counts()==expected_a)
            replay=b.cli("apply",b.add,p_b,init_b)
            check("b-replay-idempotent",replay["status"]=="historical_noop" and b.counts()==expected_b)

            async def scope():
                async with Client(make_server(a.svc,lambda:"one"),cache=None,read_timeout_seconds=15) as a1, Client(
                    make_server(b.svc,lambda:"one"),cache=None,read_timeout_seconds=15) as b1, Client(
                    make_server(a.svc,lambda:"two"),cache=None,read_timeout_seconds=15) as a2, Client(
                    make_server(b.svc,lambda:"two"),cache=None,read_timeout_seconds=15) as b2:
                    async def call(client,method,values,error=False):
                        result["sdk_calls"]+=1
                        response=await client.call_tool(method,values)
                        assert response.is_error==error
                        return response.structured_content
                    for target,one,two,other,indices in [(a,a1,a2,b1,range(20)),(b,b1,b2,a1,range(20,26))]:
                        for i in indices:
                            label=f"{i:02d}"
                            eid=target.ids[label]
                            q="tokenword"+label
                            search=await call(one,"search",{"query":q})
                            doc=await call(one,"fetch",{"id":eid})
                            assert [x["id"] for x in search["results"]]==[eid]
                            assert doc["text"]==target.expected[eid].text
                            assert doc["metadata"]["edition"]==target.expected[eid].edition
                            assert doc["metadata"]["locator"]==target.expected[eid].locator
                            assert (await call(other,"search",{"query":q}))=={"results":[]}
                            available=await call(two,"search",{"query":q})
                            assert bool(available["results"])==(i in (19,25))
                            if i in (19,25):
                                assert (await call(two,"fetch",{"id":eid}))["text"]==doc["text"]
                            else:
                                await call(two,"fetch",{"id":eid},True)
                    check("all-26-exact-two-independent-services-recipient-and-target-parity",True)
                    await call(a1,"fetch",{"id":b.ids["20"]},True)
                    await call(b1,"fetch",{"id":a.ids["00"]},True)
                    await call(b1,"fetch",{"id":"ev1_"+"f"*64},True)
                    check("cross-target-and-unknown-id-denied",True)
                    revoke=root/"b.revoke.json"
                    write(revoke,b.request(1,revoke=[{"principal":"one","item_id":b.ids["20"]}]))
                    rev_plan=root/"b.revoke.plan.json"
                    approved=b.cli("dry-run",revoke,rev_plan)["plan_sha"]
                    check("selective-revoke-dry-run-no-mutation",b.counts()==expected_b and a.counts()==expected_a)
                    b.cli("apply",revoke,rev_plan,approved)
                    check("b-revoked-next-call",(await call(b1,"search",{"query":"tokenword20"}))=={"results":[]})
                    await call(b1,"fetch",{"id":b.ids["20"]},True)
                    check("other-b-and-a-sources-remain",
                          bool((await call(b1,"search",{"query":"tokenword25"}))["results"]) and
                          bool((await call(b2,"search",{"query":"tokenword25"}))["results"]) and
                          bool((await call(a1,"search",{"query":"tokenword00"}))["results"]) and
                          bool((await call(a2,"search",{"query":"tokenword19"}))["results"]))
                    check("only-selected-b-grant-revoked",a.counts()==expected_a and
                          b.counts()==[6,6,6,6,0,2,1,2])
            asyncio.run(scope())
            result["final_counts_a"]=a.counts()
            result["final_counts_b"]=b.counts()
            result["total_sources"]=26
            result["independent_targets"]=2
        finally:
            b.close()
            a.close()
    result["cluster_stopped"]=True
    result["status"]="passed"
    return result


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
