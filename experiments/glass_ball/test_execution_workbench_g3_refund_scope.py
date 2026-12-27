"""Synthetic exact-scope refund reconciliation; no authenticated outcome."""
import unittest
from execution_workbench_g3 import prepare_g3_cohort_review, review_g3_journey_exports
from test_execution_workbench_g3_revision import export
from test_execution_workbench_g3_receipt_window import case, FIXTURES, INSIDE, CLOSE, result
from test_execution_workbench_g3_refund_tasks import BEFORE, LATE, KEY, OTHER

AUTH=("REFUND_AUTHORIZED",KEY,700,BEFORE)
UNKNOWN=("REFUND_UNKNOWN",KEY,None,BEFORE)
LATE_CONFIRM=("REFUND_CONFIRMED",KEY,700,LATE)

def with_history(scope, history, *, declared="0", shared=False, second_declared="0",
                 partial=False, paid_refund="0", omit_unit=False, parent_created="2026-12-23T00:00:00Z"):
    args=list(case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE))
    p,e,c,g=args[:4]
    if shared:
        g=dict(g,bindings=g["bindings"]+[dict(unit_id="fixture_b",opportunity_id="fixture_opp",
            binding_receipt_id="fixture_binding_b",contact_action_ids=[])])
        args[3]=g
    records=args[-1]
    records[0]["outstanding_refund_obligations"]=declared
    records[0]["paid_refunds"]=paid_refund
    if second_declared!="0":
        b=records[1]
        b.update(sale_status="PAID",fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET",
                 customer_payments="10",settled_receipts="0",outstanding_refund_obligations=second_declared)
    if omit_unit:args[-1]=records[:1]
    plan=prepare_g3_cohort_review(p,e,c,g)
    q=next(q for q in plan["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
    fid="fixture_ful"
    args[6]=[export(q,[dict(id=fid,projectId="fixture_project",opportunityId="fixture_opp",
        agreementId="fixture_agreement",kind="SUPPLIER",createdAt=parent_created,updatedAt=max(BEFORE,parent_created))])]
    q=review_g3_journey_exports(p,e,c,g,args[6],[])["dependent_event_requests"][0]
    rows=[dict(id=f"{fid}_evt_{i}",projectId="fixture_project",opportunityId="fixture_opp",
        fulfillmentId=fid,kind=kind,amountCents=amount,refundKeySha256=key,
        recordedBySha256="c"*64,requestKeySha256=f"{i+1:064x}",createdAt=at)
        for i,(kind,key,amount,at) in enumerate(history)]
    ev=export(q,rows)
    if partial:
        from execution_intelligence import _fingerprint
        ev["claimed_complete_history"]=False
        ev["export_fingerprint"]=_fingerprint({k:v for k,v in ev.items() if k!="export_fingerprint"})
    args[7]=[ev]
    return args

def conflicts(r):
    return [t for t in r["review_tasks"] if t["action"]=="RECONCILE_DECLARED_REFUND_SCOPE"]

class RefundScope(unittest.TestCase):
    def test_four_mechanisms_positive_unknown_late_confirm_blocks_false_comparison(self):
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                args=with_history(scope,[AUTH,UNKNOWN,LATE_CONFIRM]);r=result(args)
                self.assertIsNone(r["conditional_comparison"])
                self.assertIsNotNone(r["record_review"]["conditional_comparison"])
                self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
                self.assertEqual(len(conflicts(r)),1)
                t=conflicts(r)[0];s=t["scope"]
                self.assertEqual(t["consumer_unit_ids"],["fixture_a"])
                self.assertEqual(s["authorization_amount_cents"],700)
                self.assertEqual(s["declared_paid_plus_outstanding_cents"],0)
                self.assertEqual(s["refund_key_sha256"],KEY)
                self.assertEqual([x["timing"] for x in s["events"]],
                                 ["AT_OR_BEFORE_CUTOFF","AT_OR_BEFORE_CUTOFF","AFTER_CUTOFF"])
                self.assertEqual(len(r["journey_review"]["event_reviews"]),3)
                self.assertEqual(len(r["record_review"]["unit_reviews"]),2)
                self.assertFalse(r["actual_receipts_authenticated"])
                self.assertFalse(r["execution_authorized"])
    def test_aggregate_scope_not_per_unit_or_arm(self):
        for dec,second,hold in (("3","4",False),("3","3",True),("0","6",True)):
            with self.subTest(dec=dec,second=second):
                r=result(with_history(FIXTURES[0],[AUTH,UNKNOWN,LATE_CONFIRM],
                                      declared=dec,shared=True,second_declared=second))
                self.assertEqual(bool(conflicts(r)),hold)
                self.assertEqual(r["conditional_comparison"] is None,hold)
                if hold:self.assertEqual(conflicts(r)[0]["consumer_unit_ids"],["fixture_a","fixture_b"])
        # Unrelated unit's declaration cannot cover this bounded refund scope.
        r=result(with_history(FIXTURES[0],[AUTH,UNKNOWN],second_declared="7"))
        self.assertIsNone(r["conditional_comparison"])
        self.assertEqual(conflicts(r)[0]["consumer_unit_ids"],["fixture_a"])
    def test_exact_boundaries_and_no_double_count(self):
        for history,declared,paid,hold in (
            ([AUTH],"0","0",True),
            ([("REFUND_AUTHORIZED",KEY,700,CLOSE)],"0","0",True),
            ([AUTH,UNKNOWN,LATE_CONFIRM],"5","2",False),
            ([AUTH,UNKNOWN],"8","0",False),
            ([AUTH,("REFUND_CONFIRMED",KEY,700,CLOSE)],"0","0",False),
            ([AUTH,("REFUND_FAILED",KEY,None,BEFORE)],"0","0",False),
            ([("REFUND_AUTHORIZED",KEY,700,LATE)],"0","0",False),
            ([AUTH,AUTH,UNKNOWN],"7","0",False),
            ([("REFUND_AUTHORIZED",None,700,BEFORE)],"0","0",False),
            ([("REFUND_AUTHORIZED",KEY,0,BEFORE),UNKNOWN],"0","0",False)):
            with self.subTest(history=history,declared=declared,paid=paid):
                r=result(with_history(FIXTURES[0],history,declared=declared,paid_refund=paid))
                self.assertEqual(bool(conflicts(r)),hold)
                self.assertTrue(any(t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY" for t in r["review_tasks"]))
                self.assertEqual(len(r["journey_review"]["event_reviews"]),len(history))
        r=result(with_history(FIXTURES[1],[AUTH,UNKNOWN],shared=True,omit_unit=True))
        self.assertFalse(conflicts(r))
        self.assertIsNone(r["conditional_comparison"]) # already incomplete
        r=result(with_history(FIXTURES[1],[AUTH,UNKNOWN],partial=True))
        self.assertFalse(conflicts(r)) # source is partial, no exact full-cutoff contradiction inferred
        self.assertTrue(any(t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY" for t in r["review_tasks"]))
        r=result(with_history(FIXTURES[1],[AUTH,UNKNOWN],parent_created="2026-12-24T12:30:00Z"))
        self.assertFalse(conflicts(r)) # malformed chronology is retained for owner review
        self.assertEqual(len(r["journey_review"]["event_reviews"]),2)
        r=result(with_history(FIXTURES[1],[AUTH,("REFUND_UNKNOWN",KEY,None,"2026-12-24T01:00:00Z")]))
        self.assertFalse(conflicts(r)) # impossible ordered history is not assigned a liability
        self.assertEqual(len(r["journey_review"]["event_reviews"]),2)

if __name__=="__main__":unittest.main()
