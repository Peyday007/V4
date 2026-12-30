"""Synthetic transport allocation checks, not business research or evidence."""
import random
import unittest
from copy import deepcopy

from execution_workbench_queries import plan, search
from execution_workbench_round import start
from test_execution_workbench_complete_query_coverage import (
    CASES, NEW as BASELINE, FixtureSearch, FixtureReader, fixture, required, score, chosen,
)

REFINED = "BOUNDED_PRIORITY_REFINED_COMPLETE_TASK_COVERAGE"


def heldout_cases():
    rng = random.Random(193)
    scopes = ("Synthetic equipment scheduling", "Synthetic recurring billing",
              "Synthetic licensing terms")
    for i in range(15):
        codes = [f"V{n:02}" for n in range(18)]
        rows = []
        for t in range(16):
            alternatives = rng.sample(codes, rng.choice([2, 3, 4]))
            priority = rng.choice(("BLOCKING", "MATERIAL", "LATER")) if i % 3 == 0 else "BLOCKING"
            rows.append((f"t{t:02}", priority, alternatives))
        yield (f"heldout-{i}", scopes[i % len(scopes)], 8, rows)


class RefinedCoverageTests(unittest.TestCase):
    def test_exact_small_parity(self):
        for case in CASES:
            q,a,s,b=fixture(case)
            baseline=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=BASELINE)
            refined=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=REFINED)
            self.assertEqual(refined["queries"],baseline["queries"])
            self.assertEqual(refined["deferred_associations"],baseline["deferred_associations"])
            self.assertTrue(refined["query_allocation"]["exact_priority_complete_coverage"])

    def test_heldout_fallback_improves_without_losing_associations(self):
        improved=0
        for case in heldout_cases():
            with self.subTest(case=case[0]):
                q,a,s,b=fixture(case);req=required(q)
                baseline=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=BASELINE)
                refined=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=REFINED)
                before,after=score(baseline["queries"],req),score(refined["queries"],req)
                self.assertGreaterEqual(after,before);improved+=after>before
                allocation=refined["query_allocation"];meta=allocation["refinement"]
                self.assertEqual(meta["baseline_priority_complete_score"],list(before))
                self.assertEqual(allocation["priority_complete_score"],list(after))
                self.assertLessEqual(meta["evaluations"],meta["evaluation_cap"])
                self.assertFalse(allocation["exact_priority_complete_coverage"])
                self.assertEqual(len(refined["queries"]),len(baseline["queries"]))
                deferred={(x["task_id"],x["alternative"]) for x in refined["deferred_associations"]}
                self.assertEqual(chosen(refined["queries"])|deferred,set().union(*(v for _,v in req.values())))
                self.assertFalse(chosen(refined["queries"])&deferred)
                self.assertFalse(refined["execution_authorized"])
        self.assertGreater(improved,0)

    def test_refinement_cap_is_not_a_local_optimum_claim(self):
        case=("capacity", "Synthetic distinct scheduling scopes",36,[
            (f"t{i:02}","BLOCKING",[f"V{i:02}{j}" for j in range(5)]) for i in range(32)])
        q,a,s,b=fixture(case)
        baseline=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=BASELINE)
        refined=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=REFINED)
        meta=refined["query_allocation"]["refinement"]
        self.assertEqual(meta["evaluations"],meta["evaluation_cap"])
        self.assertTrue(meta["evaluation_cap_reached"])
        self.assertFalse(meta["single_swap_local_optimum_proven"])
        self.assertGreaterEqual(score(refined["queries"],required(q)),score(baseline["queries"],required(q)))
        self.assertEqual(len(refined["queries"]),b)

    def test_round_and_receipt_rebuild(self):
        q,a,s,b=fixture(next(heldout_cases()))
        baseline=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=BASELINE)
        expected=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=REFINED)
        sr,rd=FixtureSearch(),FixtureReader()
        actual=start(q,[],[],max_queries=b,max_urls_per_association=1,max_unique_urls=b,
            anchors=a,defer_associations=s,query_policy=REFINED,lead_policy="BOUNDED_PRIORITY_COVERAGE",
            search_reader=sr,source_reader=rd)
        self.assertEqual(actual["query_plan"],expected)
        self.assertEqual(len(sr.calls),b)
        self.assertFalse(actual["execution_authorized"])
        self.assertEqual(plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=BASELINE),baseline)
        tampered=deepcopy(expected)
        tampered["query_allocation"]["refinement"]["evaluations"]+=1
        with self.assertRaises(ValueError):search(q,tampered,reader=FixtureSearch())


if __name__=="__main__":unittest.main()
