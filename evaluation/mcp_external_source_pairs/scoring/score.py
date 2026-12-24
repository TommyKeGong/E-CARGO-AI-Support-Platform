"""P2 independent, pre-ranking score. No retrieval or model access."""
from __future__ import annotations
import argparse
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

QRELS_SHA="31d4b8f5e20add4e517e8e93d915b646b4c94879ccf1536a28a25bb82cc32b68"
QUESTION_SHA="a8f14a08a3a7ebb62c8b809891839e93d2cf36084c896ae7d7c2e7cf9277a857"
BANK_SHA="075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"
FROZEN_SHA="6fe569e0d34dafcacb4d7bfa949a6a0a8a1191409c0edd573536ffcb1da2f5b7"
EDITION="774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167"
DOI="10.26599/tst.2023.9010145"
METHODS=("bm25","dense","hybrid")
ARMS=("B","N0","N1")
TOP_K=5; PACK_K=3; PACK_CHARS=2400


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def h(data):
    return hashlib.sha256(json.dumps(data,separators=(",",":")).encode()).hexdigest()


def rawh(s):
    return hashlib.sha256(s.encode()).hexdigest()


def covers(alts, selected):
    return any(set(a)<=selected for a in alts)


def merged_length(intervals):
    total=0; current=None
    for lo,hi in sorted(intervals):
        if lo>=hi:continue
        if current is None:current=[lo,hi]
        elif lo<=current[1]:current[1]=max(current[1],hi)
        else:total+=current[1]-current[0];current=[lo,hi]
    return total+(current[1]-current[0] if current else 0)


def geometry(selected, refs, bank):
    """Strict original Unicode character coverage: only exact page/edition/hash ranges."""
    out={}
    for sid,ref in refs.items():
        intervals=[]
        lo,hi=ref["start_char"],ref["end_char"]
        for alias in selected:
            x=bank[alias]
            if x["edition"]==EDITION and x["physical_page"]==ref["physical_pdf_page"] and x["normalized_page_sha256"]==ref["normalized_page_sha256"]:
                intervals.append((max(lo,x["start_char"]),min(hi,x["end_char"])))
        obtained=merged_length(intervals)
        out[sid]={"required_chars":hi-lo,"covered_chars":obtained,"complete":obtained==hi-lo,
                  "coverage_fraction":obtained/(hi-lo)}
    return out


def measure_groups(ref, selected, geometric, valid):
    groups={}
    full={s for s,r in geometric.items() if r["complete"]}
    for name,key in (("strict_geometry","original_source_reference"),("secondary_whitespace","secondary_whitespace_geometry_claims"),("semantic","semantic_narrow_claims")):
        group_marks=[]
        for g in ref[key]:
            gid=g["claim_id"]
            possible=bool(g["alternatives"])
            if name=="strict_geometry":
                possible=bool(next(a for a in ref["strict_geometry_claims"] if a["claim_id"]==gid)["alternatives"])
                hit=valid and covers(g["alternatives"],full)
                # Descriptive best nominated character fraction, no tolerance threshold.
                ratios=[sum(geometric[s]["covered_chars"] for s in set(a))/sum(geometric[s]["required_chars"] for s in set(a)) for a in g["alternatives"] if a]
                char_fraction=max(ratios,default=None)
            else:
                hit=valid and covers(g["alternatives"],selected)
                char_fraction=None
            group_marks.append({"claim_id":gid,"pool_available":possible,"hit":hit,
                                "best_original_char_fraction":char_fraction,
                                "attribution":"invalid" if not valid else "pool_gap" if not possible else "hit" if hit else "miss"})
        groups[name]={"groups":group_marks,"complete":bool(group_marks) and all(g["hit"] for g in group_marks),
                      "covered_group_count":sum(g["hit"] for g in group_marks),
                      "available_group_count":sum(g["pool_available"] for g in group_marks),
                      "required_group_count":len(group_marks)}
    return groups


def check_row(row, expected, bank):
    """Validate bank identity, scope and all exact fetches independently."""
    top=[];pack=[];invalid=[]
    def require(ok,flag):
        if not ok:invalid.append(flag)
    arm=row["arm"]; trace=row["scope_trace"]
    broad=arm=="B"; query=expected["broad_query" if broad else "narrow_question"]
    qhash=rawh(query)
    require(row["question_sha256"]==qhash and trace["original_query_sha256"]==qhash,"query_hash")
    require(row["status"] in {"ok","empty"} and row["error"] is None,"wire_status")
    require(row["search_calls"]==1 and row["fetch_calls"]<=5,"call_budget")
    scope=list(bank.values()) if broad else [x for x in bank.values() if x["edition"]==EDITION and x["paper"]=="gmraccf"]
    require(trace["scope_count"]==len(scope),"scope_count")
    require(trace["scope_ids_sha256"]==h(sorted(x["evidence_id"] for x in scope)),"scope_ids")
    require(trace["scope_sources"]==sorted({x["source"] for x in scope}),"scope_sources")
    if broad:
        require(trace["selected_key_sha256"] is None and trace["selected_type"] is None,"broad_restricted")
    else:
        require(trace["selected_key_sha256"]==h(("doi",DOI)) and trace["selected_type"]=="doi","narrow_exact_source")
    require((arm=="N1" and row["condition"]=="stripped") or (arm in {"B","N0"} and row["condition"]=="raw"),"arm_condition")
    if arm!="N1":
        require(trace["ranking_query_sha256"]==qhash,"raw_query_changed")
    elif trace["normalization"]=="stripped":
        require(trace["ranking_query_sha256"]!=qhash,"no_normalization")
    else:
        require(trace["ranking_query_sha256"]==qhash,"unsafe_ranking_change")
    try:
        eligible={x["excerpt_id"] for x in scope}
        top=[x["excerpt_id"] for x in row["search_results"]]
        pack=row["packed_excerpt_ids"]
        require(len(top)<=TOP_K and len(set(top))==len(top) and set(top)<=eligible,"top5_scope_or_count")
        require(len(pack)<=PACK_K and len(set(pack))==len(pack) and set(pack)<=set(top),"pack_subset_or_count")
        require([bank[x]["evidence_id"] for x in pack]==row["packed_evidence_ids"],"pack_opaque")
        require(row["packed_unicode_chars"]==sum(bank[x]["unicode_chars"] for x in pack)<=PACK_CHARS,"pack_char_budget")
        fetched=[x["excerpt_id"] for x in row["fetch_results"] if x["status"]=="verified"]
        require(fetched==top and row["fetch_calls"]==len(top),"fetch_exactness")
        if row["status"]=="empty":require(not top and not pack,"status_not_empty")
        fields=("evidence_id","approval_id","excerpt_id","source","paper","edition","physical_page","excerpt_sha256","unicode_chars","locator","normalized_page_sha256","start_char","end_char")
        for x in row["search_results"]+row["fetch_results"]:
            require(all(x[k]==bank[x["excerpt_id"]][k] for k in fields),"bank_provenance")
    except (KeyError,TypeError,ValueError):
        invalid.append("unknown_or_malformed_alias")
    return {"method":row["method"],"qid":row["id"],"arm":arm,"status":row["status"],"valid":not invalid,
            "invalid_reasons":sorted(set(invalid)),"top5":top,"pack":pack,
            "fetch_count":row["fetch_calls"],"packed_chars":row["packed_unicode_chars"],
            "scope_count":trace["scope_count"],"scope_ids_sha256":trace["scope_ids_sha256"],
            "scope_sources":trace["scope_sources"],"normalized":arm=="N1" and trace["normalization"]=="stripped"}


def row_score(row, ref, refs, bank):
    valid=row["valid"]; top={a for a in row["top5"] if a in bank}; pack={a for a in row["pack"] if a in bank}
    if row["arm"]=="B":
        found=[i for i,a in enumerate(row["top5"],1) if a in bank and bank[a]["edition"]==EDITION]
        return {**row,"target_at1":valid and bool(found) and found[0]==1,
                "target_at5":valid and bool(found),"rr":1/found[0] if valid and found else 0.,
                "target_packed":valid and any(bank[a]["edition"]==EDITION for a in pack),
                "other_source_top5":[a for a in row["top5"] if a in bank and bank[a]["edition"]!=EDITION],
                "other_sources":sorted({bank[a]["source"] for a in top if bank[a]["edition"]!=EDITION})}
    if ref["source_status"]!="complete":
        alts=ref["approved_boundary_alternatives"]
        return {**row,"control":True,"requested_claim_annotated":False,
                "boundary_top5":valid and covers(alts,top),"boundary_pack":valid and covers(alts,pack),
                "control_nonempty_top5":bool(top),"control_nonempty_pack":bool(pack),
                "note":"No requested answer claim is annotated in this paper; nonempty candidates are not a generated answer."}
    out={**row,"source_status":ref["source_status"],"family":ref["family"]}
    for mode,selection in (("top5",top),("pack",pack)):
        geom=geometry(selection,refs,bank)
        g=measure_groups(ref,selection,geom,valid)
        if mode=="pack":
            for metric,details in g.items():
                previous={k["claim_id"]:k["hit"] for k in out["top5_measures"][metric]["groups"]}
                for x in details["groups"]:
                    if x["attribution"]=="miss":
                        x["attribution"]="packing_miss" if previous[x["claim_id"]] else "top5_miss"
        else:
            for details in g.values():
                for x in details["groups"]:
                    if x["attribution"]=="miss":x["attribution"]="top5_miss"
        out[mode+"_geometry"]=geom
        out[mode+"_measures"]=g
    return out


def family_rows(rows, refs, metric, mode):
    positives={q["id"] for q in refs.values() if q["source_status"]=="complete"}
    by={}
    for r in rows:
        if r["qid"] in positives:by.setdefault(refs[r["qid"]]["family"],[]).append(r)
    report=[]
    for name,group in sorted(by.items()):
        group=sorted(group,key=lambda r:r["qid"])
        data=[r[mode+"_measures"][metric] for r in group]
        n=len(group)
        assertions={"complete_count":sum(x["complete"] for x in data),"prompt_count":n,
                    "mean_complete":sum(x["complete"] for x in data)/n,
                    "all_presentations_complete":all(x["complete"] for x in data),
                    "mean_group_hits":sum(x["covered_group_count"] for x in data)/n,
                    "mean_required_groups":sum(x["required_group_count"] for x in data)/n,
                    "mean_pool_available_groups":sum(x["available_group_count"] for x in data)/n,
                    "per_prompt":[{"id":r["qid"],"complete":x["complete"],"group_hits":x["covered_group_count"],"group_count":x["required_group_count"]} for r,x in zip(group,data,strict=True)]}
        report.append({"family":name,"all_valid":all(r["valid"] for r in group),**assertions})
    return report


def aggregate_families(report):
    return {"families":len(report),"all_valid_families":sum(r["all_valid"] for r in report),
            "invalid_families":[r["family"] for r in report if not r["all_valid"]],
            "all_presentations_complete_families":sum(r["all_presentations_complete"] for r in report),
            "family_mean_complete_rate":sum(r["mean_complete"] for r in report)/len(report),
            "positive_prompt_count":sum(r["prompt_count"] for r in report),
            "positive_prompt_complete_count":sum(r["complete_count"] for r in report),
            "family_weighted_group_hits":sum(r["mean_group_hits"] for r in report),
            "family_weighted_required_groups":sum(r["mean_required_groups"] for r in report),
            "family_weighted_pool_available_groups":sum(r["mean_pool_available_groups"] for r in report),
            "family_details":report}


def compare(base,cand,metric):
    out={"improved":[],"regressed":[],"tied":[],"invalid_pairs":[]}
    for b,c in zip(base,cand,strict=True):
        if b["family"]!=c["family"]:raise ValueError("family mismatch")
        if not b["all_valid"] or not c["all_valid"]:
            out["invalid_pairs"].append(b["family"]);continue
        k="improved" if c[metric]>b[metric] else "regressed" if c[metric]<b[metric] else "tied"
        out[k].append({"family":b["family"],"N0":b[metric],"N1":c[metric]})
    out["counts"]={k:len(v) for k,v in out.items()}
    return out


def broad_summary(rows, refs):
    positive=[r for r in rows if refs[r["qid"]]["source_status"]=="complete"]
    families={}
    for r in positive:families.setdefault(refs[r["qid"]]["family"],[]).append(r)
    metrics=("target_at1","target_at5","rr","target_packed")
    return {"all_prompt_count":len(rows),"positive_families":len(families),"positive_prompts":len(positive),
            "valid_rows":sum(r["valid"] for r in rows),
            "all_prompt_descriptive":{k:sum(r[k] for r in rows) for k in metrics},
            "positive_prompt_descriptive":{k:sum(r[k] for r in positive) for k in metrics},
            "positive_family_weighted":{k:sum(sum(r[k] for r in group)/len(group) for group in families.values()) for k in metrics},
            "control_rows":[r for r in rows if r not in positive],
            "note":"B is named-source discovery only. Different wording and broader source scope; do not grade claims or imply causal normalization."}


def summarize(rows, refs):
    out={}
    for method in METHODS:
        arms={k:[r for r in rows if r["method"]==method and r["arm"]==k] for k in ARMS}
        s={"B_source_discovery":broad_summary(arms["B"],refs),
           "narrow_validity":{k:{"rows":len(arms[k]),"valid":sum(r["valid"] for r in arms[k]),
              "invalid":[r["qid"] for r in arms[k] if not r["valid"]],"normalized":sum(r["normalized"] for r in arms[k])} for k in ("N0","N1")},
           "unsupported_controls":{k:[r for r in arms[k] if r.get("control")] for k in ("N0","N1")},
           "narrow_metrics":{}}
        for metric in ("strict_geometry","secondary_whitespace","semantic"):
            s["narrow_metrics"][metric]={}
            for mode in ("top5","pack"):
                n0=family_rows(arms["N0"],refs,metric,mode);n1=family_rows(arms["N1"],refs,metric,mode)
                s["narrow_metrics"][metric][mode]={"N0":aggregate_families(n0),"N1":aggregate_families(n1),
                    "paired_complete_delta":compare(n0,n1,"mean_complete"),
                    "paired_group_delta":compare(n0,n1,"mean_group_hits")}
        out[method]=s
    return out


def independent_oracle(groups,lengths):
    """Independent enumeration check: min count and chars over unions of available groups."""
    opts=[[frozenset(a) for a in g["alternatives"]] for g in groups if g["alternatives"]]
    unions={frozenset().union(*c) for c in itertools.product(*opts)}
    measure=lambda x:sum(lengths[a] for a in x)
    z=min(unions,key=lambda a:(len(a),measure(a),sorted(a)))
    y=min(unions,key=lambda a:(measure(a),len(a),sorted(a)))
    possible=len(opts)==len(groups)
    return {"required_groups":len(groups),"available_groups":len(opts),
            "minimum_ids_cover_available":len(z),"minimum_chars_at_minimum_ids":measure(z),
            "minimum_chars_cover_available":measure(y),"ids_at_minimum_chars":len(y),
            "top5_complete_possible":possible and len(z)<=5,
            "pack_complete_possible":possible and any(len(a)<=3 and measure(a)<=2400 for a in unions)}


def crosscheck_oracles(qrels,refs,bank):
    allgeom=geometry(set(bank),refs,bank)
    for sid,g in allgeom.items():
        expected=qrels["source_span_geometry"][sid]
        if g["covered_chars"]!=expected["covered_chars"] or g["complete"]!=expected["complete_contiguous_char_coverage"]:
            raise ValueError("pre-rank strict geometry mismatch")
    aliases={k:x["unicode_chars"] for k,x in bank.items()}
    source_lengths={k:x["end_char"]-x["start_char"] for k,x in refs.items()}
    groupings=[
        ("original_source_reference","original_source_reference_oracle",source_lengths),
        ("strict_geometry_claims","strict_geometry_oracle",aliases),
        ("secondary_whitespace_geometry_claims","secondary_whitespace_geometry_oracle",aliases),
        ("semantic_narrow_claims","semantic_narrow_oracle",aliases),
        ("semantic_broad_exploratory_claims","semantic_broad_exploratory_oracle",aliases)]
    checked=[]
    for q in qrels["questions"]:
        if q["source_status"]!="complete":continue
        for gkey,okey,lengths in groupings:
            independently=independent_oracle(q[gkey],lengths)
            if any(q[okey][k]!=v for k,v in independently.items()):raise ValueError("pre-rank oracle arithmetic mismatch")
        checked.append(q["id"])
    return {"exact_geometry_all_pool_checked":True,"oracle_arithmetic_checked":checked,
            "complete_strict_source_spans":[k for k,x in allgeom.items() if x["complete"]],
            "secondary_nonspace_spans":[k for k,x in qrels["source_span_geometry"].items() if x["complete_nonspace_coverage"]]}


def selftest(synthetic_path=None):
    # Strict exact codepoint union includes spaces; ranges from other versions never count.
    refs={"S1":{"start_char":0,"end_char":8,"physical_pdf_page":1,"normalized_page_sha256":"p"},
          "S2":{"start_char":8,"end_char":10,"physical_pdf_page":1,"normalized_page_sha256":"p"}}
    bank={k:{"edition":edition,"physical_page":1,"normalized_page_sha256":"p","start_char":lo,"end_char":hi} for k,lo,hi,edition in [
        ("a",0,4,EDITION),("b",5,8,EDITION),("gap",4,5,EDITION),("c",8,10,EDITION),("wrong",4,5,"wrong")]}
    a=geometry({"a","b","wrong"},refs,bank);assert a["S1"]["covered_chars"]==7 and not a["S1"]["complete"]
    b=geometry({"a","b","gap","c"},refs,bank);assert all(x["complete"] for x in b.values())
    assert covers([["a","b"],["c"]],{"c"}) and not covers([["a","b"],["c"]],{"a"})
    groups=[{"alternatives":[["a"],["b"]]},{"alternatives":[["a"]]}]
    o=independent_oracle(groups,{"a":100,"b":50});assert o["minimum_ids_cover_available"]==1
    # Four required unique passages cannot fit the three-passage pack.
    o=independent_oracle([{"alternatives":[[x]]} for x in "abcd"],dict.fromkeys("abcd",100))
    assert o["top5_complete_possible"] and not o["pack_complete_possible"]
    f=[{"family":"same","all_valid":True,"mean_complete":0.5}]
    assert compare(f,[{**f[0],"mean_complete":1}],"mean_complete")["counts"]["improved"]==1
    print("P2 synthetic geometry/OR-of-AND/oracle/family tests passed")
    if synthetic_path:
        w=json.loads(synthetic_path.read_text())
        assert len(w["rows"])==27 and len(w["scope_pairs"])==9 and w["eligible_count"]==7 and w["qrels_access"] is False
        assert w["synthetic_scope_controls_passed"] and w["generation_calls"]==0
        assert len({(r["method"],r["id"],r["arm"]) for r in w["rows"]})==27
        assert all(len(r["search_results"])<=5 and len(r["packed_excerpt_ids"])<=3 and r["packed_unicode_chars"]<=2400 for r in w["rows"])
        print("P2 authentic synthetic wire structure/budgets passed (no scholarly labels)")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--synthetic-wire",type=Path)
    for k in ("qrels","questions","bank","frozen","wire","output"):
        p.add_argument("--"+k,type=Path)
    a=p.parse_args()
    if a.selftest:
        selftest(a.synthetic_wire)
        return
    if not all(getattr(a,k) is not None for k in ("qrels","questions","bank","frozen","wire","output")):
        p.error("all six evaluation paths necessary")
    for path,expected in ((a.qrels,QRELS_SHA),(a.questions,QUESTION_SHA),(a.bank,BANK_SHA),(a.frozen,FROZEN_SHA)):
        if sha(path)!=expected:raise ValueError("frozen input SHA mismatch")
    qrels=json.loads(a.qrels.read_text())
    ref={q["id"]:q for q in qrels["questions"]}
    qs={q["id"]:q for q in map(json.loads,a.questions.read_text().splitlines())}
    source_refs={s["id"]:s for s in json.loads(a.frozen.read_text())["spans"]}
    bank_doc=json.loads(a.bank.read_text());bank={x["excerpt_id"]:x for x in bank_doc["bank"]}
    if len(ref)!=8 or ref.keys()!=qs.keys() or len(source_refs)!=18 or len(bank)!=384 or sum(x["edition"]==EDITION for x in bank.values())!=69:
        raise ValueError("scope cardinality mismatch")
    oracle_check=crosscheck_oracles(qrels,source_refs,bank)
    w=json.loads(a.wire.read_text())
    if w["methods"]!=list(METHODS) or w["arms"]!=list(ARMS) or w["generation_calls"]!=0 or w["external_ai_hosts"]!=0 or w["qrels_access"] is not False:
        raise ValueError("wire study contract mismatch")
    if w["future_questions_sha256"]!=QUESTION_SHA or w["eligible_count"]!=384:
        raise ValueError("wire frozen scope mismatch")
    if w["budget"]!={"max_search_results":5,"max_fetches":5,"max_packed":3,"max_packed_unicode_chars":2400}:
        raise ValueError("wire budget mismatch")
    pairs={(x["method"],x["id"]):x for x in w["scope_pairs"]}
    if len(pairs)!=24 or pairs.keys()!=set(itertools.product(METHODS,qs)):
        raise ValueError("scope pair grid mismatch")
    rows={}
    for row in w["rows"]:
        k=row["method"],row["id"],row["arm"]
        if k in rows:raise ValueError("duplicate wire row")
        rows[k]=check_row(row,qs[row["id"]],bank)
    if rows.keys()!=set(itertools.product(METHODS,qs,ARMS)):
        raise ValueError("missing evaluation row")
    for method,qid in pairs:
        pair=pairs[method,qid]; b,n0,n1=[rows[method,qid,arm] for arm in ARMS]
        if not (pair["identical_authorized_scope"] and pair["narrow_single_source"] and n0["scope_ids_sha256"]==n1["scope_ids_sha256"]):
            for r in (n0,n1):r["valid"]=False;r["invalid_reasons"].append("paired_narrow_scope_mismatch")
        if pair["broad_authorized_scope_count"]!=384:
            b["valid"]=False;b["invalid_reasons"].append("runner_broad_scope_count")
        if pair["candidate_stripped"]!=n1["normalized"]:
            n1["valid"]=False;n1["invalid_reasons"].append("runner_normalization_mismatch")
    output=[row_score(r,ref[r["qid"]],source_refs,bank) for r in rows.values()]
    summary=summarize(output,ref)
    result={"scope":"P2 one-source prospective retrieval diagnostic; narrow groups independently AI annotated; not expert gold or generated-answer correctness",
            "qrels_sha256":QRELS_SHA,"bank_sha256":BANK_SHA,"frozen_sha256":FROZEN_SHA,"questions_sha256":QUESTION_SHA,
            "wire_sha256":sha(a.wire),"oracle_crosscheck":oracle_check,
            "source_answerable_prompts":6,"independent_positive_families":5,"unsupported_controls":2,
            "oracle_reference_and_pool":{q["id"]:{k:v for k,v in q.items() if k.endswith("_oracle")} for q in qrels["questions"] if q["source_status"]=="complete"},
            "method_summaries":summary,"rows":output}
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2);f.write("\n")
    print(json.dumps({m:{"B":x["B_source_discovery"]["positive_family_weighted"],
          "narrow_validity":x["narrow_validity"],"semantic":{mode:{arm:{k:v for k,v in detail.items() if k!="family_details"} for arm,detail in x["narrow_metrics"]["semantic"][mode].items() if arm in {"N0","N1"}} for mode in ("top5","pack")}} for m,x in summary.items()},indent=2))


if __name__=="__main__":
    main()
