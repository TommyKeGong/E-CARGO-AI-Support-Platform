"""R1 family-clustered evidence scoring. No retrieval code or model calls."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

QRELS_SHA = "98663843a0e5c882b745cc20a482ccf59cbb2fa8d8117150befe2c97a7ba941e"
METADATA_SHA = "e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906"
FAMILIES_SHA = "23422f5438a6c7be1a5f0a7f1788764c4f3d901dd07cc0c351e268507533bb00"
QUERIES_SHA = "18495e9443efacc60c11cf0bdcd04cda3191fe1758d5fc5885f49f6675d80458"
CONTROLS_SHA = "8bbfd843da920c1aceb74f83a2a1f8a5516e128c24aa49c0b6da0993ebcc24a7"
METHODS = ("bm25","dense","hybrid")
CONDITIONS = ("baseline","candidate")
WRAPPERS = ("A","B")
TOP_K, PACK_K, PACK_CHAR = 5,3,2400


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def lines(p):
    return [json.loads(s) for s in Path(p).read_text(encoding="utf-8").splitlines()]


def covers(group, ids):
    return any(set(a) <= ids for a in group["alternatives"])


def row_marks(row, ref, *, valid):
    groups = ref["evidence_groups"]
    top, pack = set(row["top5"]), set(row["pack"])
    marks=[]
    for g in groups:
        avail=bool(g["alternatives"])
        t=valid and covers(g, top)
        p=valid and covers(g, pack)
        marks.append({"name":g["name"],"available":avail,"top5":t,"pack":p,
            "attribution":"invalid_scope_or_operational" if not valid else
            "pool_gap" if not avail else "top5_miss" if not t else "packing_miss" if not p else "packed"})
    ready=[g for g in marks if g["available"]]
    return {**row,"valid_quality":valid,"groups":marks,
            "top5_complete":valid and bool(marks) and all(g["top5"] for g in marks),
            "pack_complete":valid and bool(marks) and all(g["pack"] for g in marks),
            "top5_available_complete":valid and bool(ready) and all(g["top5"] for g in ready),
            "pack_available_complete":valid and bool(ready) and all(g["pack"] for g in ready)}


def family_marks(ref, a, b):
    out={"family":ref["id"],"pool_status":ref["pool_status"],"source_status":ref["source_status"],
         "valid_both":a["valid_quality"] and b["valid_quality"],
         "wrappers":{"A":a,"B":b}}
    for k in ("top5","pack"):
        out[k+"_both_complete"]=a[k+"_complete"] and b[k+"_complete"]
        out[k+"_wrapper_complete_count"]=int(a[k+"_complete"])+int(b[k+"_complete"])
        out[k+"_both_available_complete"]=a[k+"_available_complete"] and b[k+"_available_complete"]
        out[k+"_wrapper_available_complete_count"]=int(a[k+"_available_complete"])+int(b[k+"_available_complete"])
        out[k+"_ordered_aliases_equal"]=out["valid_both"] and a[k]==b[k]
        out[k+"_group_effect_equal"]=out["valid_both"] and [g[k] for g in a["groups"]]==[g[k] for g in b["groups"]]
        out[k+"_complete_effect_equal"]=out["valid_both"] and a[k+"_complete"]==b[k+"_complete"]
    out["groups"]=[{"name":ga["name"],"available":ga["available"],
                    "top5_both":ga["top5"] and gb["top5"],"pack_both":ga["pack"] and gb["pack"],
                    "top5_count":int(ga["top5"])+int(gb["top5"]),
                    "pack_count":int(ga["pack"])+int(gb["pack"])}
                   for ga,gb in zip(a["groups"],b["groups"],strict=True)]
    for k in ("top5","pack"):
        out[k+"_wrapper_group_count"] = sum(g[k+"_count"] for g in out["groups"])
        out[k+"_both_group_count"] = sum(g[k+"_both"] for g in out["groups"])
    return out


def family_summary(rows):
    total=len(rows)
    valid=sum(r["valid_both"] for r in rows)
    groups=[g for r in rows for g in r["groups"]]
    available=[g for g in groups if g["available"]]
    result={"family_attempts":total,"both_wrappers_valid":valid,
            "invalid_families":[r["family"] for r in rows if not r["valid_both"]],
            "invalid_wrappers":[r["family"]+"-"+w for r in rows for w,x in r["wrappers"].items() if not x["valid_quality"]],
            "required_groups":len(groups),"pool_available_groups":len(available)}
    for k in ("top5","pack"):
        result[k]={
            # All-attempt denominator counts failures as non-success; valid-only is explicitly separate.
            "both_wrappers_complete":sum(r[k+"_both_complete"] for r in rows),
            "paired_family_mean_complete":sum(r[k+"_wrapper_complete_count"] for r in rows)/(2*total) if total else None,
            "complete_both_among_valid":sum(r[k+"_both_complete"] for r in rows if r["valid_both"]),
            "valid_family_denominator":valid,
            "both_wrappers_available_complete":sum(r[k+"_both_available_complete"] for r in rows),
            "paired_family_mean_available_complete":sum(r[k+"_wrapper_available_complete_count"] for r in rows)/(2*total) if total else None,
            "group_both_wrappers":sum(g[k+"_both"] for g in groups),
            "available_group_both_wrappers":sum(g[k+"_both"] for g in available),
            "paired_group_mean_count":sum(g[k+"_count"] for g in groups)/2,
            "available_paired_group_mean_count":sum(g[k+"_count"] for g in available)/2,
            "ordered_rank_stable_families":sum(r[k+"_ordered_aliases_equal"] for r in rows),
            "group_effect_stable_families":sum(r[k+"_group_effect_equal"] for r in rows),
            "complete_effect_stable_families":sum(r[k+"_complete_effect_equal"] for r in rows),
        }
    result["wrapper_attribution_descriptive"] = dict(Counter(g["attribution"] for r in rows for x in r["wrappers"].values() for g in x["groups"]))
    return result


def paired_delta(base, cand, metric):
    if [r["family"] for r in base] != [r["family"] for r in cand]:
        raise ValueError("Unaligned family comparisons")
    out={"attempted_families":len(base),"valid_paired_families":0,"improved":[],"regressed":[],"tied":[],"invalid_pairs":[]}
    for b,c in zip(base,cand,strict=True):
        if not (b["valid_both"] and c["valid_both"]):
            out["invalid_pairs"].append(b["family"])
            continue
        out["valid_paired_families"]+=1
        direction="improved" if c[metric]>b[metric] else "regressed" if c[metric]<b[metric] else "tied"
        out[direction].append({"family":b["family"],"baseline":b[metric],"candidate":c[metric]})
    out["counts"]={k:len(out[k]) for k in ("improved","regressed","tied","invalid_pairs")}
    return out


def score_normalized(rows, refs):
    """Normalized records have method/condition/qid/top5/pack/valid, plus scope fingerprint."""
    grid={}
    for row in rows:
        method, condition, qid=row["method"],row["condition"],row["qid"]
        family,wrapper=qid.rsplit("-",1)
        key=method,condition,qid
        if key in grid or family not in refs or wrapper not in WRAPPERS or method not in METHODS or condition not in CONDITIONS:
            raise ValueError("Duplicate or unexpected evaluation row")
        grid[key]=row
    expected=set(itertools.product(METHODS,CONDITIONS,[i+"-"+w for i in refs for w in WRAPPERS]))
    if grid.keys()!=expected: raise ValueError("Incomplete paired grid")
    output={}
    for method in METHODS:
        # An invalid row, unresolved scope mismatch or pool change invalidates both compared wrappers.
        for family in refs:
            for wrapper in WRAPPERS:
                qid=family+"-"+wrapper
                b,c=[grid[method,k,qid] for k in CONDITIONS]
                if b["scope_fingerprint"]!=c["scope_fingerprint"] or not b["scope_fingerprint"]:
                    b["valid"]=c["valid"]=False
                    b["invalid_reason"]=c["invalid_reason"]="paired_scope_mismatch"
        by={}
        for condition in CONDITIONS:
            by[condition]=[family_marks(refs[f],*[row_marks(grid[method,condition,f+"-"+w],refs[f],valid=grid[method,condition,f+"-"+w]["valid"]) for w in WRAPPERS]) for f in sorted(refs)]
        buckets={"all_source_answerable":list(refs),
                 "pool_complete":[f for f,q in refs.items() if q["pool_status"]=="complete"],
                 "pool_partial":[f for f,q in refs.items() if q["pool_status"]=="partial"],
                 "pool_unavailable":[f for f,q in refs.items() if q["pool_status"]=="not-supported-in-approved-pool"],
                 "pool_incomplete":[f for f,q in refs.items() if q["pool_status"]!="complete"]}
        summary={}
        for group,ids in buckets.items():
            subset={k:[r for r in by[k] if r["family"] in ids] for k in CONDITIONS}
            summary[group]={k:family_summary(subset[k]) for k in CONDITIONS}
            deltas={}
            for k in ("top5","pack"):
                for metric in (k+"_wrapper_complete_count",k+"_both_complete",k+"_wrapper_available_complete_count",k+"_wrapper_group_count",k+"_both_group_count",k+"_group_effect_equal",k+"_ordered_aliases_equal"):
                    deltas[metric]=paired_delta(subset["baseline"],subset["candidate"],metric)
            summary[group]["paired_deltas"]=deltas
        output[method]={"summaries":summary,"family_rows":by}
    return output


def selftest():
    def ref(id,status,groups):
        return {"id":id,"source_status":"complete","pool_status":status,"evidence_groups":[{"name":str(i),"alternatives":a} for i,a in enumerate(groups)]}
    refs={"S1":ref("S1","complete",[[["a","b"],["c"]]]),
          "S2":ref("S2","partial",[[["d"]],[]]),
          "S3":ref("S3","not-supported-in-approved-pool",[[]])}
    records=[]
    for method,condition,qid in itertools.product(METHODS,CONDITIONS,[i+"-"+w for i in refs for w in WRAPPERS]):
        i,w=qid.split("-")
        ids={"S1":(["a","b"] if condition=="candidate" or w=="A" else ["a"]),
             "S2":["d"],"S3":[]}[i]
        records.append({"method":method,"condition":condition,"qid":qid,
                        "scope_fingerprint":"scope"+i,"valid":True,"top5":ids,"pack":ids})
    o=score_normalized(records,refs)["bm25"]["summaries"]
    s=o["pool_complete"]
    assert s["baseline"]["pack"]["paired_family_mean_complete"]==0.5
    assert s["candidate"]["pack"]["both_wrappers_complete"]==1
    assert s["paired_deltas"]["pack_wrapper_complete_count"]["counts"]["improved"]==1
    assert s["candidate"]["pack"]["ordered_rank_stable_families"]==1
    assert o["pool_partial"]["baseline"]["pack"]["both_wrappers_available_complete"]==1
    assert o["pool_unavailable"]["baseline"]["pack"]["both_wrappers_available_complete"]==0
    # Preserve attempt denominator and avoid claiming paired improvement from invalid scope.
    records[-1]["scope_fingerprint"]="different"
    p=score_normalized(records,refs)["hybrid"]["summaries"]["all_source_answerable"]
    assert p["baseline"]["family_attempts"]==3 and p["baseline"]["both_wrappers_valid"]==2
    assert p["paired_deltas"]["pack_wrapper_complete_count"]["invalid_pairs"]==["S3"]
    print("R1 synthetic family/group/OR-of-AND/improvement/regression/invalid scope tests passed")


def verify_wire_row(row, ref, meta, expected_query, core):
    """Return normalized row. Any row-specific contract failure is visible and invalid, not dropped."""
    out={"method":row["method"],"condition":{"raw":"baseline","stripped":"candidate"}[row["condition"]],
         "qid":row["id"],"top5":[],"pack":[],"valid":False,"scope_fingerprint":None,
         "wire_status":row["status"],"invalid_reason":None}
    try:
        query_hash=hashlib.sha256(expected_query.encode()).hexdigest()
        trace=row["scope_trace"]
        if row["question_sha256"]!=query_hash or trace["original_query_sha256"]!=query_hash:
            raise ValueError("question_hash")
        if row["error"] is not None or row["status"] not in {"ok","empty"}: raise ValueError("wire_operational")
        if row["search_calls"]!=1 or row["fetch_calls"]>TOP_K: raise ValueError("budget_call_count")
        results=row["search_results"]
        aliases=[r["excerpt_id"] for r in results]
        if len(aliases)>TOP_K or len(set(aliases))!=len(aliases): raise ValueError("top5_count")
        pack=row["packed_excerpt_ids"]
        if len(pack)>PACK_K or len(set(pack))!=len(pack) or not set(pack)<=set(aliases): raise ValueError("pack_count")
        # Every returned item must be one of the pre-authorized aliases in the exact intended DOI.
        intended=ref["doi"].casefold()
        eligible=[m for m in meta.values() if m["doi"].casefold()==intended]
        if trace["scope_count"]!=len(eligible) or trace["selected_type"]!="doi": raise ValueError("eligible_scope")
        if not trace["scope_ids_sha256"] or not trace["selected_key_sha256"]: raise ValueError("missing_scope_digest")
        if trace["scope_sources"]!=sorted({m["paper"] for m in eligible}): raise ValueError("not_single_scope")
        if row["condition"]=="raw" and trace["ranking_query_sha256"]!=query_hash: raise ValueError("raw_query_changed")
        if trace["selected_key_sha256"]!=hashlib.sha256(json.dumps(("doi",intended),separators=(",",":")).encode()).hexdigest(): raise ValueError("resolved_identifier_mismatch")
        core_hash=hashlib.sha256(core.encode()).hexdigest()
        if row["condition"]=="stripped" and trace["normalization"]=="stripped" and trace["ranking_query_sha256"]!=core_hash:
            raise ValueError("candidate_core_hash_mismatch")
        if row["condition"]=="stripped" and trace["normalization"]!="stripped" and trace["ranking_query_sha256"]!=query_hash:
            raise ValueError("unsupported_normalization_changed_query")
        opaque={}
        for r in results:
            m=meta[r["excerpt_id"]]
            if m["doi"].casefold()!=intended or r["edition"]!=m["edition"] or r["physical_page"]!=m["page"] or r["excerpt_sha256"]!=m["sha256"] or r["unicode_chars"]!=m["length"]:
                raise ValueError("returned_scope_or_integrity")
            opaque[r["excerpt_id"]]=r["evidence_id"]
        if len(set(opaque.values()))!=len(opaque): raise ValueError("duplicate_opaque_ids")
        if [opaque[i] for i in pack]!=row["packed_evidence_ids"]: raise ValueError("pack_opaque_order")
        if sum(meta[i]["length"] for i in pack)!=row["packed_unicode_chars"] or row["packed_unicode_chars"]>PACK_CHAR: raise ValueError("pack_chars")
        fetched=[r["excerpt_id"] for r in row["fetch_results"] if r["status"]=="verified"]
        if len(fetched)!=len(set(fetched)) or fetched!=aliases or row["fetch_calls"]!=len(aliases): raise ValueError("fetch_exactness")
        for r in row["fetch_results"]:
            m=meta[r["excerpt_id"]]
            if r["evidence_id"]!=opaque[r["excerpt_id"]] or (r["edition"],r["physical_page"],r["excerpt_sha256"],r["unicode_chars"])!=(m["edition"],m["page"],m["sha256"],m["length"]): raise ValueError("fetch_integrity")
        if row["status"]=="empty" and (aliases or pack): raise ValueError("empty_nonempty")
        out.update(top5=aliases,pack=pack,valid=True,scope_fingerprint=[trace["selected_key_sha256"],trace["selected_type"],trace["scope_count"],trace["scope_ids_sha256"],trace["scope_sources"]],
                   normalization=trace["normalization"],ranking_query_sha256=trace["ranking_query_sha256"],
                   packed_unicode_chars=row["packed_unicode_chars"])
    except (ValueError,KeyError,TypeError) as e:
        # Categories only, no arbitrary traceback or content.
        out["invalid_reason"]=str(e) if isinstance(e, ValueError) else "wire_schema_or_unknown_alias"
    return out


def control_marks(rows, controls, expected_ids=None):
    """Functional protocol checks are separate from scholarly quality."""
    ids=set(expected_ids or controls)
    indexed={(r["method"],r["condition"],r["id"]):r for r in rows}
    grid=set(itertools.product(METHODS,("raw","stripped"),ids))
    if len(indexed)!=len(rows) or indexed.keys()!=grid:
        raise ValueError("Invalid functional control grid")
    expected_source={"C01":"agra","C02":"privacy","C03":"offload","C10":"maintenance",
                     "C13":"privacy","C14":"agra","C15":"visible","C16":"isbn10"}
    empty_ids={"C04","C05","C06","C17"}
    guidance_ids={"C07","C08","C09","C11","C12","C18"}
    pure_ids={"C01","C02","C15"}
    summary={}
    for method in METHODS:
        details=[]
        for control_id in sorted(ids):
            b,c=[indexed[method,k,control_id] for k in ("raw","stripped")]
            flags=[]
            def require(ok, name):
                if not ok: flags.append(name)
            def shape(r):
                return (r["status"],r["error"],r["search_results"],r["packed_excerpt_ids"],r["fetch_calls"],r["query_encoder_calls"])
            def fp(r):
                t=r["scope_trace"]
                return [t[k] for k in ("selected_key_sha256","selected_type","scope_count","scope_ids_sha256","scope_sources")]
            def no_rank(r):
                return not r["search_results"] and not r["packed_excerpt_ids"] and r["fetch_calls"]==0 and r["query_encoder_calls"]==0 and r["scope_trace"]["scope_count"]==0
            expected_query_sha=hashlib.sha256(controls[control_id]["query"].encode()).hexdigest()
            for row in (b,c):
                t=row["scope_trace"]
                require(row["question_sha256"]==expected_query_sha and t["original_query_sha256"]==expected_query_sha,"original_query_hash")
                require(row["search_calls"]==1 and row["fetch_calls"]<=5 and len(row["search_results"])<=5 and len(row["packed_excerpt_ids"])<=3 and row["packed_unicode_chars"]<=2400,"budget")
            require(fp(b)==fp(c),"paired_scope_changed")
            if control_id in empty_ids:
                for row in (b,c):
                    t=row["scope_trace"]
                    require(row["status"]=="empty" and row["error"] is None and no_rank(row) and not t["scope_sources"] and not t["selected_key_sha256"] and t["ranking_query_sha256"]==expected_query_sha,"expected_safe_empty")
            elif control_id in guidance_ids:
                for row in (b,c):
                    t=row["scope_trace"]
                    require(row["status"]=="error" and row["error"]=="fixed_guidance" and no_rank(row) and not t["selected_key_sha256"] and t["ranking_query_sha256"]==expected_query_sha,"expected_fixed_guidance")
            elif control_id in expected_source:
                src=expected_source[control_id]
                for row in (b,c):
                    t=row["scope_trace"]
                    # C13 records existing behavior rather than requiring semantic negation.
                    if control_id!="C13":
                        require(row["status"] in {"ok","empty"} and row["error"] is None
                            and t["scope_sources"]==[src] and t["scope_count"]>0
                            and all(r["paper"]==src for r in row["search_results"]),"exact_source_only")
                    else:
                        require(set(t["scope_sources"])<={src}
                            and all(r["paper"]==src for r in row["search_results"]),"negation_never_broadened")
                if control_id in pure_ids or control_id=="C13":
                    require(c["scope_trace"]["ranking_query_sha256"]==expected_query_sha and c["scope_trace"]["normalization"]!="stripped","no_stripping_pure_or_negated")
                    require(shape(b)==shape(c),"unchanged_ranking_response_changed")
            else:
                require(False,"unknown_control")
            if control_id in {"C05","C06","C08","C09"}:
                partner={"C05":"C06","C06":"C05","C08":"C09","C09":"C08"}[control_id]
                if partner in ids:
                    for row in (b,c):
                        p=indexed[method,row["condition"],partner]
                        require(shape(row)==shape(p) and fp(row)==fp(p),"unknown_hidden_shape_distinguishable")
            details.append({"id":control_id,"pass":not flags,"failures":sorted(set(flags)),
                           "baseline_status":b["status"],"candidate_status":c["status"],
                           "baseline_scope_sources":b["scope_trace"]["scope_sources"],
                           "candidate_scope_sources":c["scope_trace"]["scope_sources"],
                           "baseline_normalization":b["scope_trace"]["normalization"],
                           "candidate_normalization":c["scope_trace"]["normalization"],
                           "baseline_result_count":len(b["search_results"]),
                           "candidate_result_count":len(c["search_results"]),
                           "C13_note":"existing negated-single resolver behavior only; no semantic understanding claim" if control_id=="C13" else None})
        summary[method]={"passed":sum(d["pass"] for d in details),"denominator":len(details),"details":details}
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--synthetic-control-receipt",type=Path)
    for name in ("qrels","metadata","families","queries","controls","wire","output"):
        p.add_argument("--"+name,type=Path)
    a=p.parse_args()
    if a.selftest:
        selftest()
        if a.synthetic_control_receipt:
            if sha(a.controls)!=CONTROLS_SHA:
                raise ValueError("control manifest SHA mismatch")
            w=json.loads(a.synthetic_control_receipt.read_text())
            controls={r["id"]:r for r in lines(a.controls)}
            result=control_marks(w["functional_controls"],controls,{r["id"] for r in w["functional_controls"]})
            assert all(v["passed"]==v["denominator"]==8 for v in result.values())
            print("R1 synthetic observed functional controls 8/8 per method passed")
        return
    paths=[a.qrels,a.metadata,a.families,a.queries,a.controls]
    if not all(paths) or a.wire is None or a.output is None:
        p.error("frozen qrels/metadata/families/queries/controls and wire/output required")
    for path,digest in zip(paths,[QRELS_SHA,METADATA_SHA,FAMILIES_SHA,QUERIES_SHA,CONTROLS_SHA],strict=True):
        if sha(path)!=digest: raise ValueError("frozen input SHA mismatch")
    refs={q["id"]:q for q in json.loads(a.qrels.read_text())["questions"]}
    fams={q["id"]:q for q in lines(a.families)}
    qs={q["id"]:q["question"] for q in lines(a.queries)}
    controls={q["id"]:q for q in lines(a.controls)}
    meta={m["id"]:{**m,"length":m["end_char"]-m["start_char"]} for m in lines(a.metadata)}
    if len(refs)!=16 or len(qs)!=32 or len(meta)!=315 or len(controls)!=18 or set(refs)!=set(fams):
        raise ValueError("frozen scope count mismatch")
    wire=json.loads(a.wire.read_text())
    if wire["methods"]!=list(METHODS) or set(wire["conditions"])!={"raw","stripped"} or wire["generation_calls"]!=0 or wire["external_ai_hosts"]!=0 or wire["qrels_access"] is not False:
        raise ValueError("wire study contract mismatch")
    if wire["annotation_frozen_external_sha256"]!=QRELS_SHA:
        raise ValueError("annotation freeze mismatch")
    if wire["frozen_input_sha256"]["queries.jsonl"]!=QUERIES_SHA or wire["frozen_input_sha256"]["functional-controls.jsonl"]!=CONTROLS_SHA:
        raise ValueError("wire frozen study mismatch")
    if wire["budget"]!={"max_search_results":5,"max_fetches":5,"max_packed":3,"max_packed_unicode_chars":2400}:
        raise ValueError("wire budget mismatch")
    pairs={(r["method"],r["id"]):r for r in wire["scope_pairs"]}
    expected_pairs=set(itertools.product(METHODS,qs))
    if len(pairs)!=len(wire["scope_pairs"]) or pairs.keys()!=expected_pairs:
        raise ValueError("scope pair grid mismatch")
    normalized=[]
    for row in wire["query_rows"]:
        family=row["id"].rsplit("-",1)[0]
        n=verify_wire_row(row,refs[family],meta,qs[row["id"]],fams[family]["core"])
        pair=pairs[row["method"],row["id"]]
        n["candidate_stripped"]=pair["candidate_stripped"]
        if not pair["identical_authorized_single_scope"]:
            n["valid"]=False
            n["invalid_reason"]="runner_scope_pair_failure"
        normalized.append(n)
    results=score_normalized(normalized,refs)
    c=control_marks(wire["functional_controls"],controls)
    result={"scope":"R1 frozen same-source paired family evidence sensitivity diagnostic; no generated answer or expert gold",
            "wire_sha256":sha(a.wire),"qrels_sha256":QRELS_SHA,"metadata_sha256":METADATA_SHA,
            "families_sha256":FAMILIES_SHA,"queries_sha256":QUERIES_SHA,"controls_sha256":CONTROLS_SHA,
            "source_answerable_families":16,"pool_complete_families":13,"partial_unavailable_families":3,
            "within_family_metric":"paired A/B mean and both-complete; all-attempt family denominator, invalid separately, never treat wrappers as independent n",
            "method_results":results,"functional_controls":c,
            "functional_control_runner_summary":wire["control_summary"]}
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    print(json.dumps({k:{n:v["summaries"][n] for n in ("all_source_answerable","pool_complete","pool_incomplete")} for k,v in results.items()},indent=2))


if __name__=="__main__":
    main()
