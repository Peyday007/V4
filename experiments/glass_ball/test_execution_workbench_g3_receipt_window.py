"""Synthetic minimum projection tests; no actual receipt or commercial claim."""
import unittest
from decimal import Decimal
from execution_intelligence import research_packet, experiment_packet
from execution_workbench_cohort import design
from execution_workbench_g3 import (prepare_g3_cohort_review, review_g3_cohort_evidence,
    review_g3_money_exports, review_g3_cohort_records, G3_CURRENT_REVISION, G3_REVISION)
from test_execution_workbench_g3_revision import export,row

FIXTURES=(("Fixture equipment access","Fixture contractors","Fixture access period"),
          ("Fixture digital rights","Fixture studios","Fixture license"),
          ("Fixture recurring reconciliation","Fixture operators","Fixture reconciliation"),
          ("Fixture collection coordination","Fixture site managers","Fixture collection"))
START="2026-12-24T00:00:00Z"
LOCK="2026-12-23T01:00:00Z"
BEFORE="2026-12-22T12:00:00Z"
AFTER_LOCK="2026-12-23T12:00:00Z"
INSIDE="2026-12-24T12:00:00Z"
CLOSE="2026-12-25T00:00:00Z"

def case(scope,*,revision=G3_CURRENT_REVISION,payment=BEFORE,settlement=BEFORE,
         availability=BEFORE,declared="100",declared_settlement=None,extras=(),allocate=True):
    business,buyer,offer=scope
    p=research_packet(dict(plan_id="fixture_plan",business=business,buyer=buyer,offer=offer,
        geography="Fixture",channel="Fixture",fulfillment="Fixture",payment="Fixture",
        objective="Compare exact captured context"))
    e=experiment_packet(p,lever="price",control="A",variant="B",
        assigned={"control":["fixture_a"],"variant":["fixture_b"]},starts_at=START,closes_at=CLOSE)
    assigns=[dict(unit_id="fixture_"+x,arm=arm,match_id="fixture_pair",eligible=True,
        eligibility_checked_at="2026-12-23T00:00:00Z",eligibility_receipt_ids=["fixture_elig_"+x],
        matched_basis="same") for x,arm in (("a","control"),("b","variant"))]
    c=design(p,e,currency="USD",eligible_unit="Fixture unit",eligibility_rule="Explicit",
        locked_at=LOCK,assignment_receipt_id="fixture_assignment",assignments=assigns,
        minimum_units_per_arm=1,minimum_effect="1",conversion_basis="GROSS_CUSTOMER_PAYMENT")
    g=dict(project_id="fixture_project",source_revision=revision,
        bindings=[dict(unit_id="fixture_a",opportunity_id="fixture_opp",binding_receipt_id="fixture_binding",contact_action_ids=[])])
    plan=prepare_g3_cohort_review(p,e,c,g)
    q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
    rows=[row(id="fixture_payment",kind="CUSTOMER_PAYMENT",amountCents=10000,
        occurredAt=payment,createdAt=payment,idempotencyKeySha256="1"*64),
          row(id="fixture_settlement",kind="SETTLEMENT",amountCents=10000,
        occurredAt=settlement,createdAt=settlement,fundsAvailableAt=availability,
        idempotencyKeySha256="5"*64),*extras]
    allocations=[dict(row_id=r["id"],unit_id="fixture_a",amount_cents=r["amountCents"],
        allocation_receipt_id=f"fixture_alloc_{i}") for i,r in enumerate(rows)] if allocate else []
    if declared_settlement is None:declared_settlement=declared
    costs=sum(r["amountCents"] for r in extras if r["kind"]=="COST")
    refunds=sum(r["amountCents"] for r in extras if r["kind"]=="REFUND")
    records=[]
    for suffix,arm in (("a","control"),("b","variant")):
        paid=suffix=="a" and declared!="0"
        refs=[f"fixture_record_{suffix}"]+([a["allocation_receipt_id"] for a in allocations] if suffix=="a" else [])
        records.append(dict(unit_id="fixture_"+suffix,arm=arm,complete=True,
            sale_status="PAID" if paid else "NO_SALE",
            fulfillment_status="DELIVERED_ACCEPTED" if paid else "NOT_APPLICABLE",
            customer_outcome="MET" if paid else "NOT_APPLICABLE",
            compliance="MET",reliability="MET",complaints=0,human_minutes=2,
            customer_payments=declared if paid else "0",
            settled_receipts=declared_settlement if paid else "0",
            paid_refunds=str(Decimal(refunds)/100) if paid else "0",
            paid_costs=str(Decimal(costs)/100) if suffix=="a" else "0",
            unpaid_cost_commitments="0",outstanding_refund_obligations="0",receipt_ids=refs))
    return p,e,c,g,[export(q,rows)],allocations,[],[],records

def result(args):
    return review_g3_cohort_evidence(*args)

def money_rows(r):
    return {x["kind"]:x for x in r["money_review"]["row_reviews"]}

class ReceiptWindowTests(unittest.TestCase):
    def test_four_mechanisms_no_preassignment_cash_attribution(self):
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                args=case(scope);r=result(args);m=money_rows(r)
                self.assertIsNone(r["conditional_comparison"])
                self.assertIsNone(r["record_review"]["conditional_comparison"])
                self.assertEqual(r["review_route"],"RECONCILE_RECEIPT_WINDOW_ATTRIBUTION")
                self.assertIn("RECEIPT_EVENT_BEFORE_EXPERIMENT_START",m["CUSTOMER_PAYMENT"]["flags"])
                self.assertIn("CLEARANCE_BEFORE_EXPERIMENT_START",m["SETTLEMENT"]["flags"])
                unit=r["money_review"]["units"][0]
                for kind in ("CUSTOMER_PAYMENT","SETTLEMENT"):
                    self.assertEqual(unit["held_allocated_cents"][kind],10000)
                    self.assertIsNone(unit["context_allocated_cents"][kind])
                    self.assertEqual(m[kind]["allocated_cents"],10000)
                fields=r["record_review"]["unit_reviews"][0]["field_reviews"]
                for field in ("customer_payments","settled_receipts"):
                    self.assertEqual(fields[field]["status"],"RECEIPT_WINDOW_ATTRIBUTION_REVIEW_REQUIRED")
                    self.assertEqual(len(fields[field]["receipt_window_review_row_ids"]),1)
                tasks=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_RECEIPT_WINDOW_ATTRIBUTION"]
                self.assertEqual(len(tasks),2)
                self.assertEqual({t["scope"]["row_id"] for t in tasks},{"fixture_payment","fixture_settlement"})
                for t in tasks:
                    self.assertEqual(t["scope"]["experiment_starts_at"],START)
                    self.assertEqual(t["scope"]["assignment_locked_at"],LOCK)
                    self.assertEqual(t["consumer_unit_ids"],["fixture_a"])
                self.assertEqual(len(r["record_review"]["unit_reviews"]),2)
                self.assertFalse(r["actual_receipts_authenticated"])
                self.assertFalse(r["execution_authorized"])

    def test_between_assignment_and_start_later_clearance_and_missing_clearance(self):
        for kwargs,flag in ((dict(payment=AFTER_LOCK,settlement=INSIDE,availability=INSIDE),"RECEIPT_EVENT_BEFORE_EXPERIMENT_START"),
                            (dict(payment=INSIDE,settlement=BEFORE,availability=INSIDE),"RECEIPT_EVENT_BEFORE_EXPERIMENT_START"),
                            (dict(payment=INSIDE,settlement=INSIDE,availability=BEFORE),"CLEARANCE_BEFORE_EXPERIMENT_START"),
                            (dict(payment=INSIDE,settlement=INSIDE,availability=None),"CLEARANCE_TIME_MISSING"),
                            (dict(payment=INSIDE,settlement=INSIDE,availability="2026-12-25T01:00:00Z"),"CLEARANCE_AFTER_CUTOFF")):
            with self.subTest(kwargs=kwargs):
                r=result(case(FIXTURES[0],**kwargs))
                self.assertIsNone(r["conditional_comparison"])
                self.assertTrue(any(flag in m["flags"] for m in r["money_review"]["row_reviews"]))
        r=result(case(FIXTURES[0],allocate=False))
        self.assertIsNone(r["conditional_comparison"]) # uncovered positive declaration + exact related historical money
        self.assertTrue(all(m["unallocated_cents"]==10000 for m in r["money_review"]["row_reviews"]))

    def test_exact_boundaries_and_liabilities_preserved(self):
        extras=[row(id="fixture_prior_cost",kind="COST",amountCents=500,occurredAt=BEFORE,
                    createdAt=BEFORE,idempotencyKeySha256="6"*64),
                row(id="fixture_prior_refund",kind="REFUND",amountCents=200,occurredAt=BEFORE,
                    createdAt=BEFORE,idempotencyKeySha256="7"*64)]
        args=case(FIXTURES[0],payment=START,settlement=CLOSE,availability=CLOSE,extras=extras)
        r=result(args)
        self.assertIsNotNone(r["conditional_comparison"])
        self.assertEqual(Decimal(r["conditional_comparison"]["arms"]["control"]["cleared_net_cash"]),Decimal("93"))
        self.assertEqual(r["money_review"]["units"][0]["context_allocated_cents"]["COST"],500)
        self.assertEqual(r["money_review"]["units"][0]["context_allocated_cents"]["REFUND"],200)
        self.assertEqual(money_rows(r)["CUSTOMER_PAYMENT"]["flags"],[])
        self.assertEqual(money_rows(r)["SETTLEMENT"]["flags"],[])
        native=result(case(FIXTURES[0],payment="2026-12-23T19:00:00-05:00",settlement=INSIDE,availability=INSIDE))
        self.assertIsNotNone(native["conditional_comparison"])
        native=result(case(FIXTURES[0],payment="2026-12-23T18:59:59.999-05:00",settlement=INSIDE,availability=INSIDE))
        self.assertIsNone(native["conditional_comparison"])
        self.assertEqual(money_rows(native)["CUSTOMER_PAYMENT"]["occurred_at"],"2026-12-23T18:59:59.999-05:00")

    def test_direct_public_record_adapter_and_old_source_revision(self):
        args=case(FIXTURES[0],revision=G3_REVISION)
        m=review_g3_money_exports(*args[:6])
        self.assertEqual(m["units"][0]["held_allocated_cents"]["CUSTOMER_PAYMENT"],10000)
        r=review_g3_cohort_records(*args[:6],args[-1])
        self.assertIsNone(r["conditional_comparison"])
        from execution_workbench_cli import dispatch
        env=dict(zip(("packet","experiment","design","g3_scope","money_exports","allocations","journey_exports","event_exports","records"),args))
        self.assertEqual(dispatch(dict(operation="review_g3_cohort_evidence",**env)),result(args))

    def test_disjoint_valid_in_window_receipts_not_lost_or_double_counted(self):
        active=[row(id="fixture_active_payment",kind="CUSTOMER_PAYMENT",amountCents=10000,
                    occurredAt=INSIDE,createdAt=INSIDE,idempotencyKeySha256="8"*64,
                    verifiedReferenceSha256="a"*64),
                row(id="fixture_active_settlement",kind="SETTLEMENT",amountCents=10000,
                    occurredAt=INSIDE,createdAt=INSIDE,fundsAvailableAt=INSIDE,
                    idempotencyKeySha256="9"*64,verifiedReferenceSha256="b"*64)]
        r=result(case(FIXTURES[0],extras=active))
        self.assertEqual(Decimal(r["conditional_comparison"]["arms"]["control"]["cleared_net_cash"]),Decimal("100"))
        for kind in ("CUSTOMER_PAYMENT","SETTLEMENT"):
            self.assertEqual(r["money_review"]["units"][0]["context_allocated_cents"][kind],10000)
            self.assertEqual(r["money_review"]["units"][0]["held_allocated_cents"][kind],10000)
        r=result(case(FIXTURES[0],extras=active,declared="200"))
        self.assertIsNone(r["conditional_comparison"])
        r=result(case(FIXTURES[0],declared="0"))
        self.assertEqual(Decimal(r["conditional_comparison"]["arms"]["control"]["cleared_net_cash"]),Decimal("0"))
        self.assertEqual(r["record_review"]["unit_reviews"][0]["field_reviews"]["customer_payments"]["status"],"HELD_SOURCE_CONTEXT_REVIEW")
        self.assertEqual(len([t for t in r["review_tasks"] if t["action"]=="RECONCILE_RECEIPT_WINDOW_ATTRIBUTION"]),2)
