"""Synthetic grouped exact aggregate history and omitted-kind prerequisites."""
import unittest
from execution_workbench_g3 import review_g3_cohort_evidence
from test_execution_workbench_g3_receipt_window import case,FIXTURES,INSIDE,CLOSE,result
from test_execution_workbench_g3_project_totals import aggregate

EARLY="2026-12-24T18:00:00Z"
LATE="2026-12-26T00:00:00Z"
KINDS=["COST","UNPAID_COMMITMENT","COMMITMENT_PAID","COMMITMENT_RELEASED"]

class ProjectHistoryHandoff(unittest.TestCase):
    def test_all_units_one_exact_source_prerequisite_and_distinct_kinds(self):
        for scope in FIXTURES:
            for mode in ("early_partial","early_complete","late_partial","late_missing","late_complete","no_total"):
                with self.subTest(scope=scope,mode=mode):
                    args=case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE)
                    initial=result(args)
                    q=next(t for t in initial["review_tasks"] if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")["scope"]["owner_coverage"]["project_total_request"]
                    complete=mode not in ("early_partial","late_partial")
                    captured=EARLY if mode.startswith("early") else LATE
                    totals={k:0 for k in (KINDS if mode=="late_complete" else KINDS[:2])}
                    ex=aggregate(q,totals,complete=complete,captured=captured)
                    r=review_g3_cohort_evidence(*args,**({} if mode=="no_total" else {"project_total_export":ex}))
                    groups=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_G3_PROJECT_TOTAL_HISTORY"]
                    kinds=[t for t in r["review_tasks"] if t["action"]=="REVIEW_G3_PROJECT_TOTAL_SCOPE"]
                    flags=(["CAPTURE_BEFORE_CUTOFF"] if captured==EARLY else [])+([] if complete else ["PARTIAL_PROJECT_AS_OF_DECLARED"])+(["PROJECT_COST_KINDS_OMITTED"] if len(totals)<len(KINDS) else [])
                    if mode=="no_total":
                        self.assertEqual(r,initial);self.assertEqual(groups,[]);continue
                    review=r["project_cost_total_review"]
                    self.assertEqual(len(groups),int(bool(flags)))
                    if flags:
                        t=groups[0];s=t["scope"]
                        self.assertEqual(review["history_review_reasons"],flags)
                        self.assertEqual(review["claimed_complete_as_of"],complete)
                        self.assertEqual(s["history_review_reasons"],flags)
                        self.assertEqual(s["claimed_complete_as_of"],complete)
                        self.assertEqual(s["captured_at"],captured);self.assertEqual(s["cutoff"],CLOSE)
                        self.assertEqual(s["source_request_id"],q["request_id"])
                        self.assertEqual(s["source_revision"],q["revision"]);self.assertEqual(s["source_blob"],q["blob"])
                        self.assertEqual(s["export_fingerprint"],ex["export_fingerprint"])
                        self.assertEqual(s["project_total_review_fingerprint"],review["project_total_review_fingerprint"])
                        self.assertEqual(s["supplied_project_cost_kinds"],KINDS[:2])
                        self.assertEqual(s["missing_project_cost_kinds"],KINDS[2:])
                        self.assertEqual(t["consumer_unit_ids"],["fixture_a","fixture_b"])
                        self.assertTrue(all(k["scope"]["source_history_task_id"]==t["task_id"] for k in kinds))
                        self.assertEqual({k["scope"]["kind"] for k in kinds},set(KINDS if mode!="late_missing" else KINDS[2:]))
                        shared=next(x for x in r["review_tasks"] if x["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
                        self.assertEqual(shared["scope"]["source_history_task_id"],t["task_id"])
                        for k in KINDS[2:]:
                            self.assertIsNone(review["kind_reviews"][k]["project_total_cents"])
                        for k in KINDS[:2]:
                            self.assertEqual(review["kind_reviews"][k]["project_total_cents"],0)
                    else:
                        self.assertNotIn("history_review_reasons",review)
                        self.assertEqual(kinds,[])
                    self.assertEqual(r["conditional_comparison"],initial["conditional_comparison"])
                    self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])
                    self.assertFalse(r["best_proven"])

if __name__=="__main__":unittest.main()
