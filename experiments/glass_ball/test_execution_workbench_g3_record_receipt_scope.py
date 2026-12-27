"""Synthetic declared record receipt scope checks; no real evidence access."""
import unittest
from execution_workbench_g3 import review_g3_cohort_records
from execution_intelligence import _fingerprint
from test_execution_workbench_g3_receipt_window import case,FIXTURES,INSIDE,BEFORE,result

class RecordReceiptScope(unittest.TestCase):
    def test_two_adapters_route_foreign_receipts_without_implying_cash(self):
        for scope in FIXTURES:
            for mode in ("foreign_allocation","foreign_shared_allocation","foreign_binding",
                         "same_unit_binding","same_unit_allocation","held_foreign_allocation","absent_owner_record"):
                with self.subTest(scope=scope,mode=mode):
                    at=BEFORE if mode=="held_foreign_allocation" else INSIDE
                    args=list(case(scope,payment=at,settlement=INSIDE,availability=INSIDE))
                    g=args[3];records=args[-1]
                    if mode=="foreign_shared_allocation":
                        g["bindings"].append(dict(unit_id="fixture_b",opportunity_id="fixture_opp",
                            binding_receipt_id="fixture_binding_b",contact_action_ids=[]))
                    foreign=mode in ("foreign_allocation","foreign_shared_allocation","held_foreign_allocation","absent_owner_record")
                    binding=mode=="foreign_binding"
                    receipt=args[5][0]["allocation_receipt_id"] if foreign else g["bindings"][0]["binding_receipt_id"]
                    if foreign:
                        records[0]["receipt_ids"].remove(receipt)
                        records[1]["receipt_ids"].append(receipt)
                    if mode=="absent_owner_record":args[8]=records[1:]
                    elif binding:records[1]["receipt_ids"].append(receipt)
                    elif mode=="same_unit_binding":records[0]["receipt_ids"].append(receipt)
                    out=result(args)
                    direct=review_g3_cohort_records(*args[:6],args[8])
                    self.assertEqual(out["record_review"],direct)
                    reviews=direct.get("receipt_reference_reviews",[])
                    self.assertEqual(len(reviews),int(foreign or binding))
                    if foreign or binding:
                        ref=reviews[0]
                        self.assertEqual(ref["receipt_id"],receipt)
                        self.assertEqual(ref["owner_unit_id"],"fixture_a")
                        self.assertEqual(ref["record_unit_id"],"fixture_b")
                        self.assertEqual(ref["record_fingerprint"],_fingerprint(records[1]))
                        self.assertFalse(ref["receipt_authenticated"])
                        act="RECONCILE_G3_RECORD_ALLOCATION_RECEIPT_SCOPE" if foreign else "REVIEW_G3_RECORD_BINDING_RECEIPT_CONTEXT"
                        tasks=[t for t in out["review_tasks"] if t["action"]==act]
                        self.assertEqual(len(tasks),1)
                        self.assertEqual(tasks[0]["scope"],ref)
                        self.assertEqual(tasks[0]["consumer_unit_ids"],["fixture_a","fixture_b"])
                        self.assertEqual(ref["status"],"FOREIGN_UNIT_ALLOCATION_RECEIPT_REFERENCE" if foreign else "FOREIGN_UNIT_BINDING_RECEIPT_CONTEXT_REVIEW")
                    if foreign:
                        self.assertEqual(ref["allocation"],args[5][0])
                        self.assertEqual(ref["row_fingerprint"],out["money_review"]["row_reviews"][0]["row_fingerprint"])
                        self.assertIsNone(direct["conditional_comparison"])
                        self.assertIsNone(out["conditional_comparison"])
                        expected="COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS" if mode=="absent_owner_record" else "RECONCILE_RECEIPT_WINDOW_ATTRIBUTION" if mode=="held_foreign_allocation" else "RECONCILE_RECORD_ALLOCATION_RECEIPT_SCOPE"
                        self.assertEqual(direct["review_route"],expected)
                    else:
                        self.assertIsNotNone(direct["conditional_comparison"])
                        self.assertEqual(out["conditional_comparison"],direct["conditional_comparison"])
                    self.assertFalse(out["actual_receipts_authenticated"])
                    self.assertFalse(out["execution_authorized"])

if __name__=="__main__":unittest.main()
