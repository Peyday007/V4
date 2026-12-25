"""Held-out synthetic query allocation compared with a tiny exact oracle."""
import argparse
from itertools import combinations
import json
from statistics import median
from time import process_time_ns

from execution_workbench import build
from execution_workbench_queries import plan


def evaluate(repeats=7):
    if type(repeats) is not int or not 1<=repeats<=50:raise ValueError("bounded repetitions")
    output=[]
    for business,buyer,offer in [
        ("Fixture repair membership","Maintenance buyers","Repair access"),
        ("Fixture material exchange","Fabricators","Matched stock"),
        ("Fixture administrative service","Office teams","Document preparation"),
        ("Fixture inspection coordination","Inspection teams","Coordination")]:
        req=dict(origin="FIXTURE",as_of="2026-12-25T18:00:00Z",findings=[],
            scope=dict(plan_id=business,business=business,buyer=buyer,offer=offer,geography="Fixture geography",
                channel="Fixture channel",fulfillment="Fixture fulfillment",payment="Fixture payment",objective="Fixture comparison only"),
            focus=dict(buyer=dict(question="Compare buyer requirements",alternatives=["Buyer A","Buyer B","Buyer C"],decision="Select exact buyer scope")))
        all_pairs={(t["task_id"],a) for t in build(req)["next_tasks"] for a in t["alternatives"] or [None]}
        query_groups=plan(req,max_queries=36)["queries"]
        oracle=max(len({a["task_id"] for q in group for a in q["associations"]}) for group in combinations(query_groups,2))
        arms=("ORDERED","PRIORITY_TASK_COVERAGE");times={a:[] for a in arms};last={}
        for i in range(repeats):
            for arm in arms if i%2==0 else arms[::-1]:
                start=process_time_ns();out=plan(req,max_queries=2,query_policy=arm);times[arm].append(process_time_ns()-start)
                routed={(a["task_id"],a["alternative"]) for q in out["queries"] for a in q["associations"]}
                deferred={(a["task_id"],a["alternative"]) for a in out["deferred_associations"]}
                if routed&deferred or routed|deferred!=all_pairs or len(out["queries"])!=2:raise AssertionError("association lost or budget violated")
                last[arm]=dict(distinct_tasks=len({t for t,_ in routed}),associations_routed=len(routed),associations_deferred=len(deferred),
                    query_count=len(out["queries"]))
        for arm in arms:last[arm]["median_cpu_ns"]=int(median(times[arm]))
        output.append(dict(fixture=business,oracle_distinct_tasks=oracle,arms=last))
    return dict(protocol="goal5_synthetic_query_budget_benchmark_v1",origin="FIXTURE",repeats=repeats,cases=output,
        aggregate=dict(ordered=sum(c["arms"]["ORDERED"]["distinct_tasks"] for c in output),
            priority=sum(c["arms"]["PRIORITY_TASK_COVERAGE"]["distinct_tasks"] for c in output),
            oracle=sum(c["oracle_distinct_tasks"] for c in output),planned_queries_per_arm=sum(c["arms"]["ORDERED"]["query_count"] for c in output)),
        provider_calls=0,real_world_improvement_proven=False,execution_authorized=False,
        limitation="Distinct tasks with a planned phrase, not semantic quality, evidence relevance, useful actual outcomes or human time.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--repeats",type=int,default=7)
    print(json.dumps(evaluate(p.parse_args().repeats),indent=2,sort_keys=True))
