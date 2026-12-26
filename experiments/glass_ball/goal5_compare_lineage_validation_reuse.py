"""Reproduce the controlled comparison with exact parent module supplied locally."""
import argparse,importlib.util,json,hashlib
from pathlib import Path
from statistics import median
from unittest.mock import patch
import execution_workbench_gb1_lineage_benchmark as b
import execution_workbench_gb1_resolution as new

def evaluate(previous_module,repeats=7):
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded repeats required")
    prior=Path(previous_module)
    spec=importlib.util.spec_from_file_location("old_g5_resolution",prior);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    rows=[]
    with patch.object(b.queries,"datetime",b.Frozen),patch.object(b.sources,"datetime",b.Frozen):
        for name,previous,current,first,second in b.load():
            archive,rounds,links=b.setup(previous,current,first,second)
            timings={"prior":[],"optimized":[]};counts={}
            for i in range(repeats):
                out={}
                for arm,module in ([("prior",old),("optimized",new)] if i%2==0 else [("optimized",new),("prior",old)]):
                    with patch.object(b,"index_resolution_completions",module.index_resolution_completions),patch.object(module,"_validate",wraps=module._validate) as v:
                        out[arm],m=b.run_arm("index",archive,rounds,links,current)
                        timings[arm].append(m.pop("cpu_ns"));m["exact_resolution_validations"]=v.call_count
                        if arm in counts:assert counts[arm]==m
                        counts[arm]=m
                assert out["prior"]==out["optimized"]
            assert counts["prior"]["exact_resolution_validations"]==5 and counts["optimized"]["exact_resolution_validations"]==3
            rows.append(dict(case=name,counts=counts,median_cpu_ns={arm:int(median(v)) for arm,v in timings.items()},identical_lineage_projection=True))
    return dict(protocol="goal5_controlled_lineage_validation_reuse_v1",origin="FIXTURE",prior_commit="12eae4f79a0435a9102653752d371911087db734",prior_module_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),optimized_module_sha256=hashlib.sha256(Path(new.__file__).read_bytes()).hexdigest(),repeats=repeats,cases=rows,totals={a:{k:sum(x["counts"][a][k] for x in rows) for k in rows[0]["counts"][a]} for a in ("prior","optimized")},sum_case_median_cpu_ns={a:sum(x["median_cpu_ns"][a] for x in rows) for a in ("prior","optimized")},real_world_improvement_proven=False,external_provider_calls=0,limitation="Same previously used controlled fixtures. Same inputs and projected lineage; CPU local workload only. No real research or commercial outcome. Full recompletion has stronger exact-round assurance.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("exact_parent_module");p.add_argument("--repeats",type=int,default=7);ns=p.parse_args()
    print(json.dumps(evaluate(ns.exact_parent_module,ns.repeats),indent=2,sort_keys=True))
