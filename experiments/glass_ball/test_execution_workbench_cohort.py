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
