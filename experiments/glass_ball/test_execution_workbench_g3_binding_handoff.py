"""Synthetic exact G3 binding handoff controls; no real receipt access."""
import unittest
from execution_workbench_g3 import prepare_g3_cohort_review
from test_execution_workbench_g3_receipt_window import case, FIXTURES, INSIDE, result
from test_execution_workbench_g3_revision import export

class BindingHandoff(unittest.TestCase):
    def test_exact_missing_binding_and_shared_allocation_tasks(self):
        for scope in FIXTURES:
            for mode in ("unique_missing", "shared_missing", "shared_complete", "disjoint_complete", "shared_missing_record"):
                with self.subTest(scope=scope,mode=mode):
                    args=list(case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE))
                    p,e,c,g=args[:4]
                    shared=mode.startswith("shared")
                    missing=mode in ("unique_missing","shared_missing")
                    if missing:g["bindings"][0]["binding_receipt_id"]=None
                    if mode!="unique_missing":
                        g["bindings"].append(dict(unit_id="fixture_b",
                            opportunity_id="fixture_opp" if shared else "fixture_other",
                            binding_receipt_id="fixture_binding_b",contact_action_ids=[]))
                    if mode=="shared_missing_record":args[8]=args[8][:-1]
                    plan=prepare_g3_cohort_review(p,e,c,g)
                    r=result(args)
                    binding=[t for t in r["review_tasks"] if t["action"]=="RESOLVE_UNIT_SOURCE_IDENTITY"
                        and t["scope"]["unit_id"]=="fixture_a"]
                    self.assertEqual(len(binding),int(missing))
                    if missing:
                        s=binding[0]["scope"]
                        self.assertEqual(s["opportunity_id"],"fixture_opp")
                        self.assertTrue(s["binding_receipt_missing"])
                        self.assertEqual(s["review_request_fingerprint"],plan["review_request_fingerprint"])
                        self.assertFalse(s["binding_authenticated"])
                        self.assertEqual(binding[0]["consumer_unit_ids"],["fixture_a"])
                    group=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_G3_SHARED_OPPORTUNITY_ALLOCATION"]
                    self.assertEqual(len(group),int(shared))
                    if shared:
                        t=group[0];s=t["scope"]
                        self.assertEqual(s["opportunity_id"],"fixture_opp")
                        self.assertEqual(t["consumer_unit_ids"],["fixture_a","fixture_b"])
                        self.assertEqual([m["unit_id"] for m in s["binding_members"]],t["consumer_unit_ids"])
                        self.assertEqual([m["binding_receipt_missing"] for m in s["binding_members"]],[missing,False])
                        self.assertEqual(s["money_review_fingerprint"],r["money_review"]["money_review_fingerprint"])
                        self.assertEqual(s["journey_review_fingerprint"],r["journey_review"]["journey_review_fingerprint"])
                        self.assertEqual(s["review_request_fingerprint"],plan["review_request_fingerprint"])
                        self.assertEqual(s["record_review_fingerprint"],r["record_review"]["record_review_fingerprint"])
                        self.assertEqual(set(s["source_request_ids"]),{q["request_id"] for q in r["source_requests"]})
                        self.assertFalse(s["allocation_authenticated"])
                    self.assertFalse(r["actual_receipts_authenticated"])
                    self.assertFalse(r["execution_authorized"])
                    self.assertEqual(r["conditional_comparison"],r["record_review"]["conditional_comparison"])

    def test_missing_receipt_and_unresolved_contact_are_one_task(self):
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                args=list(case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE))
                args[3]["bindings"][0].update(binding_receipt_id=None,contact_action_ids=["fixture_contact"])
                r=result(args)
                tasks=[t for t in r["review_tasks"] if t["action"]=="RESOLVE_UNIT_SOURCE_IDENTITY"
                    and t["scope"]["unit_id"]=="fixture_a"]
                self.assertEqual(len(tasks),1)
                self.assertTrue(tasks[0]["scope"]["binding_receipt_missing"])
                self.assertEqual(tasks[0]["scope"]["unresolved_contact_ids"],["fixture_contact"])
                self.assertFalse(r["actual_receipts_authenticated"])

if __name__=="__main__":unittest.main()
