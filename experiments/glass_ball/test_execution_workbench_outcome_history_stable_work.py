"""Synthetic exact-scope work-equivalence tests; no outcome authentication."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_partial_outcomes import review_outcome_history
from test_execution_workbench_partial_outcomes import case,partial,claim
from test_execution_workbench_cohort import END
from execution_workbench_cli import dispatch

def snapshot(complete=(),partials=()):
    return dict(complete_records=list(complete),partial_records=list(partials))

def append(p,e,d,snapshots,prior=None,enabled=True):
    return review_outcome_history(p,e,d,snapshots,observed_through=END,
         expected_prior_history_fingerprint=None if prior is None else prior["history_fingerprint"],
         include_stable_work_index=enabled)

def ids(r):
    return {t["task_id"] for t in r["review_tasks"]}

def works(r):
    return {w["stable_scope_work_id"]:w for w in r["stable_work_index"]["work_items"]}

class StableWorkTests(unittest.TestCase):
    def test_identical_append_preserves_scope_identity_and_new_exact_history(self):
        p,e,d,rows=case()
        a=snapshot(rows[:1],[partial("c2","control",claim("paid_costs","2","shared"),claim("paid_costs","3","other")),
                           partial("v1","variant",claim("complaints",None,"shared"))])
        first=append(p,e,d,[a]);second=append(p,e,d,[a,a],first)
        third=append(p,e,d,[a,a,a],second)
        self.assertEqual(len(ids(second)),12)
        self.assertEqual(len(ids(third)),12)
        self.assertFalse(ids(second)&ids(third))
        self.assertEqual(set(works(second)),set(works(third)))
        self.assertNotEqual(second["history_fingerprint"],third["history_fingerprint"])
        self.assertTrue(third["retained_reconciliation_required"])
        self.assertIsNone(third["conditional_comparison"])
        seen=[]
        for w in works(third).values():
            self.assertEqual(w["stable_scope_work_id"],_fingerprint(w["identity"]))
            self.assertEqual(w["identity"]["design_fingerprint"],d["design_fingerprint"])
            self.assertFalse(w["review_completed"])
            seen.extend(w["history_task_ids"])
        self.assertEqual(set(seen),ids(third));self.assertEqual(len(seen),len(ids(third)))
        self.assertFalse(third["stable_work_index"]["execution_authorized"])
        b=copy.deepcopy(a);b["complete_records"][0]["human_minutes"]+=1
        fourth=append(p,e,d,[a,a,a,b],third)
        self.assertEqual(len(ids(fourth)),13)
        self.assertEqual(len(set(works(third))&set(works(fourth))),11)
        self.assertEqual(len(set(works(fourth))-set(works(third))),2)
        self.assertEqual(len(set(works(third))-set(works(fourth))),1)
        old_global=next(w for w in works(third).values() if w["identity"]["source_kind"]=="HISTORY_RECEIPT")
        new_global=next(w for w in works(fourth).values() if w["identity"]["source_kind"]=="HISTORY_RECEIPT")
        self.assertNotEqual(old_global["stable_scope_work_id"],new_global["stable_scope_work_id"])
        self.assertNotEqual(old_global["identity"]["original_scope_fingerprint"],new_global["identity"]["original_scope_fingerprint"])

    def test_same_local_transition_work_groups_even_when_prior_report_changes(self):
        p,e,d,rows=case()
        a=snapshot(copy.deepcopy(rows));b=copy.deepcopy(a);b["complete_records"][1]["paid_costs"]="3"
        c=copy.deepcopy(a);c["complete_records"][0]["human_minutes"]+=1
        z=copy.deepcopy(c);z["complete_records"][1]["paid_costs"]="3"
        out=None
        for n in range(1,5):out=append(p,e,d,[a,b,c,z][:n],out)
        grouped=[w for w in works(out).values() if len(w["history_task_ids"])>1]
        matches=[w for w in grouped if w["identity"]["source_kind"]=="TRANSITION"
            and w["identity"]["original_action"]=="RECONCILE_RETAINED_UNIT_OUTCOME_DIFFERENCE"
            and w["identity"]["consumer_unit_ids"]==["c2"]]
        self.assertEqual(len(matches),1)
        self.assertEqual(len(matches[0]["history_task_ids"]),2)
        self.assertTrue(out["retained_reconciliation_required"])
        self.assertGreater(out["stable_work_index"]["exact_history_task_count"],out["stable_work_index"]["distinct_scope_work_count"])
        all_tasks={t["task_id"]:t for t in out["review_tasks"]}
        for item in works(out).values():
            for tid in item["history_task_ids"]:
                self.assertEqual(all_tasks[tid]["consumer_unit_ids"],item["identity"]["consumer_unit_ids"])

    def test_default_exact_cli_and_invalid_history_rejected(self):
        p,e,d,rows=case()
        a=snapshot(rows[:1],[partial("c2","control",claim("paid_costs",None,"unknown"))])
        env=dict(operation="review_outcome_history",packet=p,experiment=e,design=d,snapshots=[a],observed_through=END)
        default=dispatch(env)
        self.assertEqual(dispatch(dict(env,include_stable_work_index=False)),default)
        enabled=dispatch(dict(env,include_stable_work_index=True))
        stripped={k:v for k,v in enabled.items() if k not in ("stable_work_index","history_review_fingerprint")}
        self.assertEqual(stripped,{k:v for k,v in default.items() if k!="history_review_fingerprint"})
        idx=enabled["stable_work_index"]
        self.assertEqual(idx["index_fingerprint"],_fingerprint({k:v for k,v in idx.items() if k!="index_fingerprint"}))
        for bad in (1,None,"yes"):
            with self.assertRaises(ValueError):dispatch(dict(env,include_stable_work_index=bad))
        with self.assertRaises(ValueError):dispatch(dict(env,snapshots=[a,a],include_stable_work_index=True,expected_prior_history_fingerprint="0"*64))

    def test_g3_exact_history_links_expose_scoped_work_not_native_reuse_authority(self):
        from test_execution_workbench_g3 import setup
        from test_execution_workbench_cohort import fixture
        from execution_workbench_g3 import review_g3_cohort_evidence
        p,e,o,d,g3=setup()
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        a=snapshot(partials=[partial("c2","control",claim("paid_costs","2","a"),claim("paid_costs","3","b"))])
        first=append(p,e,d,[a])
        context=dict(prior_snapshots=[a],expected_prior_history_fingerprint=first["history_fingerprint"])
        args=(p,e,d,g3,[],[],[],[],rows)
        base=review_g3_cohort_evidence(*args,outcome_history_context=context)
        out=review_g3_cohort_evidence(*args,outcome_history_context=dict(context,include_stable_work_index=True))
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(out["review_route"],base["review_route"])
        self.assertEqual(out["source_requests"],base["source_requests"])
        self.assertEqual(out["record_review"],base["record_review"])
        index=out["outcome_history_review"]["stable_work_index"]
        links={tid:w["stable_scope_work_id"] for w in index["work_items"] for tid in w["history_task_ids"]}
        self.assertEqual({r["history_task_id"]:r["stable_scope_work_id"] for r in out["outcome_history_task_links"]},links)
        self.assertFalse(out["actual_receipts_authenticated"]);self.assertFalse(out["execution_authorized"])
        self.assertEqual(len(out["review_tasks"]),len(base["review_tasks"]))
        self.assertEqual(review_g3_cohort_evidence(*args,outcome_history_context=dict(context,include_stable_work_index=False)),base)
        with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,outcome_history_context=dict(context,include_stable_work_index=1))

if __name__=="__main__":unittest.main()
