"""Explicit READY retry rotation, synthetic mechanisms and readers only."""
import unittest
from copy import deepcopy
from execution_workbench_round import preview,start
from execution_workbench_query_progress import prepare_query_progress,start_query_progress,_retry_rotation_proposal,_rotation_comparison
from execution_workbench_continuation import _LEGACY_POLICY,_RESIDUAL_POLICY
from test_execution_workbench_incomplete_ready import ready_case,CASES,OPTIONS
from test_execution_workbench_pending_clean_recovery import PerPhrase,Capture
from test_execution_workbench_search_acquisition import REJECTED

def fixture(family,lever,value,error):
    req,waves,pair=ready_case(family,lever)
    pairs=[pair,dict(pair,alternative="B1")]
    opts=dict(OPTIONS,anchors=[],recheck_associations=pairs)
    qp=preview(req,waves,[],**opts)["query_plan"]
    target={q["phrase"] for q in qp["queries"] if any(a["task_id"]==pair["task_id"] for a in q["associations"])}
    class ReadyFail(PerPhrase):
        def search_with_acquisition(self,q):
            _,_,meta=super().search_with_acquisition(q)
            return (value,error,meta) if q["phrase"] in target else ([],None,meta)
    original=start(req,waves,[],**opts,search_reader=ReadyFail("origin"))
    return req,waves,pairs,original

class ReadyRetryRotationTests(unittest.TestCase):
    def test_explicit_ready_peers_balance_without_losing_scope(self):
        for family,lever in CASES:
            for value,error in (([],"FAILURE"),([REJECTED],None)):
                for policy in (_LEGACY_POLICY,_RESIDUAL_POLICY):
                    with self.subTest(family=family,error=error,policy=policy):
                        req,waves,pairs,original=fixture(family,lever,value,error)
                        opts=dict(OPTIONS,max_queries=1,fresh_allocation_policy=policy)
                        history=[original];frozen=deepcopy(original);selected=[]
                        expected={q["query_id"] for q in original["query_plan"]["queries"] if any(a["task_id"]==pairs[0]["task_id"] for a in q["associations"])}
                        for idx in range(4):
                            p=prepare_query_progress(req,waves,history,retry_failed_searches=True,**opts)
                            plan=p["round_preview"]["query_plan"]
                            self.assertEqual(plan["recheck_associations"],pairs)
                            ids=p["explicit_search_refresh_query_ids"];self.assertEqual(len(ids),1)
                            if idx in (1,3):
                                rot=p["retry_rotation"]
                                self.assertEqual(rot["baseline_priority_task_and_association_counts"],rot["priority_task_and_association_counts"])
                                self.assertLess(rot["selected_association_observed_invocation_sum"],rot["baseline_selected_association_observed_invocation_sum"])
                                self.assertEqual(len(rot["temporary_deferred_retry_attempts"]),1)
                                self.assertEqual(rot["temporary_deferred_retry_attempts"][0]["hold_reason"],"EXPLICIT_READY_RECHECK_RETRY_REQUIRED")
                                self.assertIsNone(p["next_round_options"])
                                self.assertNotEqual(ids[0],selected[-1])
                            selected.extend(ids)
                            reader=Capture(f"{idx+31:032x}",value=value,error=error)
                            actual=start_query_progress(req,waves,history,expected_fingerprint=p["progress_fingerprint"],
                                retry_failed_searches=True,search_reader=reader,**opts)
                            self.assertEqual(len(reader.refreshes),1)
                            self.assertFalse(actual["execution_authorized"])
                            history.append(actual)
                        self.assertEqual(set(selected),expected)
                        self.assertEqual(sorted(selected.count(q) for q in expected),[2,2])
                        self.assertEqual(original,frozen)
                        default=prepare_query_progress(req,waves,history,**opts)
                        self.assertNotIn("retry_rotation",default)
                        self.assertNotIn("explicit_search_refresh_query_ids",default)
                        self.assertFalse(default["round_preview"]["search_phrases"])

    def test_ready_proposal_rejects_unknown_collision_mixed_or_new_phrase(self):
        from copy import deepcopy
        def task(t,priority="MATERIAL"):return dict(task_id=t,priority=priority)
        def assoc(t):return dict(task_id=t,alternative=None)
        def hold(t,n):return dict(task_id=t,alternative=None,hold_reason="EXPLICIT_READY_RECHECK_RETRY_REQUIRED",
            observed_route_invocations=n,attempts=[dict(acquisition_id=t,acquisition_modes=["ACQUIRED"],phrase=t)])
        work=dict(next_tasks=[task("p")],review_queue=[task("a"),task("b")],tasks=[task("p"),task("a"),task("b")])
        before=dict(query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",queries=[dict(phrase="a",associations=[assoc("a")])],
            deferred_associations=[dict(assoc("b"),reason="QUERY_BUDGET_DEFERRED",proposed_phrase="b")],
            recheck_associations=[assoc("a"),assoc("b")])
        rows=[hold("a",3),hold("b",1)];identities={"a":{"known"},"b":{"known"}}
        def propose(plan=before,rs=rows,ids=identities):
            return _retry_rotation_proposal(work,plan,rs,ready_only=True,identities=ids)
        proposal=propose()
        self.assertIsNotNone(proposal)
        after=dict(before,queries=[dict(phrase="b",associations=[assoc("b")])])
        self.assertIsNotNone(_rotation_comparison(work,before,after,proposal))
        self.assertIsNone(propose(ids={"a":{"known","collision"},"b":{"known"}}))
        unknown=deepcopy(rows);unknown[1]["attempts"].append(dict(acquisition_id=None,acquisition_modes=["CACHE_UNOBSERVED"],phrase="b"))
        self.assertIsNone(propose(rs=unknown))
        mixed=deepcopy(before);mixed["queries"][0]["associations"].append(assoc("p"))
        self.assertIsNone(propose(plan=mixed))
        new=deepcopy(before);new["deferred_associations"][0]["proposed_phrase"]="new-b"
        self.assertIsNone(propose(plan=new))
        self.assertIsNone(_rotation_comparison(work,before,dict(after,recheck_associations=[assoc("b")]),proposal))
        self.assertIsNone(_rotation_comparison(work,before,dict(after,queries=[dict(phrase="b",associations=[assoc("b"),assoc("p")])]),proposal))

if __name__=="__main__":unittest.main()
