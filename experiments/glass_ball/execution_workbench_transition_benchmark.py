"""Offline comparison: joined retained-outcome review vs competent composition.

Synthetic distinct commercial mechanisms and discrepancy topologies only.
Same existing reviewers and indexed links in both routes; the baseline
manually assembles the exact consolidated decision. No network or paid work.
"""
from copy import deepcopy
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
import json

from execution_intelligence import _fingerprint
from execution_workbench_cohort_review_benchmark import _case, END
from execution_workbench_g3 import review_g3_cohort_evidence, _partial_g3_reference_reviews
import execution_workbench_partial_outcomes as outcomes

# Predetermined independent route/hold/presence oracle, not implementation-derived.
CASES=(
    ("membership","Synthetic membership access","members","renewal",2,"match","INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED",False,True),
    ("license","Synthetic asset licensing","licensees","term",3,"changed_cutoff","RECONCILE_RETAINED_OUTCOME_DIFFERENCES",True,False),
    ("coordination","Synthetic service coordination","service buyers","handoff",4,"complete_removed","RECONCILE_RETAINED_OUTCOME_DIFFERENCES",True,False),
    ("shipment","Synthetic batch distribution","recipients","delivery",5,"old_receipt_foreign_exposure","RECONCILE_CROSS_SOURCE_CONTRADICTIONS",False,False),
    ("project","Synthetic project implementation","project buyers","implementation",6,"partial_shared_context","COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS",False,False),
    ("rental","Synthetic equipment rental","renters","rental term",7,"known_now_unknown","RECONCILE_RETAINED_OUTCOME_DIFFERENCES",True,False),
    ("event","Synthetic scheduled event service","attendees","admission",8,"prior_conflict","RECONCILE_RETAINED_OUTCOME_DIFFERENCES",True,False),
)

def _claim(field,value,ref):
    return dict(field=field,value=value,receipt_ids=[ref],as_of=END)

def _partial(row,*assertions):
    return dict(unit_id=row["unit_id"],arm=row["arm"],assertions=list(assertions))

def _fixture(spec):
    label,desc,buyer,offer,n,mode,*_=spec
    args,exposures,_,_=_case((label,desc,buyer,offer,n,"exact"))
    p,e,d,*_=args
    records=deepcopy(args[-1]);row=records[0];other=records[1]
    prior_complete=[];prior_partial=[];current_partial=[]
    prior_ref="fixture-retained-"+label
    if mode=="match":
        prior_partial=[_partial(row,_claim("paid_costs","3.00",prior_ref))]
    elif mode=="changed_cutoff":
        prior_partial=[_partial(row,_claim("paid_costs","4",prior_ref))]
    elif mode=="complete_removed":
        prior_complete=[deepcopy(row)]
        current_partial=[_partial(row,_claim("paid_costs","3",prior_ref))]
        records=records[1:]
    elif mode=="old_receipt_foreign_exposure":
        prior_complete=[dict(row,receipt_ids=[prior_ref])]
        exposure=next(x for x in exposures if x["unit_id"]==other["unit_id"])
        exposure["events"][0]["receipt_ids"]=[prior_ref]
    elif mode=="partial_shared_context":
        prior_partial=[_partial(row,_claim("paid_costs","3",prior_ref))]
        current_partial=deepcopy(prior_partial);records=records[1:]
        exposure=next(x for x in exposures if x["unit_id"]==row["unit_id"])
        exposure["events"][0]["receipt_ids"]=[prior_ref]
    elif mode=="known_now_unknown":
        prior_partial=[_partial(row,_claim("compliance","MET",prior_ref))]
        current_partial=[_partial(row,_claim("compliance","UNKNOWN","new-unknown-"+label))]
        records=records[1:]
    elif mode=="prior_conflict":
        prior_partial=[_partial(row,_claim("paid_costs","3",prior_ref),_claim("paid_costs","4",prior_ref+"-conflict"))]
    else:raise AssertionError(mode)
    digest=outcomes.review(p,e,d,prior_complete,prior_partial,observed_through=END)["partial_outcome_review_fingerprint"]
    prior=dict(prior_complete_records=prior_complete,prior_partial_records=prior_partial,expected_prior_review_fingerprint=digest)
    return (*args[:-1],records),exposures,current_partial,prior

def _baseline(args,exposures,current,prior):
    """Competent separate review; retain exact current packet and all cross-links."""
    p,e,d,g3,*_=args;records=args[-1]
    base=review_g3_cohort_evidence(*args,include_paired_diagnostics=True,exposure_records=exposures,partial_outcome_records=current)
    transition=outcomes.review_completion_transition(p,e,d,prior["prior_complete_records"],prior["prior_partial_records"],
        prior["expected_prior_review_fingerprint"],records,current,observed_through=END)
    assert transition["current_review"]==base["partial_outcome_review"]
    refs=_partial_g3_reference_reviews(transition["prior_review"],base["money_review"],g3,base["exposure_review"],
        prior_complete_records=prior["prior_complete_records"],current_complete_records=records)
    current_ref_ids={_fingerprint(x) for x in base["partial_receipt_reference_reviews"]}
    links={t["task_id"]:(t["action"],_fingerprint(t["scope"]),tuple(t["consumer_unit_ids"])) for t in transition["review_tasks"]}
    ref_links={_fingerprint(r):(r["receipt_id"],r["status"],tuple(dict.fromkeys(
        [r["unit_id"],*(c["unit_id"] for c in r["linked_contexts"])]))) for r in refs if _fingerprint(r) not in current_ref_ids}
    cross=any(r["status"] in ("FOREIGN_UNIT_PARTIAL_ALLOCATION_OR_EXPOSURE_REFERENCE",
                             "FOREIGN_UNIT_RETAINED_COMPLETE_ALLOCATION_OR_EXPOSURE_REFERENCE") for r in refs)
    route=base["review_route"];hold=transition["retained_reconciliation_required"]
    if cross:route="RECONCILE_CROSS_SOURCE_CONTRADICTIONS"
    elif hold and route in ("COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS","INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED"):
        route="RECONCILE_RETAINED_OUTCOME_DIFFERENCES"
    return base,transition,refs,links,ref_links,route,None if cross or hold else base["conditional_comparison"]

def _joined(args,exposures,current,prior):
    return review_g3_cohort_evidence(*args,include_paired_diagnostics=True,exposure_records=exposures,
                                      partial_outcome_records=current,prior_outcome_context=prior)

def _count(fn,values):
    # Observe completed snapshot calls. Do not infer counts from source or
    # label repeated inputs as real source requests or human minutes.
    with patch.object(outcomes,"review",wraps=outcomes.review) as traced:
        result=fn(*values);count=traced.call_count
    return result,count

def _check(spec,values,baseline,joined,baseline_calls,joined_calls):
    label,_,_,_,n,mode,expected_route,expected_hold,expected_cmp=spec
    base,transition,refs,links,ref_links,route,comparison=baseline
    observed_links={t["scope"]["original_transition_task_id"]:(t["scope"]["original_action"],
                    t["scope"]["original_scope_fingerprint"],tuple(t["consumer_unit_ids"]))
                    for t in joined["review_tasks"] if "original_transition_task_id" in t["scope"]}
    observed_ref_links={t["scope"]["reference_review_fingerprint"]:(t["scope"]["receipt_id"],
                        t["scope"]["status"],tuple(t["consumer_unit_ids"]))
                        for t in joined["review_tasks"] if t["action"]=="RECONCILE_G3_RETAINED_OUTCOME_REFERENCE_SCOPE"}
    assert joined["outcome_transition_review"]==transition
    assert joined["prior_outcome_reference_reviews"]==refs
    assert joined["review_route"]==route==expected_route
    assert joined["conditional_comparison"]==comparison
    assert (comparison is not None)==expected_cmp
    assert transition["retained_reconciliation_required"]==expected_hold
    assert joined["review_tasks"][:len(base["review_tasks"])]==base["review_tasks"]
    assert observed_links==links and observed_ref_links==ref_links
    assert len(joined["review_tasks"])==len(base["review_tasks"])+len(links)+len(ref_links)
    for key in ("record_review","source_requests","money_review","journey_review","partial_outcome_review",
                "partial_money_field_reviews","partial_receipt_reference_reviews","exposure_review","exposure_receipt_reference_reviews"):
        assert joined[key]==base[key]
    assert joined["partial_outcome_review"]["eligible_count"]==2*n
    assert sum(a["eligible_count"] for a in joined["exposure_review"]["arms"].values())==2*n
    assert not joined["best_proven"] and not joined["execution_authorized"] and not joined["actual_receipts_authenticated"]
    assert baseline_calls==3 and joined_calls==2
    return dict(case=label,mode=mode,eligible_units=2*n,oracle_passed=True,exact_comparison_parity=True,
        exact_task_scope_parity=True,exact_denominator_parity=True,review_route=route,
        consolidated_comparison_present=expected_cmp,retained_reconciliation_required=expected_hold,
        baseline_snapshot_reviews=baseline_calls,integrated_snapshot_reviews=joined_calls,
        baseline_caller_review_invocations=2,integrated_caller_review_invocations=1,
        baseline_caller_task_links=len(links)+len(ref_links),integrated_caller_task_links=0,source_calls=0)

def evaluate(repeats=5):
    if type(repeats) is not int or not 1<=repeats<=25:raise ValueError("bounded explicit repeats required")
    results=[]
    for spec in CASES:
        values=_fixture(spec)
        baseline,bc=_count(_baseline,values);joined,jc=_count(_joined,values)
        result=_check(spec,values,baseline,joined,bc,jc)
        times={"baseline":[],"integrated":[]}
        for i in range(repeats):
            funcs=(("baseline",_baseline),("integrated",_joined))
            for name,fn in funcs if i%2==0 else funcs[::-1]:
                start=perf_counter_ns();fn(*values);times[name].append(perf_counter_ns()-start)
        result["local_wall_ns_samples"]=times
        result["median_local_wall_ns"]={k:median(v) for k,v in times.items()}
        results.append(result)
    keys=("eligible_units","baseline_snapshot_reviews","integrated_snapshot_reviews",
          "baseline_caller_review_invocations","integrated_caller_review_invocations",
          "baseline_caller_task_links","integrated_caller_task_links","source_calls")
    return dict(protocol="goal5_synthetic_retained_transition_benchmark_v1",repeats=repeats,cases=results,
        exact_parity_cases=len(results),totals={k:sum(r[k] for r in results) for k in keys},
        limitations="Synthetic mechanism fixtures, not independently held-out commercial evidence. Same capable baseline reviewers, "
          "shared deterministic reference linker and indexed exact task assembly. Snapshot counts are instrumented local calls; "
          "caller link counts measure orchestration, not eliminated judgment, human time, real source calls or live cash improvement. "
          "Timings are local and noisy; independent real-world evaluation remains required.",
        actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
