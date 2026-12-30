"""Known zero native append-only rows are retained, never positive receipts."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import (
    G3_REVISION, G3_CURRENT_REVISION, G3_ISOLATED_03AF_REVISION,
    prepare_g3_cohort_review, review_g3_cohort_evidence,
    review_g3_money_exports, review_g3_cohort_records,
)
from test_execution_workbench_g3 import setup, money_export, money_row, alloc
from test_execution_workbench_cohort import fixture

REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)
ZERO_KINDS=("COST","CUSTOMER_PAYMENT","SETTLEMENT","REFUND","UNPAID_COMMITMENT")


def context(rev):
    p,e,_,d,g3=setup()
    scope=dict(g3,source_revision=rev)
    plan=prepare_g3_cohort_review(p,e,d,scope)
    q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
    _,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    return p,e,d,scope,q,records


class NativeZeroRows(unittest.TestCase):
    def test_native_zero_rows_preserve_positive_context_without_comparison(self):
        for rev in REVISIONS:
            p,e,d,scope,q,records=context(rev)
            for kind in ZERO_KINDS:
                with self.subTest(rev=rev,kind=kind):
                    rows=[money_row("zero",kind,0,ref="zero-ref"),
                          money_row("cost","COST",100)]
                    ex=money_export(q,rows)
                    allocations=[alloc("cost","c1",100)]
                    money=review_g3_money_exports(p,e,d,scope,[ex],allocations)
                    r=next(r for r in money["row_reviews"] if r["row_id"]=="zero")
                    self.assertIn("ZERO_NATIVE_AMOUNT_REVIEW_REQUIRED",r["flags"])
                    self.assertEqual(r["allocation_status"],"ZERO_AMOUNT_SOURCE_CONTEXT_REVIEW")
                    self.assertEqual((r["allocated_cents"],r["unallocated_cents"]),(0,0))
                    self.assertFalse(r["allocations"])
                    self.assertEqual(money["units"][0]["context_allocated_cents"]["COST"],100)
                    self.assertFalse(money["actual_receipts_authenticated"])
                    record=review_g3_cohort_records(p,e,d,scope,[ex],allocations,records)
                    joined=review_g3_cohort_evidence(p,e,d,scope,[ex],allocations,[],[],records)
                    self.assertIsNone(record["conditional_comparison"])
                    self.assertIsNone(joined["conditional_comparison"])
                    t=[t for t in joined["review_tasks"] if t["action"]=="RECONCILE_G3_ZERO_AMOUNT_ROW"]
                    self.assertEqual(len(t),1)
                    self.assertEqual(t[0]["scope"]["row_id"],"zero")
                    self.assertEqual(set(t[0]["consumer_unit_ids"]),{"c1","c2"})
                    self.assertFalse(joined["best_proven"])
                    for amount in (0,1):
                        with self.assertRaises(ValueError):
                            review_g3_money_exports(p,e,d,scope,[ex],[alloc("zero","c1",amount)])

    def test_project_only_zero_cost_keeps_scope_and_deduplicates_scoped_capture(self):
        for rev in REVISIONS:
            p,e,d,scope,q,records=context(rev)
            zero=money_row("zero","COST",0)
            for also_scoped in (False,True):
                with self.subTest(rev=rev,also_scoped=also_scoped):
                    row=dict(zero,opportunityId="opp-one" if also_scoped else None)
                    ex=money_export(q,[zero]) if also_scoped else None
                    def run(project=None):
                        return review_g3_cohort_evidence(p,e,d,scope,[ex] if ex else [],[],[],[],records,project_row_export=project)
                    c=next(t["scope"]["owner_coverage"] for t in run()["review_tasks"]
                           if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
                    projection=money_export(c["bounded_row_context"],[row],complete=False)
                    joined=run(projection)
                    result=joined["project_cost_row_review"]
                    self.assertIn("ZERO_NATIVE_AMOUNT_REVIEW_REQUIRED",result["row_reviews"][0]["flags"])
                    self.assertEqual(result["row_reviews"][0]["amount_cents"],0)
                    self.assertFalse(result["unit_cost_completeness_proven"])
                    self.assertIsNone(joined["conditional_comparison"])
                    t=[t for t in joined["review_tasks"] if t["action"]=="RECONCILE_G3_ZERO_AMOUNT_ROW"]
                    self.assertEqual(len(t),1)
                    self.assertEqual(t[0]["scope"]["row_id"],"zero")
                    self.assertEqual(result["duplicate_scoped_row_ids"],["zero"] if also_scoped else [])

    def test_legacy_zero_negative_unsafe_and_boolean_still_fail_closed(self):
        for rev in (*REVISIONS,G3_REVISION):
            p,e,d,scope,q,_=context(rev)
            for amount in (-1,True,0.0,2**53,*([0] if rev==G3_REVISION else [])):
                with self.subTest(rev=rev,amount=amount),self.assertRaises(ValueError):
                    review_g3_money_exports(p,e,d,scope,[money_export(q,[money_row("bad","COST",amount)])],[])
