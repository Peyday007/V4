import unittest
from execution_workbench_bounded_query_benchmark import CASES,fixture,evaluate,TIERS,score
from execution_workbench import build
from execution_workbench_queries import plan,search,apply_anchor_review
from execution_workbench_cli import dispatch
from execution_workbench_round import preview,ResearchRoundSession

class BoundedQueryTests(unittest.TestCase):
    def test_heldout_reference(self):
        results=evaluate(repeats=1)
        self.assertEqual(len(results["cases"]),4)
        for row in results["cases"]:
            self.assertEqual(row["arms"]["PRIORITY_TASK_COVERAGE"]["distinct_tasks"],5)
            self.assertEqual(row["arms"]["BOUNDED_PRIORITY_TASK_COVERAGE"]["distinct_tasks"],6)
            self.assertTrue(row["arms"]["BOUNDED_PRIORITY_TASK_COVERAGE"]["covered_matches_reference"])
            self.assertEqual(row["arms"]["BOUNDED_PRIORITY_TASK_COVERAGE"]["queries"],2)
    def test_policy_replays_and_cli_round(self):
        q,a,s=fixture(CASES[0])
        p=plan(q,max_queries=2,anchors=a,skip_associations=s,query_policy="BOUNDED_PRIORITY_TASK_COVERAGE")
        self.assertEqual(p["query_allocation"]["mode"],"EXACT_BOUNDED")
        self.assertTrue(p["query_allocation"]["exact_priority_coverage"])
        opts=dict(max_queries=2,anchors=a,max_urls_per_association=1,max_unique_urls=2,
            defer_associations=s,query_policy="BOUNDED_PRIORITY_TASK_COVERAGE")
        self.assertEqual(preview(q,[],[],**opts)["query_plan"],p)
        self.assertEqual(ResearchRoundSession(q,[],[],**opts).preview()["query_plan"],p)
        self.assertEqual(dispatch(dict(operation="plan_queries",request=q,max_queries=2,anchors=a,
            query_policy="BOUNDED_PRIORITY_TASK_COVERAGE"))["query_policy"],p["query_policy"])
        first=p["queries"][0]["associations"][0]
        self.assertEqual(apply_anchor_review(q,p,[dict(task_id=first["task_id"],alternative=first["alternative"],
            action="KEEP_ORIGINAL",anchor=None)])["query_plan"],p)
    def test_priority_and_bounded_fallback(self):
        q,a,s=fixture(CASES[0])
        # Different priority deliberately changes task identity only if scope,
        # question, or prerequisites change. Exact score must honor priority.
        q["supplemental"][0]["priority"]="LATER"
        p=plan(q,max_queries=2,anchors=a,skip_associations=s,query_policy="BOUNDED_PRIORITY_TASK_COVERAGE")
        full=plan(q,max_queries=36,anchors=a,skip_associations=s)
        from itertools import combinations
        priorities={t["task_id"]:t.get("priority","MATERIAL") for t in build(q)["next_tasks"]}
        self.assertEqual(score(p["queries"],priorities),max(score(g,priorities) for g in combinations(full["queries"],2)))
        # Large exact search space explicitly falls back to existing greedy.
        q,a,s=fixture(CASES[0])
        q["supplemental"]=[dict(key=f"q{i}",lever="buyer",priority=TIERS[i%3],depends_on=[],
           question=f"Distinct question {i}",alternatives=[],decision="Retain unknown",evidence_needed="Exact terms")
           for i in range(21)]
        a=[dict(task_id=t["task_id"],alternative=None,scope_anchor=q["scope"]["business"],alternative_anchor=None,intent=t["question"])
           for t in build(q)["next_tasks"] if t.get("key","").startswith("q")]
        greedy=plan(q,max_queries=8,anchors=a,query_policy="PRIORITY_TASK_COVERAGE")
        bounded=plan(q,max_queries=8,anchors=a,query_policy="BOUNDED_PRIORITY_TASK_COVERAGE")
        self.assertEqual(bounded["query_allocation"]["mode"],"GREEDY_FALLBACK")
        self.assertFalse(bounded["query_allocation"]["exact_priority_coverage"])
        self.assertEqual(bounded["queries"],greedy["queries"])
        self.assertEqual(bounded["deferred_associations"],greedy["deferred_associations"])
