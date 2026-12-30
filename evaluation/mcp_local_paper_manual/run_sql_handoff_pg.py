"""Disposable native PostgreSQL test of the fixed fictional SQL preflight.

No existing DSN is accepted. All source artifacts and roles are fictional.
"""
import argparse
import asyncio
import importlib.util
import json
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

from app.evidence.approval_catalog import ApprovalCatalog
from app.evidence.excerpt_embeddings import provision_excerpt_store, vectors
from app.evidence.mcp_adapter import make_server
from app.evidence.operator_input import canonical, sha
from app.evidence.operator_runtime import events, operator_metadata, state, tombs
from app.evidence.service import EvidenceService
from app.evidence.sql_repository import SQLRepository, chunks, exports, grants, manifest_metadata, papers
from app.models import Base
from ecargo_evidence_local.service import EvidenceService as HostService
from mcp import Client
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL

from reviewed_host_stdio import PRINCIPAL, apply as host_apply, plan as host_plan
from sql_handoff_preflight import crosswalk
from test_sql_handoff_preflight import ALLOWED, BridgeTests, DEPLOYMENT

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("private_pg", ROOT / "evaluation/mcp_pgvector_smoke/run.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def run(args):
    tests = BridgeTests()
    tests.setUp()
    outcome = {"checks": [], "cli_calls":0, "sdk_calls":0, "model_calls":0,
               "fictional_only":True, "external_service":False}
    try:
        def check(name, condition):
            if not condition:
                raise AssertionError(name)
            outcome["checks"].append(name)

        catalog = ApprovalCatalog(tests.catalog, tests.artifacts, tests.catalog_sha,
                                  DEPLOYMENT, ALLOWED)
        matched = crosswalk(tests.repo, catalog, DEPLOYMENT, tests.request,
                            tests.request_sha, "one", ALLOWED, tests.ids)
        check("crosswalk-matches-but-distinct-identities",
              len(matched["pairs"]) == 2 and all(not x["identity_equivalent"] for x in matched["pairs"]))
        by_host = {x["host_evidence_id"]: x for x in matched["pairs"]}

        with fixture.private_cluster(args.pg_bin, args.scratch) as admin:
            suffix = DEPLOYMENT.replace("-", "")[:12]
            op, reader = "mcp_op_"+suffix, "mcp_read_"+suffix
            database = "mcp_candidate_"+DEPLOYMENT.replace("-", "")
            op_pw, reader_pw = secrets.token_hex(32), secrets.token_hex(32)
            with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                conn.exec_driver_sql(f"CREATE ROLE {op} LOGIN PASSWORD '{op_pw}'")
                conn.exec_driver_sql(f"CREATE ROLE {reader} LOGIN PASSWORD '{reader_pw}'")
                conn.exec_driver_sql(f"CREATE DATABASE {database} OWNER {op}")
                conn.exec_driver_sql(f"ALTER ROLE {reader} SET default_transaction_read_only=on")

            def engine(username, password):
                return create_engine(URL.create("postgresql+psycopg", username=username,
                    password=password, host="127.0.0.1", port=admin.url.port,
                    database=database), hide_parameters=True)

            bootstrap = engine(admin.url.username, admin.url.password)
            owner = engine(op, op_pw)
            client_engine = engine(reader, reader_pw)
            try:
                with bootstrap.begin() as conn:
                    conn.exec_driver_sql("CREATE EXTENSION vector")
                    conn.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                    conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {reader}")
                    conn.exec_driver_sql(f"REVOKE ALL ON DATABASE {database} FROM PUBLIC")
                    conn.exec_driver_sql(f"GRANT CONNECT ON DATABASE {database} TO {reader}")
                    outcome["postgres_version"] = conn.scalar(text("SHOW server_version"))
                    outcome["pgvector_version"] = conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
                Base.metadata.create_all(owner)
                manifest_metadata.create_all(owner)
                provision_excerpt_store(owner)
                operator_metadata.create_all(owner)
                with owner.begin() as conn:
                    conn.execute(state.insert().values(singleton=1, deployment=DEPLOYMENT,
                        policy_sha=tests.policy(), generation=0))
                    conn.exec_driver_sql(f"GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,mcp_excerpt_vectors TO {reader}")
                target = tests.root / "target.json"
                target.write_bytes(canonical({"format":2,"deployment":DEPLOYMENT,
                  "host":"127.0.0.1","port":admin.url.port,"database":database,
                  "operator":op,"reader":reader,"allowed_principals":sorted(ALLOWED),
                  "review_catalog_sha":tests.catalog_sha}))
                target.chmod(0o600)

                def counts():
                    with owner.connect() as conn:
                        return [len(conn.execute(select(t)).all()) for t in
                                (papers,chunks,exports,grants,vectors,events,tombs)]+[conn.scalar(select(state.c.generation))]

                def cli(mode, req, plan_file, approved=None, success=True):
                    cmd = [sys.executable,"-B","-m","app.evidence.operator_cli",mode,
                           "--target",str(target),"--manifest",str(req),"--plan",str(plan_file),
                           "--review-catalog",str(tests.catalog),"--review-catalog-sha",tests.catalog_sha,
                           "--pdf-dir",str(tests.artifacts)]
                    if approved is not None:
                        cmd += ["--plan-sha",approved]
                    outcome["cli_calls"] += 1
                    p = subprocess.run(cmd, cwd=ROOT, env={**os.environ,"MCP_OPERATOR_PASSWORD":op_pw},
                                       capture_output=True, text=True, timeout=45)
                    if (p.returncode==0)!=success:
                        raise AssertionError("Unexpected operator CLI result: "+mode+" "+str(p.returncode))
                    return json.loads(p.stdout if success else p.stderr)

                before = counts()
                check("empty-scoped-sql-state", before==[0]*8)
                plan_file = tests.root/"add.plan.json"
                plan_sha = cli("dry-run",tests.request,plan_file)["plan_sha"]
                check("dry-run-nonmutating",counts()==before)
                cli("apply",tests.request,plan_file,"f"*64,success=False)
                check("wrong-plan-digest-nonmutating",counts()==before)
                cli("apply",tests.request,plan_file,plan_sha)
                check("two-explicit-releases-and-grants",counts()==[2,2,2,2,0,1,0,1])
                svc = EvidenceService(SQLRepository(client_engine),retrieval_mode="bm25")
                host_svc = HostService(tests.repo,retrieval_mode="bm25")

                async def tools():
                    async with Client(make_server(svc,lambda:"one"),cache=None,
                                      read_timeout_seconds=15) as reader_one, Client(
                                      make_server(svc,lambda:"two"),cache=None,
                                      read_timeout_seconds=15) as other:
                        async def call(client, name, values, error=False):
                            outcome["sdk_calls"] += 1
                            result=await client.call_tool(name,values)
                            assert result.is_error==error
                            return result.structured_content
                        for query in ("copper clips","silver tabs"):
                            old_result=host_svc.search(PRINCIPAL,query)["results"][0]
                            old_doc=host_svc.fetch(PRINCIPAL,old_result["id"])
                            pair=by_host[old_result["id"]]
                            found=await call(reader_one,"search",{"query":query})
                            check("sql-search-"+query,found["results"][0]["id"]==pair["sql_evidence_id"])
                            doc=await call(reader_one,"fetch",{"id":pair["sql_evidence_id"]})
                            check("sql-exact-text-locator-"+query,
                                  doc["text"]==old_doc["text"] and
                                  sha(doc["text"].encode())==pair["text_sha256"] and
                                  doc["metadata"]["pdf_page"]==old_doc["metadata"]["pdf_page"]==1 and
                                  doc["metadata"]["locator"]==old_doc["metadata"]["locator"] and
                                  doc["metadata"]["edition"]==pair["sql_text_artifact_sha256"])
                            check("sql-other-principal-no-match-"+query,
                                  (await call(other,"search",{"query":query}))=={"results":[]})
                            await call(other,"fetch",{"id":pair["sql_evidence_id"]},True)
                            await call(reader_one,"fetch",{"id":old_result["id"]},True)
                        check("sql-unknown-no-match",
                              (await call(reader_one,"search",{"query":"quartz absence"}))=={"results":[]})
                        await call(reader_one,"fetch",{"id":"ev1_"+"f"*64},True)
                        old_id=tests.ids[0]
                        sql_id=by_host[old_id]["sql_evidence_id"]
                        _, approved, _=host_plan(tests.repo,"withdraw",[old_id],False)
                        host_apply(tests.repo,"withdraw",[old_id],False,approved)
                        check("host-withdrawal-denies-host-fetch",not host_svc.search(PRINCIPAL,"copper clips")["results"])
                        try:
                            fresh=ApprovalCatalog(tests.catalog,tests.artifacts,tests.catalog_sha,DEPLOYMENT,ALLOWED)
                            crosswalk(tests.repo,fresh,DEPLOYMENT,tests.request,tests.request_sha,"one",ALLOWED,tests.ids)
                        except ValueError:
                            check("withdrawn-source-denies-future-preflight",True)
                        else:
                            raise AssertionError("Withdrawn source accepted")
                        check("independent-sql-grant-still-active",
                              bool((await call(reader_one,"search",{"query":"copper clips"}))["results"]))
                        revoke=tests.root/"revoke.json"
                        revoke.write_bytes(canonical({"format":1,"operation":str(uuid.uuid4()),
                            "expected_generation":1,"policy_sha":tests.policy(),"add":[],
                            "revoke":[{"principal":"one","item_id":sql_id}],"retire":[],"replace":[]}))
                        revoke_plan=tests.root/"revoke.plan.json"
                        prev=counts()
                        approved=cli("dry-run",revoke,revoke_plan)["plan_sha"]
                        check("revoke-plan-nonmutating",counts()==prev)
                        cli("apply",revoke,revoke_plan,approved)
                        check("revoked-on-next-sql-call",
                              (await call(reader_one,"search",{"query":"copper clips"}))=={"results":[]})
                        await call(reader_one,"fetch",{"id":sql_id},True)
                        check("separate-sql-source-remains-readable",
                              bool((await call(reader_one,"search",{"query":"silver tabs"}))["results"]))
                        check("revoke-changes-only-one-grant",counts()==[2,2,2,1,0,2,1,2])
                asyncio.run(tools())
                outcome["final_table_counts"]=counts()
            finally:
                client_engine.dispose()
                owner.dispose()
                bootstrap.dispose()
        outcome["cluster_stopped"]=True
        outcome["status"]="passed"
        return outcome
    finally:
        tests.doCleanups()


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
