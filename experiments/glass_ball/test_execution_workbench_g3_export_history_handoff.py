"""Synthetic independent timing and history-coverage owner handoff controls."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import prepare_g3_cohort_review
from test_execution_workbench_g3_receipt_window import FIXTURES,CLOSE,result
from test_execution_workbench_g3_refund_scope import with_history
from test_execution_workbench_g3_revision import export

EARLY="2026-12-24T18:00:00Z"
LATE="2026-12-26T00:00:00Z"

class ExportHistoryHandoff(unittest.TestCase):
    def test_three_source_classes_independent_timing_and_history_flags(self):
        for scope in FIXTURES:
            for mode in ("early_partial","early_complete","late_partial","late_complete","missing"):
                with self.subTest(scope=scope,mode=mode):
                    args=with_history(scope,[])
                    p,e,c,g=args[:4]
                    q=next(q for q in prepare_g3_cohort_review(p,e,c,g)["source_requests"] if q["function"]=="actionsFor")
                    args[6].append(export(q,[]))
                    sources=[args[4][0],args[6][-1],args[7][0]]
                    lookup={x["request_id"]:x for x in sources}
                    captured=EARLY if mode.startswith("early") else LATE
                    complete=mode.endswith("complete")
                    for x in sources:
                        x.update(captured_at=captured,claimed_complete_history=complete)
                        x["export_fingerprint"]=_fingerprint({k:v for k,v in x.items() if k!="export_fingerprint"})
                    if mode=="missing":
                        args[4]=[];args[5]=[];args[6]=args[6][:-1];args[7]=[]
                    r=result(args)
                    reasons=(["CAPTURE_BEFORE_CUTOFF"] if captured==EARLY else [])+([] if complete else ["PARTIAL_HISTORY_DECLARED"])
                    reviews={s["request_id"]:s for k in ("money_review","journey_review") for s in r[k]["source_reviews"]}
                    requests={x["request_id"]:x for x in r["source_requests"]}
                    for rid,x in lookup.items():
                        s=reviews[rid]
                        tasks=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_SOURCE_HISTORY" and t["scope"]["request_id"]==rid]
                        if mode=="missing":
                            self.assertEqual(s["source_status"],"EXPORT_MISSING")
                            self.assertNotIn("claimed_complete_history",s)
                            self.assertEqual(len(tasks),0)
                            self.assertTrue(any(t["action"]=="REQUEST_SOURCE_EXPORT" and t["scope"]["request_id"]==rid for t in r["review_tasks"]))
                        elif not reasons:
                            self.assertEqual(s["source_status"],"COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED")
                            self.assertNotIn("history_review_reasons",s);self.assertEqual(len(tasks),0)
                        else:
                            self.assertEqual(s["source_status"],reasons[0])
                            self.assertEqual(s["claimed_complete_history"],complete)
                            self.assertEqual(s["history_review_reasons"],reasons)
                            self.assertEqual(len(tasks),1)
                            t=tasks[0];z=t["scope"]
                            self.assertEqual(z["history_review_reasons"],reasons)
                            self.assertEqual(z["claimed_complete_history"],complete)
                            self.assertEqual(z["captured_at"],captured);self.assertEqual(z["cutoff"],CLOSE)
                            self.assertEqual(z["row_count"],len(x["rows"]))
                            self.assertEqual(z["source_function"],requests[rid]["function"])
                            self.assertEqual(z["source_revision"],requests[rid]["revision"])
                            self.assertEqual(z["source_blob"],requests[rid]["blob"])
                            self.assertEqual(z["export_fingerprint"],x["export_fingerprint"])
                            self.assertEqual(t["consumer_unit_ids"],s["consumer_unit_ids"])
                    self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])
                    self.assertFalse(r["best_proven"])
                    self.assertEqual(r["conditional_comparison"],r["record_review"]["conditional_comparison"])

if __name__=="__main__":unittest.main()
