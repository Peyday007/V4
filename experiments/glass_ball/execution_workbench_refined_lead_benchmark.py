"""Fixed offline returned-lead coverage comparison; no source calls."""
from itertools import combinations
from statistics import median
from time import perf_counter, process_time
import json

from test_execution_workbench_refined_lead_coverage import heldout_cases, allocate, TIERS


def oracle(c):
    # Independent set-based exhaustive feasible URL subsets. At 36 review
    # slots, complete smallest fully available groups before first touches.
    sets=[[(t, {i for i,(tid,_) in enumerate(c["pairs"]) if tid==t})
           for t,v in c["tasks"].items() if v["priority"]==tier] for tier in TIERS]
    memberships={u:{i for i,row in enumerate(c["values"]) if u in row}
                 for u in set().union(*map(set,c["values"]))}
    cached=sorted(memberships.keys()&c["cached"]);fresh=sorted(memberships.keys()-c["cached"])
    def score(group):
        covered=set().union(*(memberships[u] for u in group))
        left=36;out=[]
        for tasks in sets:
            available=[(len(rows),len(rows&covered)) for _,rows in tasks if rows&covered]
            full=sorted(n for n,k in available if n==k)
            completed=used=0
            for n in full:
                if used+n>left:break
                used+=n;completed+=1
            touched=completed+min(left-used,len(available)-completed)
            depth=min(left,sum(k for _,k in available))
            out.extend((completed,touched,depth));left-=depth
        return tuple(out)
    best=None;count=0
    for a in range(min(c["budget"],len(cached))+1):
        for cg in combinations(cached,a):
            for b in range(min(c["budget"]-a,c["fresh"],len(fresh))+1):
                for fg in combinations(fresh,b):
                    rank=(score(cg+fg),-b,-a-b)
                    count+=1
                    if best is None or rank>best:best=rank
    return best,count


def run():
    rows=[]
    for c in heldout_cases():
        timings={False:[],True:[]};cpus={False:[],True:[]};results={}
        for i in range(5):
            for refine in (False,True) if i%2==0 else (True,False):
                t,p=perf_counter(),process_time();result=allocate(c,refine)
                timings[refine].append((perf_counter()-t)*1000)
                cpus[refine].append((process_time()-p)*1000)
                assert refine not in results or result==results[refine]
                results[refine]=result
        _,old,old_opt=results[False];_,new,new_opt=results[True]
        before,after=tuple(old["priority_complete_score"]),tuple(new["priority_complete_score"])
        optimum,count=oracle(c)
        assert before<=after<=optimum[0]
        rows.append(dict(case=c["case"],synthetic_scope=c["scope"],baseline_score=before,refined_score=after,
            exhaustive_optimum_score=optimum[0],exhaustive_subsets=count,
            baseline_read_budget=old["read_budget"],refined_read_budget=new["read_budget"],
            baseline_median_wall_ms=round(median(timings[False]),3),refined_median_wall_ms=round(median(timings[True]),3),
            baseline_median_cpu_ms=round(median(cpus[False]),3),refined_median_cpu_ms=round(median(cpus[True]),3),
            baseline_association_links=old["selected_association_links"],refined_association_links=new["selected_association_links"],
            refinement=new_opt["refinement"]))
    return dict(protocol="goal5_refined_lead_offline_benchmark_v1",seed=971,cases=len(rows),repetitions=5,
        score_improved=sum(r["refined_score"]>r["baseline_score"] for r in rows),
        score_regressed=sum(r["refined_score"]<r["baseline_score"] for r in rows),
        baseline_complete=sum(sum(r["baseline_score"][::3]) for r in rows),
        refined_complete=sum(sum(r["refined_score"][::3]) for r in rows),
        baseline_optimum_score_matches=sum(r["baseline_score"]==r["exhaustive_optimum_score"] for r in rows),
        refined_optimum_score_matches=sum(r["refined_score"]==r["exhaustive_optimum_score"] for r in rows),
        baseline_selected_unique=sum(r["baseline_read_budget"]["total_urls"] for r in rows),
        refined_selected_unique=sum(r["refined_read_budget"]["total_urls"] for r in rows),
        baseline_selected_fresh=sum(r["baseline_read_budget"]["fresh_urls"] for r in rows),
        refined_selected_fresh=sum(r["refined_read_budget"]["fresh_urls"] for r in rows),
        baseline_median_wall_ms=round(median(r["baseline_median_wall_ms"] for r in rows),3),
        refined_median_wall_ms=round(median(r["refined_median_wall_ms"] for r in rows),3),
        baseline_median_cpu_ms=round(median(r["baseline_median_cpu_ms"] for r in rows),3),
        refined_median_cpu_ms=round(median(r["refined_median_cpu_ms"] for r in rows),3),
        actual_source_calls=0,
        limitation="Synthetic returned-lead incidence only, allocator timing not research latency. Higher priority completion may trade lower-priority depth and additional fresh reads within supplied ceilings. No source truth, semantic relevance, real outcome or commercial superiority established.",
        case_results=rows)


if __name__=="__main__":print(json.dumps(run(),sort_keys=True,indent=2))
