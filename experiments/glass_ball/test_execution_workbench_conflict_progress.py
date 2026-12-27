"""Controlled bounded conflict continuation, preserving explicit evidence needs."""
import unittest
from test_execution_workbench_conflict_focus import CASES, ALTS, CUT, BUDGET, setup
from test_execution_workbench_query_progress import Transport, notes
from execution_workbench_round import start, complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress

POLICY="FOCUS_NEW_CONFLICT_EVIDENCE"
ONE=dict(BUDGET,max_queries=1)

def inputs(case):
    # Policy does not change task identity or retained-source semantics.
    q,h,r,o,tid=setup(case,False)
    return dict(q,conflict_policy=POLICY),h,r,o,tid

def advance(q,h,prior):
    p=prepare_query_progress(q,h,prior,**ONE)
    t=Transport()
    rr=start_query_progress(q,h,prior,**ONE,expected_fingerprint=p["progress_fingerprint"],source_reader=t,search_reader=t)
    out=complete(rr,notes(rr),recheck_by=CUT)
    return p,rr,out,t

class ConflictProgressTests(unittest.TestCase):
    def test_one_query_reaches_both_unknowns(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                q,h,r,o,tid=inputs(case);prior=[r]
                for i,expected in enumerate(ALTS[3:]):
                    p,rr,out,t=advance(q,h,prior)
                    self.assertEqual([x["alternative"] for x in rr["collection"]["review_items"]],[expected])
                    self.assertEqual(p["temporary_conflict_query_holds"],[dict(task_id=tid,alternative=ALTS[2])])
                    self.assertIsNone(p["next_round_options"])
                    self.assertTrue(any(x.get("reason")=="EXACT_DISPUTED_QUERY_NEEDS_NEW_EVIDENCE" for x in rr["unresolved"]))
                    self.assertEqual(len(t.searches),1)
                    self.assertEqual(len(t.reads),0)
                    h=out["waves"];prior.append(rr)
                    q=dict(out["next_request"],as_of=f"2027-01-04T{11+i}:00:00Z")
                    # At cutoff exactly, active quotes expire. Keep final check before cutoff.
                    if i==1:q["as_of"]="2027-01-04T11:30:00Z"
                p=prepare_query_progress(q,h,prior,**ONE)
                self.assertEqual(p["next_action"],"SUPPLY_NEW_EXACT_CONFLICT_QUERY_OR_SOURCE")
                self.assertFalse(p["round_preview"]["search_phrases"])
                task=next(x for x in out["workbench"]["next_tasks"] if x["task_id"]==tid)
                self.assertEqual(task["route"],"RESOLVE_CONFLICT")
                self.assertEqual(task["alternatives"],ALTS)
                self.assertTrue(task["independent_review_required"])
                self.assertFalse(p["execution_authorized"])
                t=Transport()
                with self.assertRaises(ValueError):
                    start_query_progress(q,h,prior,**ONE,expected_fingerprint=p["progress_fingerprint"],source_reader=t,search_reader=t)
                self.assertEqual(t.searches,[])
    def test_explicit_new_literal_query_is_not_held(self):
        q,h,r,o,tid=inputs(CASES[0])
        alt=ALTS[2]
        a=next(a for a in o["anchors"] if a["alternative"]==alt)
        opts=dict(o,**ONE)
        opts["anchors"]=[dict(a,intent="Exact primary terms")]
        opts["defer_associations"]=[*o["defer_associations"],*[dict(task_id=tid,alternative=x) for x in ALTS if x!=alt]]
        t=Transport();rr=start(q,h,[],**opts,source_reader=t,search_reader=t)
        self.assertEqual([x["alternative"] for x in rr["collection"]["review_items"]],[alt])
        self.assertIn("Exact primary terms",t.searches[0])
    def test_unattributed_or_unreviewed_never_temporary_conflict_hold(self):
        q,h,r,o,tid=inputs(CASES[0])
        q["findings"].append(dict(task_id=tid,status="CONFLICT",source_ids=["external"],summary="External unresolved conflict",valid_until=CUT))
        p=prepare_query_progress(q,h,[r],**ONE)
        self.assertFalse(p.get("temporary_conflict_query_holds"))
        q,h,r,o,tid=inputs(CASES[0])
        q["as_of"]="2027-01-04T13:00:00Z"
        p=prepare_query_progress(q,h,[r],**ONE)
        self.assertFalse(p.get("temporary_conflict_query_holds"))
    def test_predecessor_policy_compatibility(self):
        from test_execution_workbench_conflict_focus import POLICY as old
        q,h,r,o,tid=setup(CASES[0],True)
        p=prepare_query_progress(q,h,[r],**ONE)
        self.assertIn("Disputed",p["round_preview"]["search_phrases"][0])
        self.assertNotIn("temporary_conflict_query_holds",p)
        self.assertEqual(q["conflict_policy"],old)

if __name__=="__main__":unittest.main()
