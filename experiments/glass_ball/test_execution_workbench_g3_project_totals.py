"""Controlled project aggregate review; no authentic cash or receipts."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import (prepare_g3_cohort_review,review_g3_cohort_evidence,
    G3_CURRENT_REVISION,G3_REVISION)
from execution_workbench_cli import dispatch
from test_execution_workbench_g3_revision import fixture, export, row

def setup(*,revision=G3_CURRENT_REVISION,empty=False):
    p,e,c,s=fixture();s=dict(s,source_revision=revision,bindings=[] if empty else s["bindings"])
    plan=prepare_g3_cohort_review(p,e,c,s)
    q=next((r for r in plan["source_requests"] if r["function"]=="entriesOfKinds"),None)
    mx=[] if q is None else [export(q,[
        row(id="fixture_cost",kind="COST",amountCents=100,idempotencyKeySha256="1"*64,occurredAt="2026-12-24T12:00:00Z"),
        row(id="fixture_late_cost",kind="COST",amountCents=400,idempotencyKeySha256="5"*64,
            occurredAt="2026-12-24T23:00:00Z",createdAt="2026-12-25T12:00:00Z"),
        row(id="fixture_commit",kind="UNPAID_COMMITMENT",amountCents=30,idempotencyKeySha256="6"*64,occurredAt="2026-12-24T12:00:00Z")])]
    args=(p,e,c,s,mx,[],[],[],[])
    initial=review_g3_cohort_evidence(*args)
    task=next(t for t in initial["review_tasks"] if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
    return args,task["scope"]["owner_coverage"]["project_total_request"]

def aggregate(q,totals,*,complete=True,captured="2026-12-26T00:00:00Z",**override):
    x=dict(request_id=q["request_id"],source_revision=q["revision"],source_blob=q["blob"],
        project_id=q["project_id"],currency=q["currency"],cutoff=q["cutoff"],captured_at=captured,
        claimed_complete_as_of=complete,totals_by_kind=totals)
    x.update(override)
    return dict(x,export_fingerprint=_fingerprint(x))

class ProjectTotals(unittest.TestCase):
    def hold(self,result):
        for k in ("actual_receipts_authenticated","assignment_authenticated","best_proven",
                  "commercial_failure_attributed","execution_authorized"):
            self.assertFalse(result[k])
        review=result["project_cost_total_review"]
        self.assertFalse(review["unit_allocations_proven"])
        self.assertFalse(review["unit_cost_completeness_proven"])

    def test_positive_residual_not_attributed_and_late_row_retained(self):
        args,q=setup()
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":175,"UNPAID_COMMITMENT":30}))
        cost=r["project_cost_total_review"]["kind_reviews"]["COST"]
        self.assertEqual(cost["scoped_at_cutoff_raw_cents"],100)
        self.assertEqual(cost["unreconciled_project_minus_scoped_cents"],75)
        self.assertEqual(cost["status"],"PROJECT_RESIDUAL_SCOPE_RECONCILIATION_REQUIRED")
        self.assertEqual(r["project_cost_total_review"]["kind_reviews"]["UNPAID_COMMITMENT"]["status"],
                         "RAW_TOTALS_MATCH_NOT_COST_COMPLETENESS")
        self.assertEqual(len(r["money_review"]["row_reviews"]),3)
        self.assertIn("LATE_RECORDED_CORRECTION_REVIEW",r["money_review"]["row_reviews"][1]["flags"])
        self.hold(r)

    def test_exact_asserted_project_total_smaller_than_known_scope_holds(self):
        args,q=setup()
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":50,"UNPAID_COMMITMENT":30}))
        check=r["project_cost_total_review"]["kind_reviews"]["COST"]
        self.assertEqual(check["status"],"PROJECT_TOTAL_BELOW_SCOPED_RAW_CONTEXT")
        self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(r["conditional_comparison"])
        self.hold(r)

    def test_contradiction_suppresses_only_consolidated_conditional_diagnostic(self):
        args,q=setup()
        records=[dict(unit_id="fixture_"+x,arm=arm,complete=True,sale_status="NO_SALE",
            fulfillment_status="NOT_APPLICABLE",customer_outcome="NOT_APPLICABLE",compliance="MET",
            reliability="MET",complaints=0,customer_payments="0",settled_receipts="0",paid_refunds="0",
            paid_costs="0",unpaid_cost_commitments="0",outstanding_refund_obligations="0",
            human_minutes=1,receipt_ids=["fixture_record_"+x]) for x,arm in (("a","control"),("b","variant"))]
        args=(*args[:-1],records)
        base=review_g3_cohort_evidence(*args)
        self.assertIsNotNone(base["conditional_comparison"])
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":50}))
        self.assertIsNotNone(r["record_review"]["conditional_comparison"])
        self.assertIsNone(r["conditional_comparison"])
        self.hold(r)

    def test_early_capture_future_occurrence_before_cutoff_matches_native_raw_scope(self):
        args,q=setup()
        native=next(r for r in prepare_g3_cohort_review(*args[:4])["source_requests"] if r["function"]=="entriesOfKinds")
        ex=export(native,[row(id="fixture_future_at_capture",kind="COST",amountCents=100,
            occurredAt="2026-12-24T22:00:00Z",createdAt="2026-12-24T11:00:00Z")])
        ex["captured_at"]="2026-12-24T12:00:00Z"
        ex["export_fingerprint"]=_fingerprint({k:v for k,v in ex.items() if k!="export_fingerprint"})
        args=(*args[:4],[ex],*args[5:])
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":50}))
        self.assertIn("EVENT_AFTER_CAPTURE",r["money_review"]["row_reviews"][0]["flags"])
        check=r["project_cost_total_review"]["kind_reviews"]["COST"]
        self.assertEqual(check["scoped_at_cutoff_raw_cents"],100)
        self.assertEqual(check["status"],"PROJECT_TOTAL_BELOW_SCOPED_RAW_CONTEXT")
        self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.hold(r)

    def test_raw_sum_outside_native_safe_range_not_asserted_as_contradiction(self):
        args,q=setup()
        native=next(r for r in prepare_g3_cohort_review(*args[:4])["source_requests"] if r["function"]=="entriesOfKinds")
        mx=[export(native,[row(id=f"fixture_cost_{i}",kind="COST",amountCents=2**53-1,
                idempotencyKeySha256=f"{i+1:064x}",occurredAt="2026-12-24T12:00:00Z") for i in range(2)])]
        args=(*args[:4],mx,*args[5:])
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":2**53-1}))
        check=r["project_cost_total_review"]["kind_reviews"]["COST"]
        self.assertEqual(check["status"],"SCOPED_RAW_SUM_OUTSIDE_NATIVE_SAFE_RANGE")
        self.assertIsNone(check["unreconciled_project_minus_scoped_cents"])
        self.assertFalse(r["project_cost_total_review"]["asserted_context_contradiction"])
        self.hold(r)

    def test_partial_early_and_absent_kinds_never_become_zero(self):
        args,q=setup()
        for ex in (aggregate(q,{"COST":50},complete=False),aggregate(q,{"COST":50},captured="2026-12-24T23:00:00Z")):
            r=review_g3_cohort_evidence(*args,project_total_export=ex)
            cost=r["project_cost_total_review"]["kind_reviews"]["COST"]
            self.assertEqual(cost["status"],"PARTIAL_OR_EARLY_PROJECT_TOTAL_CONTEXT")
            self.assertIsNone(cost["unreconciled_project_minus_scoped_cents"])
            self.assertNotEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
            self.hold(r)
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":100}))
        check=r["project_cost_total_review"]["kind_reviews"]["UNPAID_COMMITMENT"]
        self.assertEqual(check["status"],"PROJECT_KIND_NOT_SUPPLIED_OWNER_REVIEW_REQUIRED")
        self.assertIsNone(check["project_total_cents"])
        self.hold(r)

    def test_wrong_scope_revision_and_legacy_no_request_fail_closed_cli_parity(self):
        args,q=setup();ex=aggregate(q,{"COST":100})
        keys=("packet","experiment","design","g3_scope","money_exports","allocations","journey_exports","event_exports","records")
        envelope=dict(zip(keys,args),operation="review_g3_cohort_evidence",project_total_export=ex)
        self.assertEqual(dispatch(envelope),review_g3_cohort_evidence(*args,project_total_export=ex))
        self.assertEqual(dispatch({k:v for k,v in envelope.items() if k!="project_total_export"}),review_g3_cohort_evidence(*args))
        with self.assertRaises(ValueError):
            review_g3_cohort_evidence(*args,project_total_export=dict(ex,totals_by_kind={"COST":999}))
        for changes in (dict(request_id="wrong"),dict(source_revision=G3_REVISION),dict(source_blob="wrong"),dict(project_id="other_project"),dict(currency="EUR"),dict(cutoff="2026-12-24T00:00:00Z")):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":100},**changes))
        for totals in ({"BOGUS":100},{"COST":-1},{"COST":True},{"COST":2**53},{"COST":1.2}):
            with self.subTest(totals=totals),self.assertRaises(ValueError):
                review_g3_cohort_evidence(*args,project_total_export=aggregate(q,totals))
        for options in (dict(revision=G3_REVISION),dict(empty=True)):
            old,_=setup(**options)
            with self.assertRaises(ValueError):
                review_g3_cohort_evidence(*old,project_total_export=ex)

if __name__=="__main__":unittest.main()
