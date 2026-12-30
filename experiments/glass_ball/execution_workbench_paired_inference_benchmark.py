"""Fixed synthetic conditional tail arithmetic comparison against Gray-code enumeration."""
from math import comb
from random import Random
from statistics import median
from time import perf_counter,process_time
import json

from execution_workbench_paired_inference import _mitm,_grouped_dp


def gray_reference(deltas):
    """Competent exact O(2^n) traversal: flip only one sign per state."""
    weights=[abs(d) for d in deltas if d]
    observed=sum(deltas);total=-sum(weights);absolute=abs(observed)
    upper=int(total>=observed);two=int(abs(total)>=absolute);previous=0
    for i in range(1,1<<len(weights)):
        gray=i^(i>>1);changed=gray^previous;k=changed.bit_length()-1
        total+=2*weights[k] if gray&changed else -2*weights[k]
        upper+=total>=observed;two+=abs(total)>=absolute;previous=gray
    return upper,two,1<<len(weights)


def run():
    rng=Random(62019);cases=[]
    shapes=("Synthetic service unit cost","Synthetic order fulfillment cost","Synthetic subscription payment delta")
    for i in range(15):
        n=8+2*(i%5);deltas=[rng.randrange(-500,501) for _ in range(n)]
        if i%3==0:deltas=[0 if j%4==0 else v for j,v in enumerate(deltas)]
        if i%3==1:deltas=[(-1 if j%3==0 else 1)*(100+j%3) for j in range(n)]
        # Six-decimal integer micro-units. All signs, including adverse and
        # zero observations, are pre-generated; not actual commercial data.
        weights=[abs(d) for d in deltas if d];observed=sum(deltas)
        times={False:[],True:[]};cpu={False:[],True:[]};outputs={}
        for j in range(5):
            for refined in ((False,True) if j%2==0 else (True,False)):
                t,c=perf_counter(),process_time()
                if refined:
                    u,v,m=_mitm(weights,observed);out=(u,v,1<<len(weights))
                else:out=gray_reference(deltas)
                times[refined].append((perf_counter()-t)*1000);cpu[refined].append((process_time()-c)*1000)
                assert refined not in outputs or outputs[refined]==out
                outputs[refined]=out
        assert outputs[False]==outputs[True]
        cases.append(dict(fixture=i,scope=shapes[i%3],deltas_micro_units=deltas,
            upper=str(outputs[True][0]),two_sided=str(outputs[True][1]),assignments=str(outputs[True][2]),
            reference_full_assignments=outputs[False][2],mitm_sign_sums=m["left_sign_sums"]+m["right_sign_sums"],
            reference_median_wall_ms=round(median(times[False]),3),mitm_median_wall_ms=round(median(times[True]),3),
            reference_median_cpu_ms=round(median(cpu[False]),3),mitm_median_cpu_ms=round(median(cpu[True]),3)))
    large=[]
    for n in (80,128,300):
        weights=[10]*n;observed=0 if n==128 else 10*(n-2)
        upper,two,meta=_grouped_dp(weights,observed)
        upper_ref=sum(comb(n,k) for k in range(n+1) if (2*k-n)*10>=observed)
        two_ref=sum(comb(n,k) for k in range(n+1) if abs((2*k-n)*10)>=abs(observed))
        assert (upper,two)==(upper_ref,two_ref)
        large.append(dict(nonzero_count=n,upper=str(upper),two_sided=str(two),assignments=str(1<<n),computation=meta))
    u,v,cap=_grouped_dp([2**i for i in range(38)],sum(2**i for i in range(38)))
    assert u is None and v is None
    return dict(protocol="goal5_paired_inference_offline_benchmark_v1",seed=62019,repeats_per_algorithm=5,
        fixture_count=len(cases),exact_reference_matches=len(cases),reference_full_assignments=sum(r["reference_full_assignments"] for r in cases),
        mitm_materialized_sign_sums=sum(r["mitm_sign_sums"] for r in cases),
        reference_median_case_wall_ms=round(median(r["reference_median_wall_ms"] for r in cases),3),
        mitm_median_case_wall_ms=round(median(r["mitm_median_wall_ms"] for r in cases),3),
        reference_median_case_cpu_ms=round(median(r["reference_median_cpu_ms"] for r in cases),3),
        mitm_median_case_cpu_ms=round(median(r["mitm_median_cpu_ms"] for r in cases),3),
        large_grouped_binomial_controls=large,dispersed_capacity_hold=cap,
        case_results=cases,limitation="Conditional hypothetical fair-sign-flip arithmetic on fixed synthetic deltas only; solver timing excludes allocation/outcome replay and is not research latency, actual experiment validity, statistical significance or commercial superiority.")


if __name__=="__main__":print(json.dumps(run(),indent=2,sort_keys=True))
