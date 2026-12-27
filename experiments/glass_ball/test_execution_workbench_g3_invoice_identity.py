"""Synthetic active native invoice identity and lifecycle controls."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import prepare_g3_cohort_review
from test_execution_workbench_g3_receipt_window import case, FIXTURES, INSIDE, result
from test_execution_workbench_g3_revision import export

class InvoiceIdentity(unittest.TestCase):
    def test_active_pipeline_duplicates_are_routed_not_counted(self):
        for scope in FIXTURES:
            for mode in ("same_capture","different_capture","mixed_capture","equivalent_capture","replacement","different_pipeline"):
                with self.subTest(scope=scope,mode=mode):
                    args=list(case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE))
                    p,e,c,g=args[:4]
                    other="fixture_opp_b" if mode in ("different_capture","mixed_capture","equivalent_capture") else "fixture_opp"
                    g["bindings"].append(dict(unit_id="fixture_b",opportunity_id=other,
                        binding_receipt_id="fixture_binding_b",contact_action_ids=[]))
                    plan=prepare_g3_cohort_review(p,e,c,g)
                    first=dict(id="fixture_inv_a",projectId=g["project_id"],opportunityId="fixture_opp",
                        pipelineEntryId="fixture_pipeline",amountCents=100,currency="USD",state="PAID",
                        paymentEntryId=None,settlementEntryId=None,issuedAt=INSIDE,paidAt=INSIDE,
                        settledAt=None,createdAt=INSIDE,updatedAt=INSIDE)
                    second=dict(first,id="fixture_inv_b",opportunityId=other,
                        state="VOID" if mode=="replacement" else "ISSUED",
                        pipelineEntryId="other_pipeline" if mode=="different_pipeline" else first["pipelineEntryId"])
                    third=dict(first,id="fixture_inv_failed",state="PAID" if mode=="mixed_capture" else "FAILED")
                    rows=[first,second,third]
                    for q in plan["source_requests"]:
                        if q["function"]!="listInvoices":continue
                        ex=export(q,[r for r in rows if r["opportunityId"]==q["args"][0]["opportunityId"]])
                        if q["args"][0]["opportunityId"]=="fixture_opp_b":
                            ex["captured_at"]="2026-12-26T00:00:00.000Z" if mode=="equivalent_capture" else "2026-12-26T01:00:00Z"
                            ex["export_fingerprint"]=_fingerprint({k:v for k,v in ex.items() if k!="export_fingerprint"})
                        args[6].append(ex)
                    r=result(args)
                    tasks=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_G3_INVOICE_PIPELINE_IDENTITY"]
                    collision=mode in ("same_capture","different_capture","mixed_capture","equivalent_capture")
                    self.assertEqual(len(tasks),int(collision))
                    self.assertEqual(len(r["journey_review"]["row_reviews"]),3)
                    if collision:
                        s=tasks[0]["scope"]
                        self.assertEqual(s["pipeline_entry_id"],first["pipelineEntryId"])
                        self.assertEqual(s["active_invoice_row_ids"],[first["id"],third["id"],second["id"]] if mode=="mixed_capture" else [first["id"],second["id"]])
                        self.assertEqual(s["capture_status"],"SAME_ASSERTED_CAPTURE_ACTIVE_IDENTITY_CONFLICT" if mode in ("same_capture","equivalent_capture") else "MIXED_CAPTURE_ACTIVE_IDENTITY_AND_LIFECYCLE_REVIEW_REQUIRED" if mode=="mixed_capture" else "DIFFERENT_CAPTURES_LIFECYCLE_REVIEW_REQUIRED")
                        expected=[first["id"],third["id"]] if mode=="mixed_capture" else [first["id"],second["id"]] if mode in ("same_capture","equivalent_capture") else []
                        self.assertEqual([x["active_invoice_row_ids"] for x in s["same_capture_active_groups"]],[expected] if expected else [])
                        self.assertEqual({x["row_id"] for x in s["rows"]},{x["id"] for x in rows})
                        refs={x["row_id"]:x for x in r["journey_review"]["row_reviews"]}
                        for x in s["rows"]:
                            self.assertEqual(x["row_fingerprint"],refs[x["row_id"]]["row_fingerprint"])
                            self.assertEqual(x["export_fingerprint"],refs[x["row_id"]]["export_fingerprint"])
                        self.assertFalse(s["cleared_net_cash_proven"])
                        self.assertEqual(tasks[0]["consumer_unit_ids"],["fixture_a","fixture_b"])
                    self.assertEqual(r["conditional_comparison"],r["record_review"]["conditional_comparison"])
                    self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])
