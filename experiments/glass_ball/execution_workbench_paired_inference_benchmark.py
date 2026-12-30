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


def run_practical_margin(repeats=5):
    """Whole callable versus default checked replay plus competent exact manual margin arithmetic."""
    from execution_workbench_paired_inference import diagnose,_micro_units
    from execution_intelligence import _fingerprint
    from test_execution_workbench_paired_inference import case
    from test_execution_workbench_cohort import END
    if type(repeats) is not int or not 1<=repeats<=20:
        raise ValueError("bounded repeat count")
    rng=Random(62020);reports=[]
    shapes=("SYNTHETIC_SERVICE_COST","SYNTHETIC_FULFILLMENT_COST","SYNTHETIC_SUBSCRIPTION_DELTA")
    fixtures=[([300,300,300,1,1,1],"100"),([101]*6,"100"),([100]*6,"100")]
    for i in range(12):
        n=8+2*(i%5);margin=100+i
        ds=[rng.randrange(-300,501) for _ in range(n)]
        if i%3==0:ds=[margin if j%4==0 else v for j,v in enumerate(ds)]
        if i%3==1:ds=[margin+(-1 if j%3==0 else 1)*(j%3+1) for j in range(n)]
        fixtures.append((ds,str(margin)))
    for i,(ds,margin) in enumerate(fixtures):
        args=case(ds,margin=margin)
        def baseline():
            checked=diagnose(*args,observed_through=END)
            shifted=[_micro_units(row["obligation_adjusted_delta"])-_micro_units(margin)
                     for row in checked["comparison"]["paired_diagnostics"]["pairs"]]
            return checked,gray_reference(shifted)
        def direct():
            return diagnose(*args,observed_through=END,include_practical_margin_diagnostic=True)
        times={False:[],True:[]}
        for j in range(repeats):
            for refined in ((False,True) if j%2==0 else (True,False)):
                t=perf_counter()
                if refined:actual=direct()
                else:checked,expected=baseline()
                times[refined].append((perf_counter()-t)*1000)
            m=actual["practical_margin_diagnostic"];dist=m["conditional_randomization_distribution"]
            u,two=dist["variant_greater_or_equal"],dist["two_sided_at_least_as_extreme"]
            assert (int(u["numerator"]),int(two["numerator"]),int(u["denominator"]))==expected
            assert u["denominator"]==two["denominator"]
            unextended={k:v for k,v in actual.items() if k not in ("practical_margin_diagnostic","diagnostic_fingerprint")}
            assert dict(unextended,diagnostic_fingerprint=_fingerprint(unextended))==checked
        zero=checked["conditional_randomization_distribution"]["variant_greater_or_equal"]
        reports.append(dict(fixture=i,scope=shapes[i%3],pair_count=m["pair_count"],
            zero_shifted_pair_count=m["zero_shifted_pair_count"],declared_minimum_effect=margin,
            zero_effect_upper=zero,margin_upper=u,margin_two_sided=two,
            zero_and_margin_tail_differ=int(zero["numerator"])*int(u["denominator"])!=int(u["numerator"])*int(zero["denominator"]),
            full_gray_states=expected[2],direct_materialized_sign_sums=m["exact_computation"]["left_sign_sums"]+m["exact_computation"]["right_sign_sums"],
            baseline_median_wall_ms=round(median(times[False]),3),direct_median_wall_ms=round(median(times[True]),3)))
    return dict(protocol="goal5_practical_margin_conditional_diagnostic_offline_benchmark_v1",
        origin="FIXTURE",seed=62020,repeats_per_case=repeats,fixture_count=len(reports),exact_reference_matches=len(reports),
        preserved_default_results=len(reports),distinct_synthetic_scope_count=len(shapes),
        differing_zero_vs_margin_upper_count=sum(r["zero_and_margin_tail_differ"] for r in reports),
        competent_gray_full_states=sum(r["full_gray_states"] for r in reports),
        direct_materialized_sign_sums=sum(r["direct_materialized_sign_sums"] for r in reports),
        baseline_median_case_wall_ms=round(median(r["baseline_median_wall_ms"] for r in reports),3),
        direct_median_case_wall_ms=round(median(r["direct_median_wall_ms"] for r in reports),3),
        case_results=reports,actual_commercial_improvement_proven=False,execution_authorized=False,
        limitation="Synthetic complete pair rows and hypothetical sharp constant additive practical margin only. "
                   "Competent comparison reuses the same verified allocation/outcome replay and applies exact Gray enumeration manually. "
                   "Direct reduces sign-sum work without changing the full comparison; local wall time is not human/source time, "
                   "and tails are neither general average-effect inference nor a decision or commercial superiority proof.")


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--practical-margin",action="store_true")
    args=parser.parse_args()
    print(json.dumps(run_practical_margin() if args.practical_margin else run(),indent=2,sort_keys=True))
