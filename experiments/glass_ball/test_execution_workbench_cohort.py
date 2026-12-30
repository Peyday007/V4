"""Labeled synthetic matched cohorts; no measured real outcomes."""
import copy
import unittest
from execution_intelligence import research_packet, experiment_packet
from test_execution_workbench import scope

START="2026-12-25T13:00:00Z"
LOCK="2026-12-25T12:00:00Z"
END="2027-01-01T13:00:00Z"


def fixture():
    packet=research_packet(scope("Fixture paid service","Fixture buyers","Fixture offer"))
    exp=experiment_packet(packet,lever="offer",control="A",variant="B",
                          assigned={"control":["c1","c2"],"variant":["v1","v2"]},
                          starts_at=START,closes_at=END)
    assignment=[dict(unit_id=unit,arm=arm,match_id="pair"+unit[-1],eligible=True,
                     eligibility_checked_at=LOCK,eligibility_receipt_ids=["elig-"+unit],
                     matched_basis="Same fixture stratum")
                for arm,units in exp["assigned"].items() for unit in units]
    options=dict(currency="USD",eligible_unit="Eligible assigned buyer",eligibility_rule="Fixture rule",
                 locked_at=LOCK,assignment_receipt_id="assignment-receipt",assignments=assignment,
                 minimum_units_per_arm=2,minimum_effect="1.00")
    rows=[dict(unit_id=u,arm=a,complete=True,sale_status="NO_SALE",fulfillment_status="NOT_APPLICABLE",
               customer_outcome="NOT_APPLICABLE",compliance="MET",reliability="MET",complaints=0,
               settled_receipts="0",paid_refunds="0",paid_costs="2",unpaid_cost_commitments="0",
               outstanding_refund_obligations="0",human_minutes=1,receipt_ids=["out-"+u])
          for a,units in exp["assigned"].items() for u in units]
    rows[2].update(sale_status="PAID",fulfillment_status="NOT_DELIVERED",customer_outcome="NOT_MET",
                   settled_receipts="50",paid_refunds="5",paid_costs="8",unpaid_cost_commitments="10",
                   outstanding_refund_obligations="4",human_minutes=10,compliance="UNKNOWN",reliability="FAILED",complaints=None)
    return packet,exp,options,rows


class CohortTests(unittest.TestCase):
    def test_no_sales_and_nondelivery_all_costs_and_commitments(self):
        from execution_workbench_cohort import design, compare
        p,e,o,rows=fixture()
        d=design(p,e,**o); r=compare(p,e,d,rows,observed_through=END)
        v=r["arms"]["variant"]; c=r["arms"]["control"]
        self.assertEqual(v["eligible_count"],2)
        self.assertEqual(v["no_sale_count"],1)
        self.assertEqual(v["nondelivery_count"],1)
        self.assertEqual(v["paid_count"],1)
        self.assertEqual(v["cleared_net_cash"],"35")
        self.assertEqual(v["obligation_adjusted_net_cash"],"21")
        self.assertEqual(c["obligation_adjusted_net_cash"],"-4")
        self.assertEqual(v["adjusted_net_per_eligible_unit"],{"numerator":"21","denominator":2})
        self.assertEqual(r["difference_variant_minus_control"],{"numerator":"25","denominator":2})
        self.assertEqual(v["human_minutes"],11)
        self.assertEqual(v["compliance_unknown_count"],1)
        self.assertIsNone(v["complaints"])
        self.assertFalse(r["best_proven"])
        self.assertFalse(r["execution_authorized"])

    def test_paired_cash_sensitivity_distinguishes_same_aggregate_concentration(self):
        from decimal import Decimal
        from execution_workbench_cohort import design,compare,GUARDRAIL_METRICS
        p,e,o,rows=fixture()
        o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible="0") for k in GUARDRAIL_METRICS]
        o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
        d=design(p,e,**o)
        for row in rows:
            row.update(customer_payments="0",paid_costs="2",paid_refunds="0",unpaid_cost_commitments="0",
                       outstanding_refund_obligations="0",settled_receipts="0",sale_status="NO_SALE",
                       fulfillment_status="NOT_APPLICABLE",customer_outcome="NOT_APPLICABLE",
                       compliance="MET",reliability="MET",complaints=0,human_minutes=1)
        def paid(row,amount,**kw):
            row.update(customer_payments=amount,settled_receipts=amount,sale_status="PAID",
                       fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET",**kw)
        spread=copy.deepcopy(rows)
        paid(spread[2],"12.5");paid(spread[3],"12.5")
        concentrated=copy.deepcopy(rows)
        paid(concentrated[2],"37",paid_refunds="2",unpaid_cost_commitments="3",outstanding_refund_obligations="2")
        concentrated[3].update(paid_costs="7")
        a=compare(p,e,d,spread,observed_through=END,include_paired_diagnostics=True)
        b=compare(p,e,d,concentrated,observed_through=END,include_paired_diagnostics=True)
        self.assertEqual(Decimal(a["difference_variant_minus_control"]["numerator"]),Decimal("25"))
        self.assertEqual(Decimal(b["difference_variant_minus_control"]["numerator"]),Decimal("25"))
        x,y=a["paired_diagnostics"],b["paired_diagnostics"]
        self.assertEqual((x["positive_pairs"],x["negative_pairs"]),(2,0))
        self.assertEqual((y["positive_pairs"],y["negative_pairs"]),(1,1))
        self.assertTrue(x["leave_one_pair_out"]["all_remaining_meet_declared_effect"])
        self.assertFalse(y["leave_one_pair_out"]["all_remaining_meet_declared_effect"])
        self.assertEqual(Decimal(y["leave_one_pair_out"]["minimum_difference"]["numerator"]),Decimal("-5"))
        self.assertEqual(y["leave_one_pair_out"]["minimum_difference"]["denominator"],1)
        self.assertEqual(Decimal(y["pairs"][0]["obligation_adjusted_delta"]),Decimal("30"))
        self.assertEqual(Decimal(y["pairs"][0]["cleared_cash_delta"]),Decimal("35"))
        self.assertEqual(y["pairs"][1]["variant"]["unit_id"],"v2")
        self.assertFalse(y["statistical_superiority_proven"])
        self.assertFalse(y["execution_authorized"])
        self.assertEqual({k:v for k,v in b.items() if k!="paired_diagnostics"},
                         compare(p,e,d,concentrated,observed_through=END))
        self.assertEqual(compare(p,e,d,concentrated,observed_through=END,include_paired_diagnostics=False),
                         compare(p,e,d,concentrated,observed_through=END))

    def test_paired_diagnostics_preserve_exact_design_and_fail_closed(self):
        from execution_workbench_cohort import design,compare
        from execution_workbench_cli import dispatch
        p,e,o,rows=fixture();d=design(p,e,**o)
        out=compare(p,e,d,rows,observed_through=END,include_paired_diagnostics=True)
        diag=out["paired_diagnostics"]
        self.assertEqual(diag["design_fingerprint"],out["design_fingerprint"])
        self.assertEqual(diag["records_fingerprint"],out["records_fingerprint"])
        self.assertIsNone(diag["pairs"][0]["variant"]["customer_payments"])
        self.assertEqual(diag["pair_count"],2)
        self.assertEqual(diag["zero_pairs"],1)
        self.assertEqual(diag["pairs_meeting_declared_effect"],1)
        self.assertEqual(diag["leave_one_pair_out"]["remaining_pair_count"],1)
        self.assertEqual(out,dispatch(dict(operation="compare_cohort",packet=p,experiment=e,design=d,
                           records=rows,observed_through=END,include_paired_diagnostics=True)))
        for bad in (rows[:-1],[dict(rows[0],unit_id=[]),*rows[1:]],
                    [dict(rows[0],receipt_ids=rows[1]["receipt_ids"]),*rows[1:]],
                    [dict(rows[0],complete=False),*rows[1:]]):
            with self.assertRaises(ValueError):
                compare(p,e,d,bad,observed_through=END,include_paired_diagnostics=True)
        with self.assertRaises(ValueError):
            compare(p,e,d,rows,observed_through=START,include_paired_diagnostics=True)
        for flag in (1,"yes",None):
            with self.assertRaises(ValueError):
                compare(p,e,d,rows,observed_through=END,include_paired_diagnostics=flag)

    def test_single_pair_and_negative_pair_diagnostics_cannot_imply_robustness(self):
        from execution_workbench_cohort import design,compare
        p,e,o,rows=fixture()
        exp=experiment_packet(p,lever="offer",control="A",variant="B",
                           assigned={"control":["c1"],"variant":["v1"]},starts_at=START,closes_at=END)
        d=design(p,exp,**dict(o,assignments=[a for a in o["assignments"] if a["match_id"]=="pair1"]))
        single=[rows[0],dict(rows[2],settled_receipts="1",paid_refunds="0",paid_costs="8")]
        res=compare(p,exp,d,single,observed_through=END,include_paired_diagnostics=True)
        diag=res["paired_diagnostics"]
        self.assertEqual(diag["negative_pairs"],1)
        self.assertIsNone(diag["leave_one_pair_out"])
        self.assertFalse(res["declared_minimum_sample_met"])
        self.assertFalse(res["best_proven"])

    def test_paired_mixed_distribution_matches_independent_arithmetic(self):
        # Labeled fixture: different row order, fractional cash, tied extremes,
        # no-sale, unpaid commitments, partial settlement, and refund obligations.
        from decimal import Decimal
        from execution_workbench_cohort import design,compare
        p,_,o,base=fixture()
        exp=experiment_packet(p,lever="offer",control="A",variant="B",
                              assigned={"control":[f"c{i}" for i in range(1,5)],
                                        "variant":[f"v{i}" for i in range(1,5)]},
                              starts_at=START,closes_at=END)
        assignments=[dict(unit_id=u,arm=a,match_id="match-"+u[1:],eligible=True,
                          eligibility_checked_at=LOCK,eligibility_receipt_ids=["elig-"+u],
                          matched_basis="Fixture stratum") for a,us in exp["assigned"].items() for u in us]
        d=design(p,exp,**dict(o,assignments=assignments,conversion_basis="GROSS_CUSTOMER_PAYMENT"))
        rows=[dict(base[0],unit_id=u,arm=a,receipt_ids=["out-"+u],customer_payments="0")
              for a,us in exp["assigned"].items() for u in us]
        byid={r["unit_id"]:r for r in rows}
        for uid in ("v1","v2"):
            byid[uid].update(customer_payments="9.001",settled_receipts="8.125",
                            paid_refunds="1.125",unpaid_cost_commitments="2",
                            outstanding_refund_obligations="1",sale_status="PAID",
                            fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET")
        byid["v3"].update(paid_costs="5.5")
        # Competent manual baseline, independent of helper's omissions algorithm.
        def money(r):return (Decimal(r["settled_receipts"])-Decimal(r["paid_refunds"])
                            -Decimal(r["paid_costs"])-Decimal(r["unpaid_cost_commitments"])
                            -Decimal(r["outstanding_refund_obligations"]))
        expected=[money(byid[f"v{i}"])-money(byid[f"c{i}"]) for i in range(1,5)]
        omission=[sum(expected[:i]+expected[i+1:])/3 for i in range(4)]
        out=compare(p,exp,d,rows[::-1],observed_through=END,include_paired_diagnostics=True)
        diag=out["paired_diagnostics"];loo=diag["leave_one_pair_out"]
        self.assertEqual([Decimal(x["obligation_adjusted_delta"]) for x in diag["pairs"]],expected)
        self.assertEqual((diag["positive_pairs"],diag["negative_pairs"],diag["zero_pairs"]),(2,1,1))
        self.assertEqual(Decimal(diag["median_pair_difference"]["numerator"])/diag["median_pair_difference"]["denominator"],Decimal("2"))
        self.assertEqual(Decimal(loo["minimum_difference"]["numerator"])/loo["minimum_difference"]["denominator"],min(omission))
        self.assertEqual(Decimal(loo["maximum_difference"]["numerator"])/loo["maximum_difference"]["denominator"],max(omission))
        self.assertEqual(loo["minimum_omission_match_ids"],["match-1","match-2"])
        self.assertEqual(loo["maximum_omission_match_ids"],["match-3"])
        self.assertEqual(loo["omissions_meeting_declared_effect"],sum(v>=Decimal("1") for v in omission))
        self.assertEqual(out["arms"]["control"]["eligible_count"],4)
        self.assertFalse(out["execution_authorized"])

    def test_late_changed_or_unbalanced_assignment_rejected(self):
        from execution_workbench_cohort import design
        for change in ("late","ineligible","arm","unbalanced","duplicate"):
            p,e,o,_=fixture()
            a=o["assignments"][0]
            if change=="late": a["eligibility_checked_at"]=END
            if change=="ineligible": a["eligible"]=False
            if change=="arm": a["arm"]="variant"
            if change=="unbalanced": a["match_id"]="other"
            if change=="duplicate": a["eligibility_receipt_ids"]=o["assignments"][1]["eligibility_receipt_ids"]
            with self.subTest(change=change), self.assertRaises(ValueError):
                design(p,e,**o)

    def test_incomplete_or_misclassified_outcomes_do_not_compute(self):
        from execution_workbench_cohort import design, compare
        p,e,o,rows=fixture(); d=design(p,e,**o)
        for bad in (rows[:-1], [dict(rows[0],complete=False)]+rows[1:],
                    [dict(rows[0],settled_receipts="10")]+rows[1:],
                    [dict(rows[0],receipt_ids=["elig-c1"])]+rows[1:],
                    [dict(rows[0],arm="variant")]+rows[1:]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare(p,e,d,bad,observed_through=END)
        with self.assertRaises(ValueError):
            compare(p,e,d,rows,observed_through=START)
        changed=copy.deepcopy(d);changed["currency"]="EUR"
        with self.assertRaises(ValueError):
            compare(p,e,changed,rows,observed_through=END)

    def test_cli_design_and_compare(self):
        from execution_workbench_cli import dispatch
        p,e,o,rows=fixture()
        d=dispatch(dict(operation="design_cohort",packet=p,experiment=e,options=o))
        r=dispatch(dict(operation="compare_cohort",packet=p,experiment=e,design=d,records=rows,observed_through=END))
        self.assertEqual(r["arms"]["variant"]["eligible_count"],2)
        self.assertFalse(r["actual_receipts_authenticated"])

    def test_cash_win_cannot_pass_unmeasured_or_regressed_execution_guardrails(self):
        from execution_workbench_cohort import design,compare,GUARDRAIL_METRICS
        p,e,o,rows=fixture()
        old=design(p,e,**o)
        legacy=compare(p,e,old,rows,observed_through=END)
        self.assertTrue(legacy["conditional_cash_effect_met"])
        self.assertFalse(legacy["conditional_practical_effect_met"])
        self.assertEqual(legacy["guardrail_status"],"NOT_PREDECLARED")
        # No guardrails invented for the owner; exact supplied predeclared
        # tolerances control this synthetic comparison.
        o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible="0") for k in GUARDRAIL_METRICS]
        d=design(p,e,**o);r=compare(p,e,d,rows,observed_through=END)
        self.assertTrue(r["conditional_cash_effect_met"])
        self.assertFalse(r["conditional_practical_effect_met"])
        self.assertFalse(r["conditional_compliance_met"])
        g={x["metric"]:x for x in r["guardrail_comparisons"]}
        self.assertEqual(g["paid_conversion"]["difference_variant_minus_control"],dict(numerator="1",denominator=2))
        self.assertEqual(g["reliability_failed"]["status"],"CONDITIONAL_REGRESSION")
        self.assertEqual(g["complaints"]["status"],"UNKNOWN_OUTCOMES")
        self.assertEqual(g["human_minutes"]["difference_variant_minus_control"],dict(numerator="9",denominator=2))
        self.assertFalse(r["best_proven"])
        settled=copy.deepcopy(rows)
        settled[2].update(fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET",
                          compliance="MET",reliability="MET",complaints=0,human_minutes=0)
        good=compare(p,e,d,settled,observed_through=END)
        self.assertTrue(good["conditional_practical_effect_met"])
        self.assertFalse(good["actual_receipts_authenticated"])
        # Unknown delivery acceptance cannot be silently treated as a
        # true matched quality measurement.
        settled[2].update(fulfillment_status="DELIVERED_PENDING",customer_outcome="UNKNOWN")
        unknown=compare(p,e,d,settled,observed_through=END)
        self.assertEqual(next(x for x in unknown["guardrail_comparisons"] if x["metric"]=="accepted_delivery")["status"],"UNKNOWN_OUTCOMES")
        self.assertFalse(unknown["conditional_practical_effect_met"])
        partial=design(p,e,**dict(o,guardrails=o["guardrails"][:1]))
        self.assertFalse(compare(p,e,partial,rows,observed_through=END)["conditional_practical_effect_met"])
        for bad in ([o["guardrails"][0],o["guardrails"][0]], [dict(metric="unknown",maximum_regression_per_eligible="0")],
                    [dict(o["guardrails"][0],maximum_regression_per_eligible="-1")]):
            with self.assertRaises(ValueError):design(p,e,**dict(o,guardrails=bad))
        tampered=copy.deepcopy(d);tampered["guardrails"][0]["maximum_regression_per_eligible"]="0.5"
        with self.assertRaises(ValueError):compare(p,e,tampered,rows,observed_through=END)

    def test_predeclared_gross_paid_conversion_separate_from_clearance(self):
        from execution_workbench_cohort import design,compare,GUARDRAIL_METRICS
        p,e,o,rows=fixture()
        o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible="0") for k in GUARDRAIL_METRICS]
        o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
        d=design(p,e,**o)
        for row in rows:
            row.update(customer_payments="0",compliance="MET",reliability="MET",complaints=0)
        for row in rows[:2]:
            row.update(sale_status="PAID",customer_payments="50",settled_receipts="0",
                       fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET")
        rows[2].update(customer_payments="50",fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET",
                       human_minutes=0)
        r=compare(p,e,d,rows,observed_through=END)
        self.assertEqual(r["conversion_basis"],"GROSS_CUSTOMER_PAYMENT")
        self.assertEqual(r["arms"]["control"]["paid_count"],2)
        self.assertEqual(r["arms"]["control"]["cleared_payment_count"],0)
        self.assertEqual(r["arms"]["control"]["customer_payments"],"100")
        self.assertEqual(r["arms"]["control"]["cleared_net_cash"],"-4")
        self.assertEqual(r["arms"]["variant"]["paid_count"],1)
        self.assertTrue(r["conditional_cash_effect_met"])
        g={x["metric"]:x for x in r["guardrail_comparisons"]}
        self.assertEqual(g["paid_conversion"]["status"],"CONDITIONAL_REGRESSION")
        self.assertFalse(r["conditional_practical_effect_met"])
        self.assertFalse(r["actual_receipts_authenticated"])
        for bad in ([dict(rows[0],customer_payments="0")]+rows[1:],
                    rows[:2]+[dict(rows[2],customer_payments="49")]+rows[3:],
                    [dict(rows[0],sale_status="UNPAID")]+rows[1:]):
            with self.assertRaises(ValueError):compare(p,e,d,bad,observed_through=END)
        with self.assertRaises(ValueError):compare(p,e,d,[{k:v for k,v in row.items() if k!="customer_payments"} for row in rows],observed_through=END)
        # Legacy design keeps its explicitly labelled settled-receipt proxy
        # and cannot be changed after observations by adding a gross field.
        p,e,o,oldrows=fixture()
        old=design(p,e,**o)
        self.assertEqual(compare(p,e,old,oldrows,observed_through=END)["conversion_basis"],"SETTLED_RECEIPT_PROXY")
        with self.assertRaises(ValueError):compare(p,e,old,[dict(row,customer_payments=row["settled_receipts"]) for row in oldrows],observed_through=END)


class GuardrailSensitivityTests(unittest.TestCase):
    def test_exhaustive_binary_completions_retain_all_holds(self):
        from itertools import product
        from execution_workbench_cohort import design,compare,GUARDRAIL_METRICS
        from execution_workbench_cli import dispatch
        p,_,o,base=fixture()
        exp=experiment_packet(p,lever="offer",control="A",variant="B",
             assigned={a:[prefix+str(i) for i in range(4)] for a,prefix in (("control","c"),("variant","v"))},
             starts_at=START,closes_at=END)
        o["assignments"]=[dict(unit_id=u,arm=a,match_id="pair"+u[1:],eligible=True,
              eligibility_checked_at=LOCK,eligibility_receipt_ids=["elig-"+u],matched_basis="Fixture stratum")
              for a,us in exp["assigned"].items() for u in us]
        o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible="0") for k in GUARDRAIL_METRICS]
        d=design(p,exp,**o)
        rows=[dict(base[0],unit_id=u,arm=a,receipt_ids=["out-"+u]) for a,us in exp["assigned"].items() for u in us]
        for c,v,status in ((0,3,"SUPPLIED_CONTEXT_ALWAYS_REGRESSION"),
                           (3,0,"SUPPLIED_CONTEXT_ALWAYS_WITHIN_TOLERANCE"),
                           (1,1,"DECISION_SENSITIVE_UNKNOWN")):
            for i,row in enumerate(rows):
                j=i%4;fail=c if i<4 else v
                row["reliability"]="UNKNOWN" if j==3 else ("FAILED" if j<fail else "MET")
            old=compare(p,exp,d,rows,observed_through=END,include_unresolved_outcome_recovery=True)
            got=compare(p,exp,d,rows,observed_through=END,include_unresolved_outcome_recovery=True,include_guardrail_sensitivity=True)
            self.assertEqual(old,{k:value for k,value in got.items() if k!="guardrail_sensitivity"})
            self.assertFalse(got["conditional_practical_effect_met"])
            g=next(x for x in got["guardrail_sensitivity"]["metrics"] if x["metric"]=="reliability_failed")
            actual=[v+y-c-x for x,y in product((0,1),repeat=2)]
            self.assertEqual(g["difference_lower"],dict(numerator=str(min(actual)),denominator=4))
            self.assertEqual(g["difference_upper"],dict(numerator=str(max(actual)),denominator=4))
            self.assertEqual(g["status"],status)
            self.assertEqual(g["existing_status"],"UNKNOWN_OUTCOMES")
            self.assertEqual(len(old["unresolved_outcome_recovery"]["tasks"]),2)
            self.assertEqual(got,dispatch(dict(operation="compare_cohort",packet=p,experiment=exp,design=d,records=rows,
                             observed_through=END,include_unresolved_outcome_recovery=True,include_guardrail_sensitivity=True)))

    def test_higher_direction_complaints_infinity_and_no_predeclaration(self):
        from execution_workbench_cohort import design,compare
        p,e,o,rows=fixture()
        rows[0].update(sale_status="PAID",settled_receipts="5",fulfillment_status="DELIVERED_PENDING",customer_outcome="UNKNOWN",complaints=2)
        rows[2].update(fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET",complaints=None)
        o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible=t) for k,t in
                         (("accepted_delivery","0"),("customer_met","0"),("customer_not_met","0"),("complaints","0"))]
        d=design(p,e,**o)
        def gs(rs):
            r=compare(p,e,d,rs,observed_through=END,include_guardrail_sensitivity=True)
            return {x["metric"]:x for x in r["guardrail_sensitivity"]["metrics"]}
        g=gs(rows)
        for key in ("accepted_delivery","customer_met","customer_not_met"):
            self.assertEqual(g[key]["status"],"SUPPLIED_CONTEXT_ALWAYS_WITHIN_TOLERANCE")
        self.assertEqual(g["accepted_delivery"]["regression_upper"],dict(numerator="0",denominator=2))
        self.assertEqual(g["complaints"]["difference_lower"],dict(numerator="-2",denominator=2))
        self.assertIsNone(g["complaints"]["difference_upper"])
        self.assertEqual(g["complaints"]["status"],"DECISION_SENSITIVE_UNKNOWN")
        self.assertEqual(g["human_minutes"]["status"],"NO_DECLARED_TOLERANCE")
        rows[0]["complaints"]=None
        self.assertIsNone(gs(rows)["complaints"]["difference_lower"])
        rows[2]["complaints"]=0
        self.assertEqual(gs(rows)["complaints"]["status"],"SUPPLIED_CONTEXT_ALWAYS_WITHIN_TOLERANCE")
        for bad in (None,1,"yes"):
            with self.assertRaises(ValueError):
                compare(p,e,d,rows,observed_through=END,include_guardrail_sensitivity=bad)
        with self.assertRaises(ValueError):
            compare(p,e,d,rows[:-1],observed_through=END,include_guardrail_sensitivity=True)

    def test_customer_completion_respects_existing_nondelivery_constraint(self):
        from execution_workbench_cohort import design,compare
        p,e,o,rows=fixture()
        rows[0].update(sale_status="PAID",settled_receipts="5",fulfillment_status="NOT_DELIVERED",customer_outcome="UNKNOWN")
        o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible="0") for k in ("customer_met","customer_not_met")]
        d=design(p,e,**o)
        r=compare(p,e,d,rows,observed_through=END,include_guardrail_sensitivity=True,include_unresolved_outcome_recovery=True)
        g={x["metric"]:x for x in r["guardrail_sensitivity"]["metrics"]}
        self.assertEqual(g["customer_met"]["arm_count_bounds"]["control"],dict(lower=0,upper=0))
        self.assertEqual(g["customer_not_met"]["arm_count_bounds"]["control"],dict(lower=1,upper=1))
        self.assertEqual(g["customer_met"]["status"],"SUPPLIED_CONTEXT_ALWAYS_WITHIN_TOLERANCE")
        self.assertEqual(g["customer_not_met"]["status"],"SUPPLIED_CONTEXT_ALWAYS_WITHIN_TOLERANCE")
        self.assertEqual(g["customer_met"]["existing_status"],"UNKNOWN_OUTCOMES")
        self.assertFalse(r["conditional_practical_effect_met"])
        self.assertTrue(any(t["scope"]["unit_id"]=="c1" for t in r["unresolved_outcome_recovery"]["tasks"]))
        invalid=copy.deepcopy(rows);invalid[0]["customer_outcome"]="MET"
        with self.assertRaises(ValueError):compare(p,e,d,invalid,observed_through=END)
        valid=copy.deepcopy(rows);valid[0]["customer_outcome"]="NOT_MET"
        compare(p,e,d,valid,observed_through=END)
