"""Offline fixed-seed allocation comparison; no source discovery or authority."""
from itertools import combinations
from statistics import median
from time import perf_counter, process_time
import json

from execution_workbench_queries import plan
from test_execution_workbench_refined_query_coverage import (
    BASELINE, REFINED, heldout_cases, fixture, required, score, chosen,
)


def run():
    rows=[]
    for case in heldout_cases():
        q,a,s,b=fixture(case);req=required(q)
        options=dict(max_queries=b,anchors=a,skip_associations=s)
        # Alternate evaluation order; repeat public planning, not just solver.
        wall={BASELINE:[],REFINED:[]};cpu={BASELINE:[],REFINED:[]};plans={}
        for i in range(5):
            for policy in ((BASELINE,REFINED) if i%2==0 else (REFINED,BASELINE)):
                t,c=perf_counter(),process_time()
                p=plan(q,query_policy=policy,**options)
                wall[policy].append(perf_counter()-t);cpu[policy].append(process_time()-c)
                if policy in plans and p!=plans[policy]:raise AssertionError("non-deterministic allocation")
                plans[policy]=p
        full=plan(q,max_queries=36,anchors=a,skip_associations=s)
        # Independent exhaustive oracle: sets, not implementation bitmasks.
        memberships=[chosen([g]) for g in full["queries"]]
        tiers=[[v for p,v in req.values() if p==tier] for tier in ("BLOCKING","MATERIAL","LATER")]
        def oracle_score(indices):
            covered=set().union(*(memberships[i] for i in indices))
            return tuple(v for sets in tiers for v in (
                sum(r<=covered for r in sets),sum(bool(r&covered) for r in sets),sum(len(r&covered) for r in sets)))
        optimum=max(oracle_score(indices) for indices in combinations(range(len(memberships)),min(b,len(memberships))))
        old,new=(plans[p] for p in (BASELINE,REFINED))
        before,after=(score(p["queries"],req) for p in (old,new))
        assert before<=after<=optimum
        for p in (old,new):
            deferred={(x["task_id"],x["alternative"]) for x in p["deferred_associations"]}
            assert chosen(p["queries"])|deferred==set().union(*(v for _,v in req.values()))
            assert not chosen(p["queries"])&deferred
            assert len(p["queries"])==b and not p["execution_authorized"]
        rows.append(dict(case=case[0],synthetic_scope=case[1],baseline_score=before,refined_score=after,
            exhaustive_oracle_score=optimum,planned_queries_each=b,eligible_phrase_groups=len(memberships),
            unique_associations_before=len(chosen(old["queries"])),unique_associations_after=len(chosen(new["queries"])),
            baseline_median_wall_ms=round(median(wall[BASELINE])*1000,3),
            refined_median_wall_ms=round(median(wall[REFINED])*1000,3),
            baseline_median_cpu_ms=round(median(cpu[BASELINE])*1000,3),
            refined_median_cpu_ms=round(median(cpu[REFINED])*1000,3),
            refinement=new["query_allocation"]["refinement"]))
    return dict(protocol="goal5_refined_query_offline_benchmark_v1",fixture_seed=193,fixture_count=len(rows),
        baseline=BASELINE,refined=REFINED,repetitions_per_policy=5,
        score_improved=sum(r["refined_score"]>r["baseline_score"] for r in rows),
        score_regressed=sum(r["refined_score"]<r["baseline_score"] for r in rows),
        baseline_complete=sum(sum(r["baseline_score"][::3]) for r in rows),
        refined_complete=sum(sum(r["refined_score"][::3]) for r in rows),
        baseline_exact_matches=sum(r["baseline_score"]==r["exhaustive_oracle_score"] for r in rows),
        refined_exact_matches=sum(r["refined_score"]==r["exhaustive_oracle_score"] for r in rows),
        planned_queries_per_policy=sum(r["planned_queries_each"] for r in rows),
        actual_provider_calls=0,
        baseline_median_wall_ms=round(median(r["baseline_median_wall_ms"] for r in rows),3),
        refined_median_wall_ms=round(median(r["refined_median_wall_ms"] for r in rows),3),
        baseline_median_cpu_ms=round(median(r["baseline_median_cpu_ms"] for r in rows),3),
        refined_median_cpu_ms=round(median(r["refined_median_cpu_ms"] for r in rows),3),
        limitation="Synthetic incidence only; no semantic accuracy, buyer demand, research-time savings or commercial outcomes established. Priority lexicographic gains can trade lower-priority breadth/depth for complete named-task transport.",
        cases=rows)


if __name__=="__main__":print(json.dumps(run(),indent=2,sort_keys=True))
