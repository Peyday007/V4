"""Controlled exact-owner G3 export compatibility; never actual receipts."""
import unittest
from execution_intelligence import _fingerprint, research_packet, experiment_packet
from execution_workbench_cohort import design
from execution_workbench_g3 import prepare_g3_cohort_review, review_g3_money_exports, review_g3_journey_exports

OLD="a004158d7d89fe751d052f36431b9e87d49eb1b7"
NEW="ffc8ded8945512af6bf9a142a9d4a3363d160edf"
OLD_LEDGER="d3ff178080c5853150d7c2f731a017070cd89966"
NEW_LEDGER="5f1af0fef7ab3faed80de97c0dd622ecf37e1fbf"

def fixture():
    p=research_packet(dict(plan_id="fixture_plan",business="Synthetic service",buyer="Fixture buyer",
        offer="Fixture offer",geography="Fixture",channel="Fixture",fulfillment="Fixture",payment="Fixture",
        objective="Compare exact captured context"))
    e=experiment_packet(p,lever="price",control="A",variant="B",assigned={"control":["fixture_a"],"variant":["fixture_b"]},
                        starts_at="2026-12-24T00:00:00Z",closes_at="2026-12-25T00:00:00Z")
    a=[dict(unit_id="fixture_"+x,arm=arm,match_id="fixture_pair",eligible=True,
            eligibility_checked_at="2026-12-23T00:00:00Z",eligibility_receipt_ids=["fixture_elig_"+x],matched_basis="same")
       for x,arm in (("a","control"),("b","variant"))]
    c=design(p,e,currency="USD",eligible_unit="Fixture unit",eligibility_rule="Explicit",
        locked_at="2026-12-23T01:00:00Z",assignment_receipt_id="fixture_assignment",assignments=a,
        minimum_units_per_arm=1,minimum_effect="1",conversion_basis="GROSS_CUSTOMER_PAYMENT")
    scope=dict(project_id="fixture_project",bindings=[dict(unit_id="fixture_a",opportunity_id="fixture_opp",
        binding_receipt_id="fixture_binding",contact_action_ids=[])])
    return p,e,c,scope

def export(q,rows):
    x=dict(request_id=q["request_id"],source_revision=q["revision"],source_blob=q["blob"],
        captured_at="2026-12-26T00:00:00Z",cutoff=q["cutoff"],claimed_complete_history=True,rows=rows)
    return dict(x,export_fingerprint=_fingerprint(x))

def row(**changes):
    r=dict(id="fixture_refund",projectId="fixture_project",opportunityId="fixture_opp",
        commitmentId=None,idempotencyKeySha256="1"*64,payloadFingerprint="2"*64,kind="REFUND",
        amountCents=100,currency="USD",verifiedReferenceSha256="3"*64,
        fundsAvailableAt=None,occurredAt="2026-12-24T23:00:00-00:30",createdAt="2026-12-24T23:55:00Z",
        recordedBySha256="4"*64)
    return dict(r,**changes)

class G3Revision(unittest.TestCase):
    def setUp(self):
        self.p,self.e,self.c,self.scope=fixture()
        self.current=dict(self.scope,source_revision=NEW)
    def plan(self,scope):
        return prepare_g3_cohort_review(self.p,self.e,self.c,scope)
    def money(self,scope,r):
        plan=self.plan(scope)
        q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
        a=[dict(row_id=r["id"],unit_id="fixture_a",amount_cents=r["amountCents"],allocation_receipt_id="fixture_alloc")]
        return review_g3_money_exports(self.p,self.e,self.c,scope,[export(q,[r])],a)
    def test_exact_revision_and_historical_identity(self):
        old=self.plan(self.scope); current=self.plan(self.current)
        self.assertEqual(old,self.plan(dict(self.scope,source_revision=OLD)))
        self.assertEqual(old["g3_revision"],OLD)
        self.assertEqual(current["g3_revision"],NEW)
        for a,b in zip(old["source_requests"],current["source_requests"],strict=True):
            self.assertEqual(b["revision"],NEW)
            self.assertEqual(a["function"],b["function"])
            self.assertNotEqual(a["request_id"],b["request_id"])
            self.assertEqual(b["blob"],NEW_LEDGER if b["function"]=="entriesOfKinds" else a["blob"])
        with self.assertRaises(ValueError):self.plan(dict(self.scope,source_revision="unknown"))
    def test_legacy_offset_refund_not_lost(self):
        result=self.money(self.current,row())
        self.assertEqual(result["g3_revision"],NEW)
        self.assertEqual(result["row_reviews"][0]["flags"],[])
        self.assertEqual(result["row_reviews"][0]["occurred_at"],row()["occurredAt"])
        self.assertEqual(result["units"][0]["context_allocated_cents"]["REFUND"],100)
        self.assertFalse(result["actual_receipts_authenticated"])
        self.assertFalse(result["execution_authorized"])
        with self.assertRaises(ValueError):self.money(self.scope,row())
    def test_future_and_late_known_offsets_held_invalid_liability_fails(self):
        future=self.money(self.current,row(occurredAt="2026-12-24T23:59:59-00:01"))
        self.assertIn("EVENT_AFTER_CUTOFF",future["row_reviews"][0]["flags"])
        late=self.money(self.current,row(createdAt="2026-12-24T23:59:59-00:01"))
        self.assertIn("LATE_RECORDED_CORRECTION_REVIEW",late["row_reviews"][0]["flags"])
        self.assertEqual(late["units"][0]["held_allocated_cents"]["REFUND"],100)
        for bad in ("2026-12-24T23:00:00","2026-02-30T00:00:00Z","2026-12-24T23:00:00+24:00",
                    "2026-12-24T23:00:00.1234Z","2026-12-24T23:00:00+00:60"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.money(self.current,row(occurredAt=bad))
    def test_cross_revision_receipt_rejected_and_dependent_request_pinned(self):
        q=next(x for x in self.plan(self.scope)["source_requests"] if x["function"]=="entriesOfKinds")
        with self.assertRaises(ValueError):
            review_g3_money_exports(self.p,self.e,self.c,self.current,[export(q,[row()])],[])
        q=next(x for x in self.plan(self.current)["source_requests"] if x["function"]=="fulfillmentsForOpportunity")
        r=dict(id="fixture_ful",projectId="fixture_project",opportunityId="fixture_opp",agreementId="fixture_agreement",
            kind="SUPPLIER",createdAt="2026-12-24T01:00:00Z",updatedAt="2026-12-24T02:00:00Z")
        result=review_g3_journey_exports(self.p,self.e,self.c,self.current,[export(q,[r])],[])
        self.assertEqual(result["g3_revision"],NEW)
        self.assertEqual(result["dependent_event_requests"][0]["revision"],NEW)
        self.assertFalse(result["execution_authorized"])

if __name__=="__main__":unittest.main()
