"""Synthetic native invoice fee-reconciliation topologies, no real receipts."""
import hashlib
import unittest
from execution_workbench_g3 import (prepare_g3_cohort_review, review_g3_cohort_evidence,
    G3_CURRENT_REVISION)
from test_execution_workbench_g3_revision import fixture, export, row

AT="2026-12-24T12:00:00Z"
LATE="2026-12-25T12:00:00Z"
BAL="8"*64
OTHER="9"*64
INV="fixture_invoice"

def key(kind):
    return hashlib.sha256(f"invoice-{kind}:{INV}".encode()).hexdigest()

def money(rid,kind,*,native_key=None,reference=BAL,opp="fixture_opp",at=AT,amount=100):
    return row(id=rid,kind=kind,amountCents=amount,opportunityId=opp,
        idempotencyKeySha256=native_key or hashlib.sha256(rid.encode()).hexdigest(),
        verifiedReferenceSha256=reference,occurredAt=at,createdAt=at,
        fundsAvailableAt=at if kind=="SETTLEMENT" else None)

def evaluate(rows,*,state="PAID",settlement_id=None):
    p,e,c,scope=fixture()
    scope=dict(scope,source_revision=G3_CURRENT_REVISION,
       bindings=scope["bindings"]+[dict(unit_id="fixture_b",opportunity_id="fixture_opp_other",
          binding_receipt_id="fixture_binding_b",contact_action_ids=[])])
    plan=prepare_g3_cohort_review(p,e,c,scope)
    q=next(q for q in plan["source_requests"] if q["function"]=="listInvoices" and q["args"][0]["opportunityId"]=="fixture_opp")
    inv=dict(id=INV,projectId="fixture_project",opportunityId="fixture_opp",pipelineEntryId="fixture_pipeline",
        amountCents=100,currency="USD",state=state,paymentEntryId=None,settlementEntryId=settlement_id,
        issuedAt=AT,paidAt=AT,settledAt=AT if state=="SETTLED" else None,createdAt=AT,updatedAt=AT)
    money_exports=[export(r,[x for x in rows if x["opportunityId"]==r["args"][0]["opportunityId"]])
        for r in plan["source_requests"] if r["function"]=="entriesOfKinds"]
    result=review_g3_cohort_evidence(p,e,c,scope,money_exports,[],[export(q,[inv])],[],[])
    tasks=[t for t in result["review_tasks"] if t["action"]=="REVIEW_G3_INVOICE_SETTLEMENT_FEE"]
    return result,tasks

class FeeTask(unittest.TestCase):
    def no_authority(self,result,scope):
        for field in ("actual_receipts_authenticated","assignment_authenticated","best_proven",
                      "commercial_failure_attributed","execution_authorized"):
            self.assertFalse(result[field])
        self.assertFalse(scope["fee_completeness_proven"])
        self.assertFalse(scope["cleared_net_cash_proven"])
        self.assertIsNone(result["conditional_comparison"])

    def test_paid_invoice_unlinked_native_settlement_fee_not_supplied(self):
        r,t=evaluate([money("fixture_settle","SETTLEMENT",native_key=key("settlement"))])
        self.assertEqual(len(t),1)
        s=t[0]["scope"]
        self.assertEqual(s["settlement_candidates"][0]["association"],"NATIVE_KEY_ONLY")
        self.assertEqual(s["settlement_candidates"][0]["row_id"],"fixture_settle")
        self.assertEqual(s["fee_candidates"],[])
        self.assertIn("FEE_CONTEXT_NOT_SUPPLIED_REQUIRES_OWNER_REVIEW",s["history_flags"])
        self.assertIn("SETTLEMENT_LINK_ABSENT",s["history_flags"])
        self.assertEqual(t[0]["consumer_unit_ids"],["fixture_a"])
        self.no_authority(r,s)

    def test_settled_invoice_exact_fee_and_shared_reference_do_not_bind_other_scope(self):
        r,t=evaluate([money("fixture_settle","SETTLEMENT",native_key=key("settlement")),
            money("fixture_fee","COST",native_key=key("fee"),amount=7),
            money("fixture_other_cost","COST",amount=9),
            money("fixture_unrelated","COST",opp="fixture_opp_other",amount=20)],
            state="SETTLED",settlement_id="fixture_settle")
        self.assertEqual(len(t),1)
        s=t[0]["scope"]
        self.assertEqual(s["settlement_candidates"][0]["association"],"INVOICE_LINK_AND_NATIVE_KEY")
        self.assertEqual([(x["row_id"],x["association"]) for x in s["fee_candidates"]],
            [("fixture_fee","NATIVE_KEY_AND_BALANCE_REFERENCE")])
        self.assertNotIn("fixture_unrelated",str(s))
        group=r["invoice_balance_reference_fee_groups"][0]
        self.assertEqual([x["row_id"] for x in group["fee_rows"]],["fixture_fee","fixture_other_cost"])
        self.assertEqual(s["balance_reference_groups"],[dict(balance_reference_sha256=BAL,
            settlement_row_ids=["fixture_settle"],fee_group_id=group["group_id"],
            fee_group_count=2,native_key_fee_count=1)])
        self.assertIn("BALANCE_REFERENCE_ONLY_REQUIRES_OWNER_REVIEW",s["history_flags"])
        self.no_authority(r,s)

    def test_link_native_key_disagreement_wrong_fee_reference_kept(self):
        r,t=evaluate([money("fixture_linked","SETTLEMENT",reference=BAL),
            money("fixture_native","SETTLEMENT",native_key=key("settlement"),reference=OTHER),
            money("fixture_fee","COST",native_key=key("fee"),reference="6"*64,amount=9)],
            state="SETTLED",settlement_id="fixture_linked")
        self.assertEqual(len(t),1)
        s=t[0]["scope"]
        self.assertEqual([x["association"] for x in s["settlement_candidates"]],
            ["INVOICE_LINK_ONLY","NATIVE_KEY_ONLY"])
        self.assertEqual(s["fee_candidates"][0]["association"],"NATIVE_KEY_ONLY")
        self.assertIn("SETTLEMENT_LINK_KEY_DISAGREE",s["history_flags"])
        self.assertIn("NATIVE_FEE_KEY_REFERENCE_MISMATCH",s["history_flags"])
        self.no_authority(r,s)

    def test_late_fee_cannot_be_used_as_at_cutoff_evidence(self):
        r,t=evaluate([money("fixture_settle","SETTLEMENT",native_key=key("settlement")),
            money("fixture_fee","COST",native_key=key("fee"),at=LATE,amount=11)])
        self.assertEqual(len(t),1)
        s=t[0]["scope"]
        self.assertEqual(s["fee_candidates"][0]["association"],"NATIVE_KEY_AND_BALANCE_REFERENCE")
        self.assertIn("EVENT_AFTER_CUTOFF",s["fee_candidates"][0]["flags"])
        self.assertIn("FEE_CUTOFF_REVIEW_REQUIRED",s["history_flags"])
        self.no_authority(r,s)

    def test_native_fee_without_settlement_creates_exact_missing_context_review(self):
        r,t=evaluate([money("fixture_fee","COST",native_key=key("fee"),amount=9)])
        self.assertEqual(len(t),1)
        s=t[0]["scope"]
        self.assertEqual(s["settlement_candidates"],[])
        self.assertEqual([f["row_id"] for f in s["fee_candidates"]],["fixture_fee"])
        self.assertIn("SETTLEMENT_CONTEXT_NOT_SUPPLIED_REQUIRES_OWNER_REVIEW",s["history_flags"])
        self.assertIn("NATIVE_FEE_KEY_WITHOUT_SETTLEMENT_CONTEXT",s["history_flags"])
        self.no_authority(r,s)

    def test_shared_balance_reference_factors_cost_context_once(self):
        p,e,c,scope=fixture()
        scope=dict(scope,source_revision=G3_CURRENT_REVISION)
        plan=prepare_g3_cohort_review(p,e,c,scope)
        invq=next(q for q in plan["source_requests"] if q["function"]=="listInvoices")
        moneyq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
        invoices=[];rows=[]
        for i in range(32):
            iid=f"fixture_invoice_{i}";rid=f"fixture_settlement_{i}"
            invoices.append(dict(id=iid,projectId="fixture_project",opportunityId="fixture_opp",pipelineEntryId="fixture_pipeline",
                amountCents=100,currency="USD",state="SETTLED",paymentEntryId=None,settlementEntryId=rid,
                issuedAt=AT,paidAt=AT,settledAt=AT,createdAt=AT,updatedAt=AT))
            rows.append(money(rid,"SETTLEMENT",native_key=hashlib.sha256(f"invoice-settlement:{iid}".encode()).hexdigest()))
        rows.extend(money(f"fixture_shared_fee_{i}","COST",amount=1) for i in range(64))
        result=review_g3_cohort_evidence(p,e,c,scope,[export(moneyq,rows)],[],[export(invq,invoices)],[],[])
        tasks=[t for t in result["review_tasks"] if t["action"]=="REVIEW_G3_INVOICE_SETTLEMENT_FEE"]
        self.assertEqual(len(tasks),32)
        groups=result["invoice_balance_reference_fee_groups"]
        self.assertEqual(len(groups),1)
        self.assertEqual(len(groups[0]["fee_rows"]),64)
        self.assertEqual(sum(len(t["scope"]["fee_candidates"]) for t in tasks),0)
        self.assertTrue(all(t["scope"]["balance_reference_groups"][0]["fee_group_id"]==groups[0]["group_id"]
                            and t["scope"]["balance_reference_groups"][0]["fee_group_count"]==64 for t in tasks))
        self.assertEqual(result["money_review"]["row_count"],96)
        self.no_authority(result,tasks[0]["scope"])

    def test_no_settlement_carries_no_fee_assumption_or_new_task(self):
        r,t=evaluate([money("fixture_unlinked","SETTLEMENT")])
        self.assertEqual(t,[])
        self.assertFalse(r["best_proven"])
        self.assertFalse(r["execution_authorized"])

if __name__=="__main__":unittest.main()
