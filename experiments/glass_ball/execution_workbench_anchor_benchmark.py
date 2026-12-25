"""Held-out synthetic literal-anchor coverage, without search or semantic claims.

The competent reference is an explicit predeclared reviewer-selected set of
literal anchors. Options count as matched only when identical to the fixture
reference, not because a model says they are good. Nonmatches are review work,
not proven irrelevant. No provider calls or actual opportunity evaluation.
"""
import argparse
import json
from statistics import median
from time import perf_counter_ns,process_time_ns

from execution_workbench import build
from execution_workbench_queries import plan,suggest_anchors,suggest_anchor_components


def _task(key,question,evidence="Primary terms",alternatives=None):
    return dict(key=key,lever="permissions",priority="BLOCKING",depends_on=[],question=question,
        alternatives=alternatives or [],decision="Resolve only the exact fixture question",evidence_needed=evidence)


def _fixture(business,buyer,offer,tasks,reference):
    return dict(request=dict(origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={},findings=[],
        scope=dict(plan_id=business,business=business,buyer=buyer,offer=offer,geography="Fixture geography",
                   channel="Fixture channel",fulfillment="Fixture fulfillment",payment="Fixture payment",objective="Fixture only"),
        supplemental=tasks),reference=reference)


def fixtures():
    direct="Supplier-approved direct remittance under the fully documented authorized fixture settlement process"
    escrow="Escrow-managed intermediary remittance under the fully documented authorized fixture settlement process"
    return [
        _fixture("Synthetic industrial calibration and documented periodic equipment inspection services for regulated facilities",
            "Industrial operators","Calibration service",[
                _task("record_retention","Calibration record retention"),
                _task("certificate_acceptance","Calibration certificate acceptance")],
            [("record_retention",None,"Calibration service",None,"Calibration record retention"),
             ("certificate_acceptance",None,"Calibration service",None,"Calibration certificate acceptance")]),
        _fixture("Fixture spare parts","Maintenance depots","Replacement couplings",[
                _task("return_rule","Defective coupling return window"),
                _task("access_rule","Independent reseller access rule")],
            [("return_rule",None,"Fixture spare parts",None,"Defective coupling return window"),
             ("access_rule",None,"Fixture spare parts",None,"Independent reseller access rule")]),
        _fixture("Fixture document delivery","Records teams","Document delivery",[
                _task("settlement","Payout release timing",alternatives=[direct,escrow])],
            [("settlement",direct,"Document delivery","direct remittance","Payout release timing"),
             ("settlement",escrow,"Document delivery","intermediary remittance","Payout release timing")]),
        _fixture("Synthetic accessibility report generation and remediation evidence preparation for a narrowly defined instructional fixture",
            "Administrative teams","Accessibility report",[
                _task("approval","Determine whether manual acceptance evidence is necessary before a supplier-approved report can be treated as accepted after the final delivery review"),
                _task("revision","Determine whether revision liability continues after the stated acceptance period ends even when a buyer has not approved the delivery record")],
            [("approval",None,"Accessibility report",None,"manual acceptance evidence"),
             ("revision",None,"Accessibility report",None,"revision liability")])
    ]


def _expected(f):
    tasks={t.get("key"):t["task_id"] for t in build(f["request"])["next_tasks"]}
    return [dict(task_id=tasks[key],alternative=alt,scope_anchor=scope,alternative_anchor=aa,intent=intent)
            for key,alt,scope,aa,intent in f["reference"]]


def _pairs(qp):
    return {(a["task_id"],a["alternative"]) for q in qp["queries"] for a in q["associations"]}


def _distinct(qp,keys):
    return sum(1 for q in qp["queries"] if any((a["task_id"],a["alternative"]) in keys for a in q["associations"]))


def evaluate(repeats=7):
    if type(repeats) is not int or not 1<=repeats<=50:raise ValueError("bounded positive repetitions required")
    rows=[]
    for f in fixtures():
        request=f["request"];reference=_expected(f);keys={(a["task_id"],a["alternative"]) for a in reference}
        qp=plan(request,max_queries=36)
        rtime=[];stime=[];rcpu=[];scpu=[]
        for i in range(repeats):
            for name in ("reference","suggest") if i%2==0 else ("suggest","reference"):
                start=perf_counter_ns();cpu=process_time_ns()
                if name=="reference":
                    baseline=plan(request,max_queries=36,anchors=reference)
                    rtime.append(perf_counter_ns()-start);rcpu.append(process_time_ns()-cpu)
                else:
                    proposals=suggest_anchors(request,qp)
                    candidates=[o["anchor"] for a in proposals["associations"] for o in a["options"]
                                if (a["task_id"],a["alternative"]) in keys]
                    approved=[a for a in reference if a in candidates]
                    # Only explicitly approved fixture anchors are applied.
                    pending=[dict(task_id=k[0],alternative=k[1]) for k in sorted(keys-{(a["task_id"],a["alternative"]) for a in approved},key=str)]
                    assisted=plan(request,max_queries=36,anchors=approved,skip_associations=pending)
                    stime.append(perf_counter_ns()-start);scpu.append(process_time_ns()-cpu)
        if not keys<=_pairs(baseline) or _distinct(baseline,keys)!=len(keys):
            raise AssertionError("reference must keep every target association distinct")
        if plan(request,max_queries=36)!=qp:raise AssertionError("original receipt changed")
        rows.append(dict(fixture=request["scope"]["offer"],target_associations=len(keys),
            original_routed=len(keys&_pairs(qp)),original_distinct_phrases=_distinct(qp,keys),
            reference_routed=len(keys&_pairs(baseline)),reference_distinct_phrases=_distinct(baseline,keys),
            exact_reference_options_matched=len(approved),candidate_options_for_review=len(candidates),
            nonreference_review_options=len(candidates)-len(approved),
            assisted_routed=len(keys&_pairs(assisted)),assisted_distinct_phrases=_distinct(assisted,keys),
            explicitly_deferred_targets=len(pending),all_task_routes=len(assisted["workbench"]["tasks"]),
            reference_median_wall_ns=int(median(rtime)),assisted_median_wall_ns=int(median(stime)),
            reference_median_cpu_ns=int(median(rcpu)),assisted_median_cpu_ns=int(median(scpu))))
    keys=("target_associations","original_routed","original_distinct_phrases","reference_routed",
          "reference_distinct_phrases","exact_reference_options_matched","candidate_options_for_review",
          "nonreference_review_options","assisted_routed","assisted_distinct_phrases","explicitly_deferred_targets","all_task_routes")
    return dict(protocol="goal5_literal_anchor_fixture_v1",origin="FIXTURE",repeats=repeats,cases=rows,
        aggregate={k:sum(row[k] for row in rows) for k in keys},provider_calls=0,
        real_world_improvement_proven=False,execution_authorized=False,
        limitation="Predesignated literal reference anchors only. Nonmatching options are review burden, not proven wrong. CPU includes replay, no human research/review or actual commercial evidence.")


def evaluate_components(repeats=7):
    if type(repeats) is not int or not 1<=repeats<=50:raise ValueError("bounded positive repetitions required")
    cases=[]
    for f in fixtures():
        request=f["request"];reference=_expected(f);keys={(a["task_id"],a["alternative"]) for a in reference}
        base=plan(request,max_queries=36);cpu=[];wall=[]
        for _ in range(repeats):
            t=perf_counter_ns();c=process_time_ns()
            options=suggest_anchor_components(request,base)
            by_key={(r["task_id"],r["alternative"]):r for r in options["associations"]}
            approved=[]
            for a in reference:
                row=by_key.get((a["task_id"],a["alternative"]))
                if row and all(a[field] in {x["text"] for x in row[option]} for field,option in
                    (("scope_anchor","scope_options"),("alternative_anchor","alternative_options"),("intent","intent_options"))):
                    approved.append(a)
            deferred=[dict(task_id=k[0],alternative=k[1]) for k in sorted(keys-{(a["task_id"],a["alternative"]) for a in approved},key=str)]
            applied=plan(request,max_queries=36,anchors=approved,skip_associations=deferred)
            wall.append(perf_counter_ns()-t);cpu.append(process_time_ns()-c)
        if plan(request,max_queries=36)!=base:raise AssertionError("original receipt changed")
        cases.append(dict(fixture=request["scope"]["offer"],target_associations=len(keys),
            exact_reference_components_available=len(approved),explicitly_deferred_targets=len(deferred),assisted_routed=len(keys&_pairs(applied)),
            assisted_distinct_phrases=_distinct(applied,keys),all_task_routes=len(applied["workbench"]["tasks"]),
            component_choices_for_review=sum(len(row[k]) for k in ("scope_options","alternative_options","intent_options") for row in options["associations"] if (row["task_id"],row["alternative"]) in keys),
            median_wall_ns=int(median(wall)),median_cpu_ns=int(median(cpu))))
    metrics=("target_associations","exact_reference_components_available","explicitly_deferred_targets","assisted_routed","assisted_distinct_phrases","all_task_routes","component_choices_for_review")
    return dict(protocol="goal5_literal_anchor_components_fixture_v1",origin="FIXTURE",repeats=repeats,cases=cases,
        aggregate={k:sum(case[k] for case in cases) for k in metrics},provider_calls=0,
        real_world_improvement_proven=False,execution_authorized=False,
        limitation="Exact predeclared reference composition only; component choices are not comparable one-for-one with full compound options, and manual review effort and semantic precision are not measured.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--repeats",type=int,default=7);parser.add_argument("--components",action="store_true")
    args=parser.parse_args()
    print(json.dumps(evaluate_components(args.repeats) if args.components else evaluate(args.repeats),indent=2,sort_keys=True))
