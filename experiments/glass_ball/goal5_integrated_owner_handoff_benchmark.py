"""Offline held-out combined owner-hand-off comparison, no live receipt/auth."""
import argparse
from collections import defaultdict
from hashlib import sha1
import importlib.util
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns,process_time_ns
from execution_intelligence import _fingerprint,_time
from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
from test_execution_workbench_g3_receipt_window import case,FIXTURES,INSIDE,CLOSE
from test_execution_workbench_g3_refund_scope import with_history
from test_execution_workbench_g3_revision import export
from test_execution_workbench_g3_project_totals import aggregate
KINDS=("COST","UNPAID_COMMITMENT","COMMITMENT_PAID","COMMITMENT_RELEASED")
EARLY="2026-12-24T18:00:00Z"
LATE="2026-12-26T00:00:00Z"
PARENT_BLOB="6a0e17d87bef179ff47a07fa55a2fbea95bb6d76"

def set_capture(x,at,complete):
    x.update(captured_at=at,claimed_complete_history=complete)
    x["export_fingerprint"]=_fingerprint({k:v for k,v in x.items() if k!="export_fingerprint"})

def cases():
    for i,scope in enumerate(FIXTURES):
        args=list(with_history(scope,[]) if i==3 else case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE))
        p,e,c,g=args[:4];a,b=args[-1];receipt=args[5][0]["allocation_receipt_id"]
        g["bindings"].append(dict(unit_id="fixture_b",opportunity_id="fixture_opp" if i in (0,3) else "fixture_other",
            binding_receipt_id="fixture_binding_b",contact_action_ids=[]))
        if i==0:g["bindings"][0]["binding_receipt_id"]=None
        if i in (0,3):a["receipt_ids"].remove(receipt);b["receipt_ids"].append(receipt)
        if i==0:set_capture(args[4][0],EARLY,False)
        if i in (1,2):
            q=next(q for q in prepare_g3_cohort_review(p,e,c,g)["source_requests"] if q["function"]=="actionsFor" and q["args"]==["fixture_opp"])
            x=export(q,[]);set_capture(x,LATE if i==1 else EARLY,i==2);args[6].append(x)
        if i==2:
            g["bindings"][0]["contact_action_ids"]=["fixture_contact"]
            b["receipt_ids"].append(g["bindings"][0]["binding_receipt_id"])
        if i==3:
            args[-1]=[b];set_capture(args[7][0],EARLY,False)
        initial=review_g3_cohort_evidence(*args)
        q=next(t for t in initial["review_tasks"] if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")["scope"]["owner_coverage"]["project_total_request"]
        total=None if i==2 else aggregate(q,{k:0 for k in (KINDS if i==3 else KINDS[:2])},complete=i!=0,captured=EARLY if i==0 else LATE)
        yield args,total

def reasons(x,aggregate=False):
    flags=["CAPTURE_BEFORE_CUTOFF"] if _time(x["captured_at"])<_time(x["cutoff"]) else []
    if not x["claimed_complete_as_of" if aggregate else "claimed_complete_history"]:
        flags.append("PARTIAL_PROJECT_AS_OF_DECLARED" if aggregate else "PARTIAL_HISTORY_DECLARED")
    if aggregate and any(k not in x["totals_by_kind"] for k in KINDS):flags.append("PROJECT_COST_KINDS_OMITTED")
    return tuple(flags)

def manual_index(args,total,parent):
    """Competent baseline: same exact parent review, one-pass source/receipt map plus manual owner-task keys."""
    keys=set();g=args[3];group=defaultdict(list);bindings={}
    for b in g["bindings"]:
        if b["opportunity_id"] is not None:
            group[b["opportunity_id"]].append(b["unit_id"])
            if b["binding_receipt_id"] is None:keys.add(("missing_binding",b["unit_id"]))
        if b["binding_receipt_id"] is not None:bindings[b["binding_receipt_id"]]=b["unit_id"]
    for opp,units in group.items():
        if len(units)>1:keys.add(("shared",opp,tuple(units)))
    alloc={a["allocation_receipt_id"]:a["unit_id"] for a in args[5]}
    for record in args[-1]:
        uid=record["unit_id"]
        for rid in record["receipt_ids"]:
            if rid in alloc and alloc[rid]!=uid:keys.add(("foreign_allocation",rid,alloc[rid],uid))
            elif rid in bindings and bindings[rid]!=uid:keys.add(("foreign_binding",rid,bindings[rid],uid))
    for x in args[4]+args[6]+args[7]:
        f=reasons(x)
        if f:keys.add(("source_history",x["request_id"],f))
    if total is not None and (f:=reasons(total,True)):
        keys.add(("project_history",total["request_id"],f,tuple(k for k in KINDS if k not in total["totals_by_kind"])))
        for k,r in parent["project_cost_total_review"]["kind_reviews"].items():
            if r.get("visible_context_status",r["status"]) not in ("RAW_TOTALS_MATCH_NOT_COST_COMPLETENESS","VISIBLE_RAW_TOTALS_MATCH_NOT_COST_COMPLETENESS"):
                keys.add(("kind_link",k))
    return keys

def extract(out):
    keys=[]
    for task in out["review_tasks"]:
        a=task["action"];s=task["scope"]
        if a=="RESOLVE_UNIT_SOURCE_IDENTITY" and s.get("binding_receipt_missing"):keys.append(("missing_binding",s["unit_id"]))
        elif a=="RECONCILE_G3_SHARED_OPPORTUNITY_ALLOCATION":keys.append(("shared",s["opportunity_id"],tuple(task["consumer_unit_ids"])))
        elif a in ("RECONCILE_G3_RECORD_ALLOCATION_RECEIPT_SCOPE","REVIEW_G3_RECORD_BINDING_RECEIPT_CONTEXT"):
            keys.append(("foreign_allocation" if a.startswith("RECONCILE") else "foreign_binding",s["receipt_id"],s["owner_unit_id"],s["record_unit_id"]))
        elif a=="RECONCILE_SOURCE_HISTORY" and "history_review_reasons" in s:keys.append(("source_history",s["request_id"],tuple(s["history_review_reasons"])))
        elif a=="RECONCILE_G3_PROJECT_TOTAL_HISTORY":keys.append(("project_history",s["source_request_id"],tuple(s["history_review_reasons"]),tuple(s["missing_project_cost_kinds"])))
        elif a=="REVIEW_G3_PROJECT_TOTAL_SCOPE" and "source_history_task_id" in s:keys.append(("kind_link",s["kind"]))
    assert len(keys)==len(set(keys))
    return set(keys)

def run(parent,repeats=3):
    expected_counts=(9,4,2,3)
    routes=("RECONCILE_RECORD_ALLOCATION_RECEIPT_SCOPE","INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED","INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED","COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS")
    results=[]
    for i,(args,total) in enumerate(cases()):
        kw={} if total is None else {"project_total_export":total}
        times={"parent_plus_index":[],"workbench":[]}
        for n in range(repeats):
            for arm in (("parent_plus_index","workbench") if n%2==0 else ("workbench","parent_plus_index")):
                cpu,wall=process_time_ns(),perf_counter_ns()
                if arm=="parent_plus_index":
                    old=parent.review_g3_cohort_evidence(*args,**kw);baseline=manual_index(args,total,old)
                else:
                    new=review_g3_cohort_evidence(*args,**kw);actual=extract(new)
                times[arm].append((process_time_ns()-cpu,perf_counter_ns()-wall))
            assert actual==baseline and len(actual)==expected_counts[i],(i,actual,baseline)
            assert new["review_route"]==routes[i] and (new["conditional_comparison"] is None)==(i in (0,3))
            assert new["conditional_comparison"]==new["record_review"]["conditional_comparison"]
            assert not new["actual_receipts_authenticated"] and not new["execution_authorized"] and not new["best_proven"]
            if i==2:assert any(t["action"]=="RESOLVE_UNIT_SOURCE_IDENTITY" and t["scope"]["unit_id"]=="fixture_a" for t in new["review_tasks"])
            if i==3:assert any(t["action"]=="COMPLETE_ELIGIBLE_UNIT_RECORD" and t["scope"]["unit_id"]=="fixture_a" for t in new["review_tasks"])
            if total is not None and i!=3:
                group=next(t for t in new["review_tasks"] if t["action"]=="RECONCILE_G3_PROJECT_TOTAL_HISTORY")
                assert all(t["scope"]["source_history_task_id"]==group["task_id"] for t in new["review_tasks"] if t["action"] in ("REVIEW_G3_PROJECT_TOTAL_SCOPE","RECONCILE_PROJECT_SHARED_COSTS"))
        results.append(dict(fixture=i+1,expected_owner_keys=len(baseline),workbench_owner_keys=len(actual),parent_unassisted_owner_keys=len(extract(old)),
            unique_source_prerequisites=sum(k[0] in ("source_history","project_history") for k in actual),
            exact_key_parity=True,route=new["review_route"],conditional_exists=new["conditional_comparison"] is not None,
            median_cpu_ns={k:median(v[0] for v in vals) for k,vals in times.items()},
            median_elapsed_ns={k:median(v[1] for v in vals) for k,vals in times.items()}))
    return dict(fixture_only=True,parent_blob=PARENT_BLOB,repeats=repeats,results=results,actual_receipts_authenticated=False,execution_authorized=False,
        limitation="Same exact parent full review plus competent manual indexed owner-task key repair vs current full review and key extraction. Exact controlled route/coverage and local CPU/elapsed timing only; baseline does not recreate every new context field. Unique source prerequisites are equal; no demonstrated human research time, real outcomes or superiority.")

def main():
    parser=argparse.ArgumentParser();parser.add_argument("parent",type=Path);parser.add_argument("--repeats",type=int,default=3);a=parser.parse_args()
    b=a.parent.read_bytes()
    if sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=PARENT_BLOB:raise ValueError("exact parent module required")
    if not 1<=a.repeats<=10:raise ValueError("bounded repeats required")
    spec=importlib.util.spec_from_file_location("bench_parent",a.parent);p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
    print(json.dumps(run(p,a.repeats),indent=2,sort_keys=True))
if __name__=="__main__":main()
