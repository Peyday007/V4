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



EXCHANGE="BOUNDED_PRIORITY_EXCHANGE_COMPLETE_TASK_COVERAGE"


def exchange_lead_cases():
    # Independently screened fixtures; exact incidence seed and three
    # held-out scopes with actual cached/uncached round replay.
    rng=random.Random(1309)
    for i in range(45):
        tasks={f"t{j:02}":dict(task_id=f"t{j:02}",alternatives=[f"A{j:02}_{x}" for x in range(rng.choice([2,2,3]))],
            priority="BLOCKING" if i%3 else rng.choices(TIERS,[7,2,1])[0]) for j in range(12)}
        pairs=[(t,a) for t,v in tasks.items() for a in v["alternatives"]]
        urls=[f"u{j:02}" for j in range(18+i%3)]
        values=[rng.sample(urls,rng.choice([1,2,2,3])) for _ in pairs]
        cached=frozenset(urls[:3+i%4]);fresh=3+i%4;budget=6+i%3
        if i in (13,15,16):
            yield i,tasks,pairs,values,cached,fresh,budget


class ExchangeLeadCoverageTests(unittest.TestCase):
    def test_native_direct_and_returned_lead_with_retained_cache(self):
        from execution_workbench import build
        from test_execution_workbench_complete_lead_coverage import PREFIX
        expected={13:((8,4,23),(9,4,23)),15:((4,4,21),(5,6,19)),16:((4,3,20),(5,3,20))}
        for i,tasks,pairs,values,cached,fresh,budget in exchange_lead_cases():
            with self.subTest(i=i):
                seed=[f"C{j:02}" for j in range(len(cached))]
                inc={a:v for (t,a),v in zip(pairs,values,strict=True)}
                inc.update({a:[u] for a,u in zip(seed,sorted(cached),strict=True)})
                data=[(t,v["priority"],v["alternatives"]) for t,v in tasks.items()]+[("seed","BLOCKING",seed)]
                scope={13:"Synthetic reconciliation ledger",15:"Synthetic shipping exception",16:"Synthetic standards attestation"}[i]
                q,a,s,b,d=fixture_with_leads((f"exchange-{i}",scope,budget,data,inc))
                keys={t["key"]:t["task_id"] for t in build(q)["next_tasks"] if t.get("key")}
                first=finish(start(q,[],[r for r in d if r["task_id"]==keys["seed"]],max_queries=0,
                    max_urls_per_association=1,max_unique_urls=len(cached),anchors=[],source_reader=FixtureReader()))
                rest=[r for r in d if r["task_id"]!=keys["seed"]]
                a=[r for r in a if r["task_id"]!=keys["seed"]]
                for direct in (True,False):
                    metrics=[]
                    for policy in (REFINED,EXCHANGE):
                        class OrderedHits:
                            def __init__(self):self.calls=[]
                            def search(self,item):
                                self.calls.append(item["phrase"])
                                return [dict(kind="web",url=PREFIX+v) for token in item["phrase"].split() if token in inc for v in inc[token]]
                        sr,rd=OrderedHits(),FixtureReader()
                        r=start(q,first["waves"],rest if direct else [],max_queries=0 if direct else 36,
                            max_urls_per_association=1,max_unique_urls=budget,max_fresh_reads=fresh,
                            anchors=[] if direct else a,defer_associations=None if direct else s,
                            lead_policy=policy,search_reader=sr,source_reader=rd)
                        selected={p["url"].removeprefix(PREFIX) for p in r["collection"]["pages"]}
                        ready={t.get("key") for t in finish(r)["workbench"]["review_queue"]}
                        blocking=sum(t in ready and v["priority"]=="BLOCKING" for t,v in tasks.items())
                        metrics.append((blocking,len(rd.calls),len(r["collection"]["review_items"])))
                        self.assertLessEqual(len(selected),budget)
                        self.assertLessEqual(len(selected-cached),fresh)
                        self.assertLessEqual(len(rd.calls),fresh)
                        self.assertFalse(r["execution_authorized"])
                        if not direct:self.assertEqual(len(sr.calls),len(pairs))
                    self.assertEqual(tuple(metrics),expected[i])

    def test_standalone_route_exact_small_and_cli_parity(self):
        from execution_workbench_queries import route_refined_complete_coverage,route_exchange_complete_coverage
        for c in CASES:
            q,a,s,b,d=fixture_with_leads(c);qp=plan(q,max_queries=36,anchors=a,skip_associations=s)
            receipt=search(q,qp,reader=FixtureHits(c[4]));opts=dict(max_urls_per_association=1,max_unique_urls=b)
            old=route_refined_complete_coverage(q,qp,receipt,**opts)
            new=route_exchange_complete_coverage(q,qp,receipt,**opts)
            self.assertEqual(old["directives"],new["directives"])
            self.assertEqual(old["unresolved_associations"],new["unresolved_associations"])
            self.assertEqual(new,dispatch(dict(operation="route_leads_exchange_complete_coverage",
                request=q,query_plan=qp,search_result=receipt,**opts)))
            self.assertTrue(new["first_cover_optimization"]["exact_first_cover_for_supplied_priority"])
            self.assertNotIn("exchange_refinement",new["first_cover_optimization"])

    def test_capacity_and_no_fresh_preserve_budget(self):
        tasks={str(i):dict(task_id=str(i),alternatives=["x"],priority="BLOCKING") for i in range(36)}
        pairs=[(t,"x") for t in tasks]
        values=[[f"u{j:02}_{i:02}" for j in range(8)]+[f"u{j:02}_{(i-1)%36:02}" for j in range(8) if j%2==0] for i in range(36)]
        for i in range(36):
            for j in range(i+1,36):
                if (i+j)%3==0:
                    u=f"pair_{i}_{j}";values[i].append(u);values[j].append(u)
        groups=_complete_lead_groups(pairs,tasks)
        for fresh in (0,24):
            opts=dict(bounded=True,cached_urls=frozenset(),max_fresh_reads=fresh,
                complete_groups=groups,refine_complete=True)
            old,m0,opt0=_allocate_priority_coverage(values,[0]*36,1,24,**opts)
            new,m1,opt1=_allocate_priority_coverage(values,[0]*36,1,24,exchange_complete=True,**opts)
            self.assertGreaterEqual(m1["priority_complete_score"],m0["priority_complete_score"])
            self.assertLessEqual(m1["read_budget"]["fresh_urls"],fresh)
            if fresh==0:self.assertFalse(any(new))
            else:
                meta=opt1["exchange_refinement"]
                self.assertEqual(meta["candidates_considered"],meta["candidate_cap"])
                self.assertFalse(meta["representative_coordinated_exchange_local_optimum_proven"])
                self.assertEqual(opt1["initial_add_drop_swap_refinement"],opt0["refinement"])


if __name__=="__main__":unittest.main()
