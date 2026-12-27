"""Controlled held-out refund review topology, not authenticated receipts."""
import unittest
from execution_workbench_g3 import (
    prepare_g3_cohort_review, review_g3_journey_exports,
    review_g3_cohort_evidence, G3_CURRENT_REVISION,
)
from test_execution_workbench_g3_revision import fixture, export

BEFORE = "2026-12-24T12:00:00Z"
LATE = "2026-12-25T12:00:00Z"
KEY = "a" * 64
OTHER = "b" * 64

def context(mechanism, histories):
    p,e,c,scope=fixture()
    # Both preassigned units share an opportunity; the refund key does not
    # allocate that obligation to either unit or arm.
    scope=dict(scope,source_revision=G3_CURRENT_REVISION,
       bindings=scope["bindings"]+[dict(unit_id="fixture_b",opportunity_id="fixture_opp",
          binding_receipt_id="fixture_binding_b",contact_action_ids=[])])
    plan=prepare_g3_cohort_review(p,e,c,scope)
    q=next(q for q in plan["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
    fulfillments=[dict(id=fid,projectId="fixture_project",opportunityId="fixture_opp",
        agreementId="fixture_agreement_"+fid,kind=mechanism,createdAt=BEFORE,updatedAt=BEFORE)
        for fid in histories]
    journeys=[export(q,fulfillments)]
    dep=review_g3_journey_exports(p,e,c,scope,journeys,[])["dependent_event_requests"]
    event_exports=[]
    for request in dep:
        fid=request["args"][0]
        rows=[dict(id=f"{fid}_evt_{i}",projectId="fixture_project",opportunityId="fixture_opp",
          fulfillmentId=fid,kind=kind,amountCents=amount,refundKeySha256=key,
          recordedBySha256="c"*64,requestKeySha256=f"{i+1:064x}",createdAt=at)
          for i,(kind,key,amount,at) in enumerate(histories[fid])]
        event_exports.append(export(request,rows))
    result=review_g3_cohort_evidence(p,e,c,scope,[],[],journeys,event_exports,[])
    tasks=[x for x in result["review_tasks"] if x["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY"]
    return result,tasks

class RefundTasks(unittest.TestCase):
    def check_no_authority(self, result):
        for field in ("actual_receipts_authenticated","assignment_authenticated","best_proven",
                      "commercial_failure_attributed","execution_authorized"):
            self.assertFalse(result[field])
        self.assertIsNone(result["conditional_comparison"])  # no unit records submitted

    def test_unknown_at_cutoff_late_confirmation_kept_separate(self):
        result,tasks=context("SUPPLIER",{"fixture_ful":[
            ("REFUND_AUTHORIZED",KEY,700,BEFORE),("REFUND_UNKNOWN",KEY,None,BEFORE),
            ("REFUND_CONFIRMED",KEY,700,LATE)]})
        self.assertEqual(len(tasks),1)
        task=tasks[0]; scope=task["scope"]
        self.assertEqual(scope["refund_key_sha256"],KEY)
        self.assertEqual(scope["fulfillment_id"],"fixture_ful")
        self.assertEqual([r["kind"] for r in scope["events"]],
                         ["REFUND_AUTHORIZED","REFUND_UNKNOWN","REFUND_CONFIRMED"])
        self.assertEqual([r["timing"] for r in scope["events"]],
                         ["AT_OR_BEFORE_CUTOFF","AT_OR_BEFORE_CUTOFF","AFTER_CUTOFF"])
        self.assertEqual(scope["history_flags"],["POST_CUTOFF_CONTEXT_REQUIRES_SEPARATE_REVIEW"])
        self.assertEqual(task["consumer_unit_ids"],["fixture_a","fixture_b"])
        self.assertEqual(scope["owner_review"],"READ_OBLIGATION_AND_OWED_BACK_AS_OF_CUTOFF")
        self.assertFalse(scope["obligation_closure_proven"])
        self.check_no_authority(result)

    def test_hash_reuse_across_fulfillments_and_distinct_keys_are_separate(self):
        result,tasks=context("SOFTWARE",{
            "fixture_ful_1":[("REFUND_AUTHORIZED",KEY,50,BEFORE),("REFUND_CONFIRMED",KEY,50,BEFORE),
                ("REFUND_AUTHORIZED",OTHER,90,BEFORE)],
            "fixture_ful_2":[("REFUND_AUTHORIZED",KEY,60,BEFORE),("REFUND_FAILED",KEY,None,BEFORE)]})
        self.assertEqual([(x["scope"]["fulfillment_id"],x["scope"]["refund_key_sha256"])
                         for x in tasks],[("fixture_ful_1",KEY),("fixture_ful_1",OTHER),("fixture_ful_2",KEY)])
        self.assertEqual(len({t["task_id"] for t in tasks}),3)
        self.assertTrue(all(not x["scope"]["obligation_closure_proven"] for x in tasks))
        self.check_no_authority(result)

    def test_missing_key_and_missing_authorization_preserved_and_nonrefund_ignored(self):
        result,tasks=context("PERSON",{"fixture_ful":[
            ("REFUND_UNKNOWN",None,None,BEFORE),("REFUND_CONFIRMED",KEY,40,BEFORE),
            ("WORK_COMPLETE",None,None,BEFORE),("REFUND_AUTHORIZED",OTHER,50,BEFORE),
            ("REFUND_AUTHORIZED",OTHER,50,BEFORE)]})
        self.assertEqual(len(tasks),3)
        by_key={x["scope"]["refund_key_sha256"]:x["scope"] for x in tasks}
        self.assertEqual(by_key[None]["history_flags"],["MISSING_REFUND_KEY","NO_AUTHORIZATION_AT_OR_BEFORE_CUTOFF"])
        self.assertEqual(by_key[KEY]["history_flags"],["NO_AUTHORIZATION_AT_OR_BEFORE_CUTOFF"])
        self.assertEqual(by_key[OTHER]["history_flags"],["MULTIPLE_AUTHORIZATIONS_AT_OR_BEFORE_CUTOFF"])
        self.assertEqual(len(result["journey_review"]["event_reviews"]),5)
        self.assertTrue(all(not x["obligation_closure_proven"] for x in by_key.values()))
        self.check_no_authority(result)

    def test_pre_start_liability_and_late_authorization_are_distinct(self):
        result,tasks=context("RESEARCH",{"fixture_ful":[
            ("REFUND_AUTHORIZED",KEY,200,"2026-12-23T15:00:00Z"),
            ("REFUND_UNKNOWN",KEY,None,BEFORE),
            ("REFUND_AUTHORIZED",OTHER,300,LATE),
            ("REFUND_UNKNOWN",None,None,BEFORE),("REFUND_FAILED",None,None,BEFORE)]})
        self.assertEqual(len(tasks),4)
        self.assertEqual(tasks[0]["scope"]["history_flags"],[])
        self.assertIn("ROW_BEFORE_EXPERIMENT_START",tasks[0]["scope"]["events"][0]["flags"])
        self.assertEqual(tasks[1]["scope"]["history_flags"],
            ["NO_AUTHORIZATION_AT_OR_BEFORE_CUTOFF","POST_CUTOFF_CONTEXT_REQUIRES_SEPARATE_REVIEW"])
        self.assertNotEqual(tasks[2]["task_id"],tasks[3]["task_id"])
        self.check_no_authority(result)

if __name__=="__main__":unittest.main()
