"""Synthetic overlapping returned-lead incidence, no live research."""
import random
import unittest
from execution_workbench_queries import plan, search, _allocate_priority_coverage, _complete_lead_groups
from execution_workbench_round import start
from execution_workbench_cli import dispatch
from test_execution_workbench_complete_lead_coverage import (
    CASES, NEW as BASELINE, FixtureHits, fixture_with_leads, score, finish,
)
from test_execution_workbench_complete_query_coverage import required, FixtureReader

REFINED="BOUNDED_PRIORITY_REFINED_COMPLETE_TASK_COVERAGE"
TIERS=("BLOCKING","MATERIAL","LATER")


def heldout_cases():
    rng=random.Random(971)
    scopes=("Synthetic order routing","Synthetic access terms","Synthetic invoice processing")
    for i in range(15):
        tasks={str(t):dict(task_id=str(t),alternatives=[f"a{x}" for x in range(rng.choice([2,3,4]))],
            priority=rng.choice(TIERS) if i%3==0 else "BLOCKING") for t in range(12)}
        pairs=[(t,a) for t,v in tasks.items() for a in v["alternatives"]]
        tiers=[TIERS.index(tasks[t]["priority"]) for t,a in pairs]
        urls=[f"u{x:02}" for x in range(18)]
        values=[rng.sample(urls,rng.choice([1,2,3])) for _ in pairs]
        yield dict(case=f"heldout-{i}",scope=scopes[i%3],tasks=tasks,pairs=pairs,tiers=tiers,
                   values=values,cached=frozenset(urls[:5]),fresh=4,budget=8)


def allocate(c,refine=False):
    return _allocate_priority_coverage(c["values"],c["tiers"],1,c["budget"],bounded=True,
        complete_groups=_complete_lead_groups(c["pairs"],c["tasks"]),cached_urls=c["cached"],
        max_fresh_reads=c["fresh"],refine_complete=refine)


class RefinedLeadCoverageTests(unittest.TestCase):
    def test_overlapping_heldout_under_both_budgets(self):
        improved=0
        for c in heldout_cases():
            before,m0,opt0=allocate(c);after,m1,opt1=allocate(c,True)
            a,b=m0["priority_complete_score"],m1["priority_complete_score"]
            self.assertGreaterEqual(b,a);improved+=b>a
            self.assertLessEqual(opt1["refinement"]["candidates_considered"],opt1["refinement"]["candidate_cap"])
            self.assertFalse(opt1["exact_first_cover_for_supplied_priority"])
            selected=set(u for row in after for u in row)
            self.assertLessEqual(len(selected),c["budget"])
            self.assertLessEqual(len(selected-c["cached"]),c["fresh"])
            self.assertLessEqual(sum(bool(row) for row in after),36)
            for available,chosen in zip(c["values"],after):
                self.assertLessEqual(set(chosen),set(available))
            self.assertEqual(allocate(c,True),(after,m1,opt1))
        self.assertGreater(improved,0)

    def test_large_cap_and_zero_fresh_hold(self):
        tasks={str(i):dict(task_id=str(i),alternatives=["x"],priority="BLOCKING") for i in range(36)}
        pairs=[(t,"x") for t in tasks]
        # Many distinct overlapping masks; deterministic labels only.
        values=[[f"u{j:02}_{i:02}" for j in range(8)]+
                [f"u{j:02}_{(i-1)%36:02}" for j in range(8) if j%2==0] for i in range(36)]
        # More than enough distinct masks to cross the exact enumeration cap.
        c=dict(tasks=tasks,pairs=pairs,tiers=[0]*36,values=values,cached=frozenset(),fresh=0,budget=36)
        result,metric,meta=allocate(c,True)
        self.assertFalse(any(result))
        self.assertEqual(metric["read_budget"]["fresh_urls"],0)
        c["fresh"]=24;c["budget"]=24
        # Extend with unique genuinely distinct pair incidences.
        for i in range(36):
            for j in range(i+1,36):
                if (i+j)%3==0:
                    u=f"pair_{i}_{j}";values[i].append(u);values[j].append(u)
        result,metric,meta=allocate(c,True)
        self.assertEqual(meta["refinement"]["candidates_considered"],4096)
        self.assertTrue(meta["refinement"]["candidate_cap_reached"])
        self.assertFalse(meta["refinement"]["representative_add_drop_swap_local_optimum_proven"])
        self.assertLessEqual(metric["read_budget"]["fresh_urls"],24)
        self.assertLessEqual(metric["covered_associations"],36)

    def test_public_search_direct_round_and_cli_exact_small_parity(self):
        from execution_workbench_queries import route_bounded_complete_coverage,route_refined_complete_coverage
        for c in CASES:
            q,a,s,b,d=fixture_with_leads(c)
            qp=plan(q,max_queries=36,anchors=a,skip_associations=s)
            receipt=search(q,qp,reader=FixtureHits(c[4]))
            before=route_bounded_complete_coverage(q,qp,receipt,max_urls_per_association=1,max_unique_urls=b)
            after=route_refined_complete_coverage(q,qp,receipt,max_urls_per_association=1,max_unique_urls=b)
            self.assertEqual(before["directives"],after["directives"])
            self.assertEqual(before["unresolved_associations"],after["unresolved_associations"])
            self.assertEqual(after,dispatch(dict(operation="route_leads_refined_complete_coverage",
                request=q,query_plan=qp,search_result=receipt,max_urls_per_association=1,max_unique_urls=b)))
            for direct in (True,False):
                sr,rd=FixtureHits(c[4]),FixtureReader()
                r=start(q,[],d if direct else [],max_queries=0 if direct else 36,
                    max_urls_per_association=1,max_unique_urls=b,anchors=a,defer_associations=s,
                    lead_policy=REFINED,search_reader=sr,source_reader=rd)
                self.assertEqual(len(rd.calls),b)
                self.assertFalse(finish(r)["execution_authorized"])
            self.assertFalse(after["source_context_authenticated"])


if __name__=="__main__":unittest.main()
