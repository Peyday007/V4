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




EXCHANGE = "BOUNDED_PRIORITY_EXCHANGE_COMPLETE_TASK_COVERAGE"


def exchange_heldout_cases():
    # Fixed, disjoint seed from the old single-swap benchmark; controlled
    # transport incidence only, not researched or recommended businesses.
    rng=random.Random(701)
    scopes=("Synthetic inventory coordination","Synthetic subscription eligibility","Synthetic service fulfillment")
    for i in range(12):
        codes=[f"V{n:02}" for n in range(18)]
        rows=[(f"t{t:02}",rng.choice(("BLOCKING","MATERIAL","LATER")) if i%3==0 else "BLOCKING",
               rng.sample(codes,rng.choice([2,3,4]))) for t in range(16)]
        yield f"exchange-{i}",scopes[i%3],8,rows


def exchange_neighbor_oracle(selected,all_groups,req):
    # Independent literal group membership and set-score enumeration.
    from itertools import combinations
    inside={g["query_id"] for g in selected}
    outside=[g for g in all_groups if g["query_id"] not in inside]
    best=score(selected,req)
    for count in (1,2):
        for outgoing in combinations(selected,count):
            removed={g["query_id"] for g in outgoing}
            remaining=[g for g in selected if g["query_id"] not in removed]
            for incoming in combinations(outside,count):
                best=max(best,score(remaining+list(incoming),req))
    return best


class ExchangeCoverageTests(unittest.TestCase):
    def test_heldout_two_exchange_gain_exact_neighbor_oracle(self):
        improved=0;blocking_gain=0
        for case in exchange_heldout_cases():
            with self.subTest(case=case[0]):
                q,a,s,b=fixture(case);req=required(q)
                opts=dict(max_queries=b,anchors=a,skip_associations=s)
                old=plan(q,query_policy=REFINED,**opts)
                all_groups=plan(q,max_queries=36,anchors=a,skip_associations=s)["queries"]
                expected=exchange_neighbor_oracle(old["queries"],all_groups,req)
                new=plan(q,query_policy=EXCHANGE,**opts)
                before,after=score(old["queries"],req),score(new["queries"],req)
                self.assertGreaterEqual(after,expected);self.assertGreaterEqual(expected,before)
                improved+=after>before;blocking_gain+=after[0]-before[0]
                meta=new["query_allocation"]["exchange_refinement"]
                self.assertEqual(new["query_allocation"]["initial_single_swap_refinement"],old["query_allocation"]["refinement"])
                self.assertEqual(meta["initial_priority_complete_score"],list(before))
                self.assertLessEqual(meta["evaluations"],meta["evaluation_cap"])
                if meta["single_or_double_exchange_local_optimum_proven"]:
                    self.assertEqual(after,exchange_neighbor_oracle(new["queries"],all_groups,req))
                self.assertEqual(len(new["queries"]),b)
                deferred={(x["task_id"],x["alternative"]) for x in new["deferred_associations"]}
                covered=chosen(new["queries"])
                self.assertEqual(covered|deferred,set().union(*(v for _,v in req.values())))
                self.assertFalse(covered&deferred)
                self.assertFalse(new["execution_authorized"])
                self.assertEqual(old,plan(q,query_policy=REFINED,**opts))
        self.assertGreaterEqual(improved,4)
        self.assertGreaterEqual(blocking_gain,1)

    def test_exact_small_parity_and_capacity_hold(self):
        for case in CASES:
            q,a,s,b=fixture(case);opts=dict(max_queries=b,anchors=a,skip_associations=s)
            new=plan(q,query_policy=EXCHANGE,**opts);old=plan(q,query_policy=REFINED,**opts)
            self.assertEqual(new["queries"],old["queries"])
            self.assertEqual(new["deferred_associations"],old["deferred_associations"])
            self.assertTrue(new["query_allocation"]["exact_priority_complete_coverage"])
            self.assertNotIn("exchange_refinement",new["query_allocation"])
        case=("capacity","Synthetic distinct labor scopes",36,[
            (f"t{i:02}","BLOCKING",[f"V{i:02}{j}" for j in range(5)]) for i in range(32)])
        q,a,s,b=fixture(case);opts=dict(max_queries=b,anchors=a,skip_associations=s)
        new=plan(q,query_policy=EXCHANGE,**opts);old=plan(q,query_policy=REFINED,**opts)
        meta=new["query_allocation"]["exchange_refinement"]
        self.assertEqual(meta["evaluations"],meta["evaluation_cap"])
        self.assertTrue(meta["evaluation_cap_reached"])
        self.assertFalse(meta["single_or_double_exchange_local_optimum_proven"])
        self.assertEqual(len(new["queries"]),b)
        self.assertGreaterEqual(score(new["queries"],required(q)),score(old["queries"],required(q)))

    def test_native_round_and_exact_receipt_replay(self):
        q,a,s,b=fixture(next(exchange_heldout_cases()))
        expected=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=EXCHANGE)
        sr,rd=FixtureSearch(),FixtureReader()
        actual=start(q,[],[],max_queries=b,max_urls_per_association=1,max_unique_urls=b,
            anchors=a,defer_associations=s,query_policy=EXCHANGE,lead_policy="BOUNDED_PRIORITY_COVERAGE",
            search_reader=sr,source_reader=rd)
        self.assertEqual(actual["query_plan"],expected)
        self.assertEqual(len(sr.calls),b);self.assertFalse(actual["execution_authorized"])
        tampered=deepcopy(expected)
        tampered["query_allocation"]["exchange_refinement"]["evaluations"]+=1
        with self.assertRaises(ValueError):search(q,tampered,reader=FixtureSearch())


if __name__=="__main__":unittest.main()
