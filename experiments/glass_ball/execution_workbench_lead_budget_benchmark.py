"""Synthetic constrained retrieval allocation against an exact small oracle.

All lead matrices are controlled, no provider/page fetches. Coverage counts
returned lead associations, not actual relevant evidence or buyer outcomes.
"""
import argparse
from itertools import combinations
import json
from statistics import median
from time import perf_counter_ns,process_time_ns

from execution_workbench import build
from execution_workbench_queries import plan,search,route,route_coverage,route_bounded_coverage


def _case(name,business,buyer,offer,rows,budget,blocker=False,extra=0):
    req=dict(origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={},findings=[],
        scope=dict(plan_id=business,business=business,buyer=buyer,offer=offer,geography="Fixture geography",
                  channel="Fixture channel",fulfillment="Fixture fulfillment",payment="Fixture payment",objective="Fixture only"))
    req["supplemental"]=[dict(key="decision_"+str(i),lever="permissions",priority="BLOCKING" if blocker and i==0 else "MATERIAL",
        depends_on=[],question="Fixture rule "+str(i),alternatives=[],decision="Compare exact fixture prerequisite "+str(i),
        evidence_needed="Primary fixture terms") for i in range(extra)]
    anchors=[dict(task_id=t["task_id"],alternative=None,scope_anchor=business,alternative_anchor=None,intent=t["question"])
             for t in build(req)["next_tasks"] if "key" in t]
    qp=plan(req,max_queries=36,anchors=anchors)
    if len(qp["queries"])!=len(rows) or any(len(q["associations"])!=1 for q in qp["queries"]):
        raise AssertionError("predeclared matrix must map to distinct fixture questions")
    return req,qp,name,rows,budget


def fixtures():
    return [
        _case("unique","Fixture aftercare membership","Contractors","Repair access",[["a","b","c"],["d","e"],["f","g"]],3),
        _case("shared","Fixture material exchange","Fabricators","Matched stock",[["a","shared"],["b","shared"],["c","shared"]],1),
        _case("blocking","Fixture administrative service","Office teams","Record preparation",[["binding"],["common"],["common"],["common"]],1,blocker=True,extra=1),
        _case("greedy trap","Fixture calibration coordination","Inspection teams","Coordination",[["x","a"],["x","a"],["x","b"],["x","b"],["a"],["b"]],2,extra=3),
    ]


class Reader:
    def __init__(self,rows):self.rows=iter(rows)
    def search(self,item):
        return [dict(kind="web",url="https://fixture.example/"+x) for x in next(self.rows)]


def _oracle(rows,tiers,budget):
    """Exact independent enumeration of tiny fixture matrix combinations."""
    urls=sorted(set(x for row in rows for x in row))
    best=(-1,-1,-1);best_n=None
    for n in range(min(budget,len(urls))+1):
        for group in combinations(urls,n):
            score=tuple(sum(t==tier and bool(set(row)&set(group)) for row,t in zip(rows,tiers)) for tier in range(3))
            if score>best or score==best and n<best_n:best=score;best_n=n
    return best,best_n


def evaluate(repeats=7):
    if type(repeats) is not int or not 1<=repeats<=50:raise ValueError("bounded repeat count required")
    results=[]
    for request,qp,name,rows,budget in fixtures():
        sr=search(request,qp,reader=Reader(rows))
        ids={t["task_id"]:t for t in qp["workbench"]["next_tasks"]}
        tiers=[("BLOCKING","MATERIAL","LATER").index(ids[q["associations"][0]["task_id"]].get("priority","MATERIAL")) for q in qp["queries"]]
        oracle,oracle_reads=_oracle(rows,tiers,budget)
        vals={"ordered":[],"coverage":[],"bounded":[]};cpus={"ordered":[],"coverage":[],"bounded":[]}
        for j in range(repeats):
            arms=[("ordered",route),("coverage",route_coverage),("bounded",route_bounded_coverage)]
            for label,fn in arms[j%3:]+arms[:j%3]:
                t=perf_counter_ns();c=process_time_ns()
                out=fn(request,qp,sr,max_urls_per_association=3,max_unique_urls=budget)
                vals[label].append((perf_counter_ns()-t,out));cpus[label].append(process_time_ns()-c)
        def stats(label):
            r=vals[label][-1][1]
            covered={d["task_id"] for d in r["directives"]}
            counts=[sum(tier==j and q["associations"][0]["task_id"] in covered for tier,q in zip(tiers,qp["queries"])) for j in range(3)]
            if r["unique_urls"]>budget or len(r["lead_routing"])!=len(rows) or tuple(counts)>oracle:
                raise AssertionError("route exceeded fixture constraints")
            return dict(covered=sum(counts),priority_coverage=counts,unique_reads=r["unique_urls"],
                remaining_uncovered=len(rows)-sum(counts),median_wall_ns=int(median(t for t,_ in vals[label])),median_cpu_ns=int(median(cpus[label])))
        results.append(dict(fixture=name,eligible_associations=len(rows),max_unique_urls=budget,
            ordered=stats("ordered"),coverage=stats("coverage"),bounded=stats("bounded"),oracle=dict(covered=sum(oracle),priority_coverage=oracle,unique_reads=oracle_reads)))
    return dict(protocol="goal5_synthetic_lead_budget_fixture_v2",origin="FIXTURE",repeats=repeats,cases=results,
        aggregate={k:sum(r[k]["covered"] for r in results) for k in ("ordered","coverage","bounded","oracle")},
        provider_calls=0,real_world_improvement_proven=False,execution_authorized=False,
        limitation="Tiny exact oracle enumerates controlled candidate subsets with lexicographic explicit priority. Coverage is a returned safe lead, not primary evidence or relevance; no live research or human effort.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--repeats",type=int,default=7)
    print(json.dumps(evaluate(p.parse_args().repeats),indent=2,sort_keys=True))
