"""Synthetic matched outcome and fair-sign-flip arithmetic only."""
from itertools import product
from decimal import Decimal
from copy import deepcopy
import unittest

from test_execution_workbench_allocation import inputs, SEED, DIGEST, recorded
from test_execution_workbench_cohort import fixture, END, START
from execution_workbench_allocation import prepare,reveal
from execution_workbench_cohort import GUARDRAIL_METRICS


def case(deltas,*,margin=None,scope_overrides=None):
    p,e,o,r=inputs(len(deltas))
    if scope_overrides is not None:
        from execution_intelligence import research_packet
        p=research_packet(dict(p["scope"],**scope_overrides))
    if margin is not None:o["minimum_effect"]=margin
    o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
    o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible="0") for k in GUARDRAIL_METRICS]
    c=prepare(p,e,o,r,DIGEST);a=reveal(p,c,SEED,c["commitment_fingerprint"])
    rows=[]
    # Equal cleared receipts; differences are scoped operational costs only.
    # Every assigned unit, non-sale and cost remains in the cohort.
    for unit in a["design"]["assignments"]:
        d=Decimal(str(deltas[int(unit["match_id"].split("-")[-1])]))
        cost=max(Decimal(0),-d if unit["arm"]=="variant" else d)
        row=dict(fixture()[3][0],unit_id=unit["unit_id"],arm=unit["arm"],
                 customer_payments="0",paid_costs=str(cost),receipt_ids=["out-"+unit["unit_id"]])
        rows.append(row)
    return p,c,SEED,c["commitment_fingerprint"],a["experiment"],a["design"],rows


def exhaustive(deltas):
    d=[Decimal(str(x)) for x in deltas if Decimal(str(x))]
    observed=sum(d,Decimal(0))
    sums=[sum((s*abs(x) for s,x in zip(sign,d)),Decimal(0)) for sign in product((-1,1),repeat=len(d))]
    return sum(v>=observed for v in sums),sum(abs(v)>=abs(observed) for v in sums),len(sums)


class PairedInferenceTests(unittest.TestCase):
    def test_exact_tails_against_independent_full_enumeration(self):
        from execution_workbench_paired_inference import diagnose
        for ds in ([1]*6,[4,-1,0,2,-3],[-2]*4,[0,0],["0.000001","-0.000001","0.000003"],[10,-4,-5,0]):
            args=case(ds)
            r=diagnose(*args,observed_through=END)
            t=r["conditional_randomization_distribution"]
            upper,two,total=exhaustive(ds)
            self.assertEqual(t["variant_greater_or_equal"],{"numerator":str(upper),"denominator":str(total)})
            self.assertEqual(t["two_sided_at_least_as_extreme"],{"numerator":str(two),"denominator":str(total)})
            self.assertEqual(t["nonzero_pair_count"],sum(Decimal(str(d))!=0 for d in ds))
            self.assertEqual(t["zero_pair_count"],sum(Decimal(str(d))==0 for d in ds))
            self.assertFalse(r["statistical_superiority_proven"])
            self.assertFalse(r["best_proven"])
            self.assertFalse(r["execution_authorized"])
            self.assertEqual(r["comparison"]["paired_diagnostics"]["pair_count"],len(ds))
            self.assertNotIn(SEED,str(r))

    def test_large_repeated_differences_and_bounded_dispersion(self):
        from execution_workbench_paired_inference import diagnose
        a=diagnose(*case([1]*80),observed_through=END)
        t=a["conditional_randomization_distribution"]
        self.assertEqual(t["variant_greater_or_equal"],{"numerator":"1","denominator":str(2**80)})
        self.assertEqual(t["two_sided_at_least_as_extreme"],{"numerator":"2","denominator":str(2**80)})
        # Distinct powers of two, still inside permitted exact money amounts.
        b=diagnose(*case([2**i for i in range(38)]),observed_through=END)
        self.assertEqual(b["status"],"EXACT_DISTRIBUTION_CAPACITY_HELD")
        self.assertIsNone(b["conditional_randomization_distribution"])
        self.assertEqual(b["comparison"]["paired_diagnostics"]["pair_count"],38)
        self.assertFalse(b["execution_authorized"])

    def test_reconcile_nonexact_assignment_and_refuse_incomplete_outcomes(self):
        from execution_workbench_paired_inference import diagnose
        args=case([1,2,3]);p,c,seed,fp,e,co,rows=args
        rev=recorded(p,dict(experiment=e,design=co),reverse=True)
        out=diagnose(p,c,seed,fp,*rev,rows,observed_through=END)
        self.assertEqual(out["status"],"RECORDED_ASSIGNMENT_REVIEW_REQUIRED")
        self.assertIsNone(out["conditional_randomization_distribution"])
        self.assertEqual(out["comparison"]["paired_diagnostics"]["pair_count"],3)
        self.assertFalse(out["assignment_review"]["recorded_design_exact"])
        for bad in (rows[:-1],[dict(rows[0],complete=False),*rows[1:]],
                    [dict(rows[0],receipt_ids=rows[1]["receipt_ids"]),*rows[1:]]):
            with self.assertRaises(ValueError):diagnose(p,c,seed,fp,e,co,bad,observed_through=END)
        with self.assertRaises(ValueError):diagnose(*args,observed_through=START)
        with self.assertRaises(ValueError):diagnose(p,c,"aa"*32,fp,e,co,rows,observed_through=END)

    def test_all_population_cash_refunds_commitments_and_adverse_outcomes_remain(self):
        from execution_workbench_paired_inference import diagnose
        args=case([0,0,0]);rows=args[-1]
        by_pair={(r["arm"],int(r["unit_id"].split("-")[1])):r for r in rows}
        a=by_pair["variant",0]
        a.update(sale_status="PAID",fulfillment_status="NOT_DELIVERED",customer_outcome="NOT_MET",
            customer_payments="50",settled_receipts="50",paid_refunds="5",paid_costs="8",
            unpaid_cost_commitments="10",outstanding_refund_obligations="4",
            human_minutes=10,reliability="FAILED",compliance="UNKNOWN",complaints=None)
        by_pair["control",0]["paid_costs"]="2"
        by_pair["variant",1]["paid_costs"]="7"
        by_pair["control",1]["paid_costs"]="2"
        out=diagnose(*args,observed_through=END)
        comparison=out["comparison"];dist=out["conditional_randomization_distribution"]
        self.assertEqual(Decimal(dist["observed_total_difference"]),Decimal(20))
        self.assertEqual(dist["variant_greater_or_equal"],{"numerator":"2","denominator":"4"})
        self.assertEqual(dist["two_sided_at_least_as_extreme"],{"numerator":"4","denominator":"4"})
        self.assertEqual(comparison["arms"]["variant"]["eligible_count"],3)
        self.assertEqual(comparison["arms"]["variant"]["no_sale_count"],2)
        self.assertEqual(comparison["arms"]["variant"]["nondelivery_count"],1)
        self.assertFalse(comparison["conditional_practical_effect_met"])
        self.assertFalse(comparison["conditional_compliance_met"])
        self.assertFalse(out["commercial_superiority_proven"])

    def test_practical_margin_conditional_exact_heterogeneous_and_stable(self):
        from execution_workbench_paired_inference import diagnose
        from execution_intelligence import _fingerprint
        for ds,margin in (([300,300,300,1,1,1],"100"),([101]*6,"100"),([100,100],"100"),
                          ([99,100,101,-1],"100"),(["0.000001","0.000002","-0.000001"],"0.000001"),
                          ([0,-3,-6,2],"1")):
            args=case(ds,margin=margin)
            default=diagnose(*args,observed_through=END)
            self.assertEqual(default,diagnose(*args,observed_through=END,include_practical_margin_diagnostic=False))
            actual=diagnose(*args,observed_through=END,include_practical_margin_diagnostic=True)
            m=actual["practical_margin_diagnostic"];dist=m["conditional_randomization_distribution"]
            shifted=[Decimal(str(x))-Decimal(margin) for x in ds]
            upper,two,total=exhaustive(shifted)
            self.assertEqual(dist["variant_greater_or_equal"],dict(numerator=str(upper),denominator=str(total)))
            self.assertEqual(dist["two_sided_at_least_as_extreme"],dict(numerator=str(two),denominator=str(total)))
            self.assertEqual(m["pair_count"],len(ds));self.assertEqual(m["zero_shifted_pair_count"],shifted.count(Decimal(0)))
            self.assertEqual(Decimal(m["observed_total_difference_above_margin"]),sum(shifted))
            self.assertEqual(m["observed_per_preassigned_eligible_unit_above_margin"]["denominator"],len(ds))
            self.assertEqual(m["declared_minimum_effect"],margin)
            self.assertFalse(m["statistical_superiority_proven"]);self.assertFalse(m["execution_authorized"])
            self.assertFalse(actual["commercial_superiority_proven"])
            # Every old field, guardrail and outcome remains identical.
            old={k:v for k,v in actual.items() if k not in ("practical_margin_diagnostic","diagnostic_fingerprint")}
            self.assertEqual(dict(old,diagnostic_fingerprint=_fingerprint(old)),default)
            if ds==[300,300,300,1,1,1]:
                self.assertEqual(dist["variant_greater_or_equal"],dict(numerator="11",denominator="64"))
            if ds==[101]*6:
                self.assertEqual(dist["variant_greater_or_equal"],dict(numerator="1",denominator="64"))

    def test_practical_margin_capacity_and_assignment_hold(self):
        from execution_workbench_paired_inference import diagnose
        a=diagnose(*case([101]*80,margin="100"),observed_through=END,include_practical_margin_diagnostic=True)
        self.assertEqual(a["practical_margin_diagnostic"]["conditional_randomization_distribution"]["variant_greater_or_equal"],
            dict(numerator="1",denominator=str(2**80)))
        a=diagnose(*case([100]*80,margin="100"),observed_through=END,include_practical_margin_diagnostic=True)
        self.assertEqual(a["practical_margin_diagnostic"]["conditional_randomization_distribution"]["variant_greater_or_equal"],
            dict(numerator="1",denominator="1"))
        a=diagnose(*case([100+2**i for i in range(38)],margin="100"),observed_through=END,include_practical_margin_diagnostic=True)
        m=a["practical_margin_diagnostic"];self.assertEqual(m["status"],"EXACT_DISTRIBUTION_CAPACITY_HELD")
        self.assertIsNone(m["conditional_randomization_distribution"]);self.assertEqual(m["pair_count"],38)
        p,c,seed,fp,e,co,rows=case([101,102,103],margin="100")
        rev=recorded(p,dict(experiment=e,design=co),reverse=True)
        a=diagnose(p,c,seed,fp,*rev,rows,observed_through=END,include_practical_margin_diagnostic=True)
        self.assertEqual(a["practical_margin_diagnostic"]["status"],"RECORDED_ASSIGNMENT_REVIEW_REQUIRED")
        self.assertIsNone(a["practical_margin_diagnostic"]["conditional_randomization_distribution"])
        for bad in (None,0,1,"true",[]):
            with self.assertRaises(ValueError):
                diagnose(p,c,seed,fp,e,co,rows,observed_through=END,include_practical_margin_diagnostic=bad)
        for bad in (rows[:-1],[dict(rows[0],complete=False),*rows[1:]]):
            with self.assertRaises(ValueError):
                diagnose(p,c,seed,fp,e,co,bad,observed_through=END,include_practical_margin_diagnostic=True)

    def test_cli_exact_binding(self):
        from execution_workbench_paired_inference import diagnose
        from execution_workbench_cli import dispatch
        args=case([2,-1,0,3]);keys=("packet","commitment","seed_hex","expected_commitment_fingerprint","experiment","design","records")
        self.assertEqual(diagnose(*args,observed_through=END),dispatch(dict(operation="diagnose_paired_cash_randomization",**dict(zip(keys,args)),observed_through=END)))
        envelope=dict(operation="diagnose_paired_cash_randomization",**dict(zip(keys,args)),observed_through=END,include_practical_margin_diagnostic=True)
        self.assertEqual(diagnose(*args,observed_through=END,include_practical_margin_diagnostic=True),dispatch(envelope))
        with self.assertRaises(ValueError):dispatch(dict(envelope,include_practical_margin_diagnostic="true"))
        with self.assertRaises(ValueError):dispatch(dict(envelope,minimum_effect="1"))



if __name__=="__main__":unittest.main()
