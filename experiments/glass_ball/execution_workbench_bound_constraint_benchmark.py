"""Fixed synthetic whole-line bound threshold coverage vs existing scalar priority."""
from random import Random
from statistics import median
from time import perf_counter,process_time
import json

from execution_workbench_bound_constraints import diagnose
from execution_workbench_priority_value import prioritize
from test_execution_workbench_bound_constraints import case,terms,BASIS,BASIS_TIME,BASIS_DAYS,by_alt
from test_execution_workbench_sources import A,B


def run():
    rng=Random(61217);rows=[]
    fixture_mechanisms=(("Synthetic recurring charge",BASIS),("Synthetic human time",BASIS_TIME),("Synthetic fulfillment lead time",BASIS_DAYS))
    for i in range(24):
        label,basis=fixture_mechanisms[i%3];suffix=terms(basis)
        op=rng.choice(("AT_MOST","AT_LEAST"));threshold=rng.randrange(3,20)
        phrases=[];bodies=[];expected=[]
        for j in range(2):
            relation=rng.choice(("UPPER","LOWER"));amount=threshold+rng.randrange(-3,4)
            phrase=("at most" if relation=="UPPER" else "at least")+f" {amount} "+suffix
            # Freeze adversarial controls as distinct source-body fixtures.
            mode=(i*2+j)%8
            if mode==0:body="not "+phrase
            elif mode==1:body=phrase+" or more"
            elif mode==2:body=phrase+"\nnot "+phrase
            elif mode==3:
                phrase="approximately "+str(amount)+" "+suffix;body=phrase
            else:body="Fixture term line\n"+phrase+"\nEnd of fixture"
            phrases.append(phrase);bodies.append(body)
            if mode<4:status="UNKNOWN"
            elif op=="AT_MOST":
                status=("CONDITIONAL_BOUND_SATISFACTION" if relation=="UPPER" and amount<=threshold else
                        "CONDITIONAL_BOUND_BREACH" if relation=="LOWER" and amount>threshold else "UNKNOWN")
            else:
                status=("CONDITIONAL_BOUND_SATISFACTION" if relation=="LOWER" and amount>=threshold else
                        "CONDITIONAL_BOUND_BREACH" if relation=="UPPER" and amount<threshold else "UNKNOWN")
            expected.append(status)
        args=case(*phrases,basis,op,str(threshold),raw_bodies={A:bodies[0],B:bodies[1]})
        outputs={};wall={False:[],True:[]};cpu={False:[],True:[]}
        for j in range(5):
            for bound in ((False,True) if j%2==0 else (True,False)):
                t,c=perf_counter(),process_time();out=(diagnose if bound else prioritize)(*args)
                wall[bound].append((perf_counter()-t)*1000);cpu[bound].append((process_time()-c)*1000)
                assert bound not in outputs or outputs[bound]==out
                outputs[bound]=out
        before=outputs[False];after=outputs[True];cells=by_alt(after)
        actual=[cells[a]["constraint_tests"][0]["status"] for a in ("Owned","Authorized brokerage")]
        assert actual==expected and before==after["scalar_priority"]
        assert all(t["status"]=="UNKNOWN" for r in before["queue"] for t in r["constraint_tests"])
        assert before["numeric_comparison"]["comparisons"][0]["differences"]==[]
        assert not after["execution_authorized"] and not after["best_proven"]
        rows.append(dict(case=i,synthetic_scope=label,basis=basis,operator=op,threshold=threshold,
            expected=expected,actual=actual,old_decisive_count=0,new_decisive_count=sum(s!="UNKNOWN" for s in actual),
            baseline_median_wall_ms=round(median(wall[False]),3),bound_median_wall_ms=round(median(wall[True]),3),
            baseline_median_cpu_ms=round(median(cpu[False]),3),bound_median_cpu_ms=round(median(cpu[True]),3)))
    return dict(protocol="goal5_bound_constraint_offline_benchmark_v1",seed=61217,repeats=5,fixture_cases=len(rows),
        exact_expected_cell_matches=sum(len(r["expected"]) for r in rows),
        old_decisive_count=sum(r["old_decisive_count"] for r in rows),new_decisive_count=sum(r["new_decisive_count"] for r in rows),
        expected_unknowns=sum(s=="UNKNOWN" for r in rows for s in r["expected"]),
        baseline_median_case_wall_ms=round(median(r["baseline_median_wall_ms"] for r in rows),3),
        bound_median_case_wall_ms=round(median(r["bound_median_wall_ms"] for r in rows),3),
        baseline_median_case_cpu_ms=round(median(r["baseline_median_cpu_ms"] for r in rows),3),
        bound_median_case_cpu_ms=round(median(r["bound_median_cpu_ms"] for r in rows),3),
        actual_provider_calls=0,cases=rows,
        limitation="Synthetic captured/reviewed bodies and conditional lexical bounds only. Exact scalar path intentionally does not reinterpret bounds; its full worklist is preserved. No source relevance, semantic applicability, actual costs, avoided external research, cash or commercial improvement established.")


if __name__=="__main__":print(json.dumps(run(),indent=2,sort_keys=True))
