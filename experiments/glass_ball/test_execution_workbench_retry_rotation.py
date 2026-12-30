"""Bounded exact retry coverage; all readers and mechanisms are synthetic."""
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_round import start
from execution_workbench_query_progress import prepare_query_progress,start_query_progress,_retry_rotation_proposal,_rotation_comparison
from execution_workbench_continuation import _LEGACY_POLICY,_RESIDUAL_POLICY
from test_execution_workbench_pending_clean_recovery import CASES,PerPhrase,Capture,context
from test_execution_workbench_search_acquisition import OPTS,REJECTED
from test_execution_workbench import request

class RetryRotationTests(unittest.TestCase):
    def test_repeated_failure_yields_equal_priority_peer_with_same_query_budget(self):
        for name in CASES:
            for value,error in (([],"FAILURE"),([REJECTED],None)):
                for policy in (_LEGACY_POLICY,_RESIDUAL_POLICY):
                    with self.subTest(name=name,error=error,policy=policy):
                        req,capture,state=context(name)
                        original=capture(PerPhrase("original",value=value,error=error),dict(OPTS,max_queries=2))
                        opts=dict(OPTS,fresh_allocation_policy=policy)
                        history=[original];frozen=deepcopy(original);selected=[]
                        expected={q["query_id"] for q in original["query_plan"]["queries"]}
                        for idx in range(4):
                            p=prepare_query_progress(req,[],history,retry_failed_searches=True,**opts)
                            qids=p["explicit_search_refresh_query_ids"]
                            self.assertEqual(len(qids),1)
                            if idx in (1,3):
                                rot=p["retry_rotation"]
                                self.assertLess(rot["selected_association_observed_invocation_sum"],rot["baseline_selected_association_observed_invocation_sum"])
                                self.assertEqual(rot["priority_task_and_association_counts"],rot["baseline_priority_task_and_association_counts"])
                                self.assertIsNone(p["next_round_options"])
                                h=rot["temporary_deferred_retry_attempts"][0]
                                self.assertTrue(h["attempts"])
                                self.assertNotEqual(qids[0],selected[-1])
                            else:self.assertNotIn("retry_rotation",p)
                            selected.extend(qids)
                            reader=Capture(f"{idx+20:032x}",value=value,error=error)
                            actual=start_query_progress(req,[],history,expected_fingerprint=p["progress_fingerprint"],
                                retry_failed_searches=True,search_reader=reader,**opts)
                            self.assertEqual(len(reader.refreshes),1)
                            self.assertFalse(actual["execution_authorized"])
                            history.append(actual)
                        self.assertEqual(set(selected),expected)
                        self.assertEqual(sorted(selected.count(q) for q in expected),[2,2])
                        self.assertEqual(original,frozen)
                        default=prepare_query_progress(req,[],history,**opts)
                        self.assertNotIn("retry_rotation",default)
                        self.assertNotIn("explicit_search_refresh_query_ids",default)

    def test_higher_priority_failure_keeps_precedence_and_larger_budget_not_rotated(self):
        req=request("Synthetic scoped mechanism","Fixture buyer","Fixture offer")
        req["supplemental"]=[dict(key="g5criterion_higher",lever="permissions",priority="BLOCKING",depends_on=[],
            question="Check fixture higher constraint",alternatives=[],decision="Hold if unresolved",evidence_needed="Fixture source")]
        r=start(req,[],[],anchors=[],search_reader=PerPhrase("original",error="FAILURE"),
            query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",**dict(OPTS,max_queries=2))
        opts=OPTS
        p=prepare_query_progress(req,[],[r],retry_failed_searches=True,**opts)
        original_id=p["explicit_search_refresh_query_ids"]
        q=p["round_preview"]["query_plan"]["queries"][0]
        tid=q["associations"][0]["task_id"]
        self.assertEqual(next(t for t in build(req)["tasks"] if t["task_id"]==tid)["priority"],"BLOCKING")
        a=start_query_progress(req,[],[r],expected_fingerprint=p["progress_fingerprint"],retry_failed_searches=True,
            search_reader=Capture("a"*32,error="FAILURE"),**opts)
        n=prepare_query_progress(req,[],[r,a],retry_failed_searches=True,**opts)
        self.assertEqual(n["explicit_search_refresh_query_ids"],original_id)
        self.assertNotIn("retry_rotation",n)
        bigger=prepare_query_progress(req,[],[r,a],retry_failed_searches=True,**dict(OPTS,max_queries=3))
        self.assertNotIn("retry_rotation",bigger)
        self.assertGreaterEqual(len(bigger["explicit_search_refresh_query_ids"]),2)

    def test_mixed_untracked_attempt_does_not_rank_as_fewer_verified_invocations(self):
        req,capture,state=context(CASES[0])
        r=capture(PerPhrase("original",error="FAILURE"),dict(OPTS,max_queries=2))
        a,b=r["query_plan"]["queries"]
        class Mixed(PerPhrase):
            def search_with_acquisition(self,q):
                if q["phrase"]==b["phrase"]:raise OSError("Untracked fixture attempt")
                return super().search_with_acquisition(q)
        second=capture(Mixed("second",error="FAILURE"),dict(OPTS,max_queries=2))
        plan=state([r,second],True)
        self.assertNotIn("retry_rotation",plan)
        self.assertEqual(plan["explicit_search_refresh_query_ids"],[a["query_id"]])
        # Both questions remain in the immutable history; unknown lineage is
        # not asserted to be less actual work than two known acquisitions.
        self.assertEqual(plan["original_round_fingerprints"],[r["round_fingerprint"],second["round_fingerprint"]])

    def test_proposal_never_splits_shared_group_or_accepts_coverage_loss(self):
        # Narrow planner guards: shared exact transport containing untouched
        # or unknown-lineage work cannot be rotated merely to balance retries.
        def task(t,priority="MATERIAL"):return dict(task_id=t,priority=priority)
        def assoc(t):return dict(task_id=t,alternative=None)
        def hold(t,n):return dict(task_id=t,alternative=None,hold_reason="DISTINCT_NO_LEAD_ACQUISITIONS_EXHAUSTED",
                                  observed_route_invocations=n,attempts=[dict(acquisition_id=t,acquisition_modes=["ACQUIRED"])])
        work=dict(next_tasks=[task("a"),task("b"),task("c")],tasks=[task("a"),task("b"),task("c")])
        before=dict(query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",queries=[dict(associations=[assoc("a"),assoc("c")])],
             deferred_associations=[dict(assoc("b"),reason="QUERY_BUDGET_DEFERRED")])
        self.assertIsNone(_retry_rotation_proposal(work,before,[hold("a",3),hold("b",1)]))
        proposal=_retry_rotation_proposal(work,before,[hold("a",3),hold("b",1),hold("c",3)])
        self.assertIsNotNone(proposal)
        after=dict(before,queries=[dict(associations=[assoc("b")])])
        self.assertIsNone(_rotation_comparison(work,before,after,proposal))

if __name__=="__main__":unittest.main()
