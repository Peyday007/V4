"""Offline controlled comparison of integrated vs separate cohort review.

Each case is a synthetic controlled mechanism fixture, not a researched opportunity.
The labels and discrepancy topologies vary; independent holdout provenance is not established.
The baseline uses the same capable exact standalone reviewers, preserving
cross-source holds and reconciling the separate allocation packet manually
via indexed task/consumer mappings. No real sources, actions or authority.
"""
import copy
import hashlib
import json
from statistics import median
from time import perf_counter_ns

from execution_intelligence import _fingerprint,experiment_packet,research_packet
from execution_workbench_allocation import prepare,reveal,review_recorded_assignment
from execution_workbench_cohort import design,DESIGN_KEYS
from execution_workbench_g3 import review_g3_cohort_evidence

START="2026-12-25T13:00:00Z"
LOCK="2026-12-25T12:00:00Z"
END="2027-01-01T13:00:00Z"
AT="2026-12-26T00:00:00Z"
SEED="71"*32
CASES=(
    ("membership", "Synthetic membership access", "members", "renewal option", 2, "exact"),
    ("license", "Synthetic asset licensing", "licensees", "license term", 4, "order_missing_exposure"),
    ("coordination", "Synthetic service coordination", "service buyers", "handoff option", 8, "swapped"),
    ("shipment", "Synthetic batch distribution", "receiving units", "delivery option", 8, "option_cross_reference"),
    ("project", "Synthetic project implementation", "project buyers", "implementation option", 16, "new_roster_missing_outcome"),
)


def _case(spec):
    label,buyer_kind,buyer,offer,n,mode=spec
    packet=research_packet(dict(plan_id="fixture-"+label,business=buyer_kind,buyer=buyer,offer=offer,
        geography="Fixture only",channel="Unknown",fulfillment="Unknown",payment="Unknown",
        objective="Compare supplied synthetic records, no commercial claim"))
    eopts=dict(lever="offer",control="Fixture A",variant="Fixture B",starts_at=START,closes_at=END)
    opts=dict(currency="USD",eligible_unit="Preassigned fixture unit",eligibility_rule="Synthetic eligibility",
        locked_at=LOCK,assignment_receipt_id="fixture-assign-"+label,minimum_units_per_arm=2,minimum_effect="1.00",
        conversion_basis="GROSS_CUSTOMER_PAYMENT")
    roster=[dict(unit_id=f"{label}-{i}-{side}",match_id=f"{label}-pair-{i}",eligible=True,
                 eligibility_checked_at=LOCK,eligibility_receipt_ids=[f"elig-{label}-{i}-{side}"],
                 matched_basis="Synthetic matched stratum") for i in range(n) for side in ("a","b")]
    commitment=prepare(packet,eopts,opts,roster,hashlib.sha256(bytes.fromhex(SEED)).hexdigest())
    secret=dict(commitment=commitment,seed_hex=SEED,expected_commitment_fingerprint=commitment["commitment_fingerprint"])
    prop=reveal(packet,commitment,SEED,secret["expected_commitment_fingerprint"])
    rows=copy.deepcopy(prop["design"]["assignments"])
    if mode=="order_missing_exposure":rows.reverse()
    if mode=="swapped":
        for row in rows:row["arm"]="variant" if row["arm"]=="control" else "control"
    if mode=="new_roster_missing_outcome":
        for row in rows[-2:]:
            row["unit_id"]="replacement-"+row["unit_id"]
            row["eligibility_receipt_ids"]=["replacement-"+x for x in row["eligibility_receipt_ids"]]
    if mode=="option_cross_reference":opts["minimum_effect"]="2.00"
    assigned={arm:[r["unit_id"] for r in rows if r["arm"]==arm] for arm in ("control","variant")}
    exp=experiment_packet(packet,**eopts,assigned=assigned)
    cohort=design(packet,exp,assignments=rows,**opts)
    # For the exact control, retain the exact original contract and ordering.
    if mode=="exact":exp,cohort=prop["experiment"],prop["design"]
    outcomes=[];exposures=[]
    for i,u in enumerate(cohort["assignments"]):
        uid=u["unit_id"];arm=u["arm"];paid=i%3==0
        outcomes.append(dict(unit_id=uid,arm=arm,complete=True,sale_status="PAID" if paid else "NO_SALE",
            fulfillment_status="NOT_DELIVERED" if paid and i%2==0 else "DELIVERED_ACCEPTED" if paid else "NOT_APPLICABLE",
            customer_outcome="NOT_MET" if paid and i%2==0 else "MET" if paid else "NOT_APPLICABLE",
            compliance="MET",reliability="FAILED" if paid and i%2==0 else "MET",complaints=0,
            customer_payments="25" if paid else "0",settled_receipts="20" if paid else "0",
            paid_refunds="2" if paid else "0",paid_costs="3",unpaid_cost_commitments="2" if paid else "0",
            outstanding_refund_obligations="1" if paid else "0",human_minutes=1+i%5,receipt_ids=["out-"+uid]))
        exposures.append(dict(unit_id=uid,complete=True,receipt_ids=["history-"+uid],events=[
            dict(event_id="event-"+uid,arm=arm,status="EXPOSURE_CONFIRMED",occurred_at=AT,receipt_ids=["ev-"+uid])]))
    if mode=="order_missing_exposure":exposures=exposures[:-1]
    if mode=="swapped":exposures[0]["events"][0]["arm"]="variant" if exposures[0]["events"][0]["arm"]=="control" else "control"
    if mode=="option_cross_reference":exposures[1]["events"][0]["receipt_ids"]=outcomes[0]["receipt_ids"]
    if mode=="new_roster_missing_outcome":outcomes=outcomes[:-1]
    g3=dict(project_id="fixture-project-"+label,bindings=[])
    return (packet,exp,cohort,g3,[],[],[],[],outcomes),exposures,secret,prop["design"]


def _separate(args,exposures,secret):
    """Competent existing G3 review + exact standalone allocation reviewer.

    Caller must assemble links and combined hold explicitly. All existing
    task scopes are retained; no redundant retrieval or naive rescan.
    """
    packet,exp,cohort=args[:3]
    g3=review_g3_cohort_evidence(*args,include_paired_diagnostics=True,exposure_records=exposures)
    a=review_recorded_assignment(packet,secret["commitment"],secret["seed_hex"],
                                secret["expected_commitment_fingerprint"],exp,cohort)
    population={u["unit_id"] for u in a["unit_reviews"]}
    links={t["task_id"]:(t["reason"],_fingerprint(t["scope"]),
          frozenset([t["scope"]["unit_id"]]) if "unit_id" in t["scope"] else frozenset(population))
           for t in a["review_tasks"]}
    route=g3["review_route"]
    if route!="RECONCILE_CROSS_SOURCE_CONTRADICTIONS" and not a["assignment_content_matches"]:
        route="RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES"
    return g3,a,links,route,None if not a["assignment_content_matches"] else g3["conditional_comparison"]


def _joined(args,exposures,secret):
    return review_g3_cohort_evidence(*args,include_paired_diagnostics=True,
                                     exposure_records=exposures,allocation_context=secret)


def _check(spec,args,exposures,secret,original,base,candidate):
    label,_,_,_,n,mode=spec
    g3,allocation,links,route,comparison=base
    actual_links={t["scope"]["original_allocation_task_id"]:(t["scope"]["reason"],
        t["scope"]["original_scope_fingerprint"],frozenset(t["consumer_unit_ids"]))
        for t in candidate["review_tasks"] if "original_allocation_task_id" in t["scope"]}
    expected_members={u["unit_id"] for u in original["assignments"]}|{u["unit_id"] for u in args[2]["assignments"]}
    observed_members={u["unit_id"] for u in candidate["allocation_review"]["unit_reviews"]}
    # Predeclared independent oracle, not derived from either implementation.
    expected_material={"exact":0,"order_missing_exposure":0,"swapped":2*n,
                       "option_cross_reference":0,"new_roster_missing_outcome":4}[mode]
    expected_route={"exact":"INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED",
                    "order_missing_exposure":"INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED",
                    "swapped":"RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES",
                    "option_cross_reference":"RECONCILE_CROSS_SOURCE_CONTRADICTIONS",
                    "new_roster_missing_outcome":"RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES"}[mode]
    assert candidate["allocation_review"]==allocation
    assert route==candidate["review_route"]==expected_route
    assert comparison==candidate["conditional_comparison"]
    assert candidate["review_tasks"][:len(g3["review_tasks"])]==g3["review_tasks"]
    assert actual_links==links
    assert len(candidate["review_tasks"])==len(g3["review_tasks"])+len(links)
    assert (comparison is not None)==(mode in ("exact","order_missing_exposure"))
    assert observed_members==expected_members
    assert candidate["allocation_review"]["material_unit_difference_count"]==expected_material
    assert candidate["allocation_review"]["assignment_content_matches"]==(mode in ("exact","order_missing_exposure"))
    for key in ("record_review","source_requests","exposure_review","exposure_receipt_reference_reviews"):
        assert candidate[key]==g3[key]
    assert sum(a["eligible_count"] for a in candidate["exposure_review"]["arms"].values())==2*n
    assert not candidate["best_proven"] and not candidate["execution_authorized"]
    assert not candidate["actual_receipts_authenticated"] and SEED not in str(candidate)
    return dict(case=label,mode=mode,declared_recorded_units=2*n,union_units=len(expected_members),
                original_review_tasks=len(links),material_unit_differences=expected_material,
                material_option_differences=len(allocation["option_differences"]),
                exact_comparison_parity=True,exact_task_scope_parity=True,exact_denominator_parity=True,
                baseline_caller_review_invocations=2,integrated_caller_review_invocations=1,
                baseline_caller_task_links=len(links),integrated_caller_task_links=0,
                source_calls=0,consolidated_comparison_present=comparison is not None,
                review_route=route)


def evaluate(repeats=5):
    if type(repeats) is not int or repeats<1 or repeats>25:
        raise ValueError("bounded explicit repeat count required")
    results=[]
    for spec in CASES:
        args,exposures,secret,original=_case(spec)
        b=_separate(args,exposures,secret);c=_joined(args,exposures,secret)
        result=_check(spec,args,exposures,secret,original,b,c)
        times={"baseline":[],"integrated":[]}
        # Alternating order, one warm-up already executed per route. Local
        # wall clock only; baseline includes caller link assembly, integrated
        # includes actual task routing. No human-time claim.
        for i in range(repeats):
            funcs=(("baseline",_separate),("integrated",_joined))
            for name,fn in funcs if i%2==0 else funcs[::-1]:
                start=perf_counter_ns();fn(args,exposures,secret);times[name].append(perf_counter_ns()-start)
        result["local_wall_ns_samples"]=times
        result["median_local_wall_ns"]={k:median(v) for k,v in times.items()}
        results.append(result)
    return dict(protocol="goal5_synthetic_joined_cohort_review_benchmark_v1",repeats=repeats,
        cases=results,exact_parity_cases=len(results),
        totals={k:sum(r[k] for r in results) for k in ("declared_recorded_units","union_units","original_review_tasks",
            "baseline_caller_review_invocations","integrated_caller_review_invocations",
            "baseline_caller_task_links","integrated_caller_task_links","source_calls")},
        limitations="Controlled offline supplied fixtures only. Baseline is capable and cache-free because no sources are fetched. "
                    "Invocation and caller link counts measure orchestration, not avoided reviewer reasoning or research calls; "
                    "local timings are noisy and do not measure human time, live demand or real-world economic improvement.",
        actual_superiority_proven=False,execution_authorized=False)


if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
