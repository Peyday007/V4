"""Retain timestamp-shaped native invalid clearance as exact held context."""
import unittest
from execution_workbench_g3 import (
    G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION,G3_REVISION,G3_DEPLOYED_CONTRACT_REVISIONS,
    prepare_g3_cohort_review,review_g3_money_exports,review_g3_cohort_records,review_g3_cohort_evidence,
)
from test_execution_workbench_g3 import setup,money_row,money_export,alloc
from test_execution_workbench_cohort import fixture

REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)
MALFORMED=("2026-12-26T12:00:00","2026-12-26T12:00:00+24:00",
           "2026-12-26T12:00:00.1234Z","2026-02-30T12:00:00Z","")


def context(rev):
    p,e,_,d,g3=setup()
    scope=dict(g3,source_revision=rev)
    plan=prepare_g3_cohort_review(p,e,d,scope)
    q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and
           q["args"][0]["opportunityId"]=="opp-two")
    _,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    return p,e,d,scope,q,records


class InvalidNativeClearance(unittest.TestCase):
    def test_exact_held_row_retains_other_positive_context(self):
        for rev in REVISIONS:
            p,e,d,scope,q,records=context(rev)
            for value in MALFORMED:
                with self.subTest(rev=rev,value=value):
                    rows=[money_row("settlement","SETTLEMENT",5000,opp="opp-two",ref="native-s",available=value),
                          money_row("good-cost","COST",100,opp="opp-two")]
                    ex=money_export(q,rows)
                    allocations=[alloc("settlement","v1",5000),alloc("good-cost","v1",100)]
                    r=review_g3_money_exports(p,e,d,scope,[ex],allocations)
                    s=next(x for x in r["row_reviews"] if x["row_id"]=="settlement")
                    self.assertEqual(s["funds_available_at"],value)
                    self.assertIn("CLEARANCE_TIME_INVALID",s["flags"])
                    self.assertNotIn("CLEARANCE_TIME_MISSING",s["flags"])
                    u=next(u for u in r["units"] if u["unit_id"]=="v1")
                    self.assertIsNone(u["context_allocated_cents"]["SETTLEMENT"])
                    self.assertEqual(u["held_allocated_cents"]["SETTLEMENT"],5000)
                    self.assertEqual(u["context_allocated_cents"]["COST"],100)
                    for selected in (allocations,[]):
                        rec=review_g3_cohort_records(p,e,d,scope,[ex],selected,records)
                        joined=review_g3_cohort_evidence(p,e,d,scope,[ex],selected,[],[],records)
                        self.assertEqual(rec["review_route"],"RECONCILE_RECEIPT_WINDOW_ATTRIBUTION")
                        self.assertIsNone(rec["conditional_comparison"])
                        self.assertIsNone(joined["conditional_comparison"])
                        tasks=[t for t in joined["review_tasks"] if t["action"]=="RECONCILE_RECEIPT_WINDOW_ATTRIBUTION"]
                        self.assertEqual(len(tasks),1)
                        self.assertEqual(tasks[0]["scope"]["funds_available_at"],value)
                        self.assertFalse(joined["best_proven"])

    def test_missing_valid_and_strict_unknown_shapes(self):
        for rev in REVISIONS:
            p,e,d,scope,q,records=context(rev)
            for value in (None,"2026-12-26T07:00:02.123-05:00"):
                row=money_row("settlement","SETTLEMENT",5000,opp="opp-two",ref="native-s",available=value)
                r=review_g3_money_exports(p,e,d,scope,[money_export(q,[row])],[])
                self.assertEqual(r["row_reviews"][0]["flags"],["CLEARANCE_TIME_MISSING"] if value is None else [])
            for value in (False,1,{},[],"arbitrary text","2026-12-26T12:00:00."+"1"*100+"Z"):
                row=money_row("bad","SETTLEMENT",100,opp="opp-two",ref="native-s",available=value)
                with self.subTest(rev=rev,value=value),self.assertRaises(ValueError):
                    review_g3_money_exports(p,e,d,scope,[money_export(q,[row])],[])
            for change in (dict(kind="COST"),dict(occurredAt=MALFORMED[0]),dict(createdAt=MALFORMED[0])):
                row=money_row("bad","SETTLEMENT",100,opp="opp-two",ref="native-s",available=MALFORMED[0])
                with self.subTest(rev=rev,change=change),self.assertRaises(ValueError):
                    review_g3_money_exports(p,e,d,scope,[money_export(q,[dict(row,**change)])],[])
        for rev in (G3_REVISION,*G3_DEPLOYED_CONTRACT_REVISIONS):
            p,e,d,scope,q,_=context(rev)
            row=money_row("bad","SETTLEMENT",100,opp="opp-two",ref="native-s",available=MALFORMED[0])
            with self.subTest(rev=rev),self.assertRaises(ValueError):
                review_g3_money_exports(p,e,d,scope,[money_export(q,[row])],[])
