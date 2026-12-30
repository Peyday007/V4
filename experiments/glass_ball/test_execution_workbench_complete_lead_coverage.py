"""Controlled lead budgets; no live sources or commercial evidence claims."""
from itertools import combinations
import unittest

from execution_workbench import build
from execution_workbench_queries import plan,search,route_bounded_coverage
from execution_workbench_round import start,complete,preview
from execution_workbench_cli import dispatch
from test_execution_workbench_complete_query_coverage import fixture,required,FixtureReader,TIERS

OLD="BOUNDED_PRIORITY_COVERAGE"
NEW="BOUNDED_PRIORITY_COMPLETE_TASK_COVERAGE"
PREFIX="https://fixture.example/lead/"

# Distinct incidence: two high-breadth distracting hubs vs a paired closure;
# triple closure, with unequal hub overlap; and material vs later competing scope.
CASES=(
 ("access","Synthetic facility access",2,[
   ("a","BLOCKING",["A1","A2"]),("b","BLOCKING",["B1","B2"]),
   ("c","BLOCKING",["C1","C2"]),("d","BLOCKING",["D1","D2"]),
   ("e","BLOCKING",["E1","E2"]),("f","BLOCKING",["F1","F2"]),
   ("g","BLOCKING",["G1","G2"])],
   {"A1":["x"],"A2":["y"],"B1":["x"],"B2":["y"],
    "C1":["h1"],"C2":["v1"],"D1":["h1"],"D2":["v2"],
    "E1":["h1"],"E2":["v3"],"F1":["h2"],"F2":["v4"],"G1":["h2"],"G2":["v5"]}),
 ("transport","Synthetic shipment",3,[
   ("a","BLOCKING",["A1","A2","A3"]),("b","BLOCKING",["B1","B2","B3"]),
   ("c","BLOCKING",["C1","C2","C3"]),("d","BLOCKING",["D1","D2","D3"]),
   ("e","BLOCKING",["E1","E2","E3"]),("f","BLOCKING",["F1","F2","F3"])],
   {"A1":["x"],"A2":["y"],"A3":["z"],"B1":["x"],"B2":["y"],"B3":["z"],
    "C1":["h1"],"C2":["h2"],"C3":["v1"],"D1":["h1"],"D2":["h3"],"D3":["v2"],
    "E1":["h2"],"E2":["h3"],"E3":["v3"],"F1":["h1"],"F2":["h2"],"F3":["h3","v4"]}),
 ("export","Synthetic records export",2,[
   ("a","MATERIAL",["A1","A2"]),("b","MATERIAL",["B1","B2"]),
   ("c","MATERIAL",["C1","C2"]),("d","MATERIAL",["D1","D2"]),
   ("e","MATERIAL",["E1","E2"]),("f","MATERIAL",["F1","F2"]),
   ("late","LATER",["L1","L2"])],
   {"A1":["x"],"A2":["y"],"B1":["x"],"B2":["y"],
    "C1":["h1"],"C2":["v1"],"D1":["h1"],"D2":["v2"],
    "E1":["h2"],"E2":["v3"],"F1":["h2"],"F2":["v4"],
    "L1":["h1"],"L2":["h2"]}),
)

class FixtureHits:
    def __init__(self,incidence):self.incidence=incidence;self.calls=[]
    def search(self,item):
        self.calls.append(item["phrase"])
        names=set(u for a in item["phrase"].split() if a in self.incidence for u in self.incidence[a])
        return [dict(kind="web",url=PREFIX+u) for u in sorted(names)]

def fixture_with_leads(c,missing=()):
    q,a,s,b=fixture(c[:4],skip_pairs=missing)
    t=build(q)["next_tasks"]
    d=[dict(task_id=x["task_id"],alternative=k,urls=[PREFIX+u for u in c[4][k]])
       for x in t if x.get("key") for k in x["alternatives"]
       if (x["key"],k) not in missing]
    return q,a,s,b,d

def score(d,req):
    covered={(x["task_id"],x["alternative"]) for x in d if x["urls"]}
    return tuple(v for tier in TIERS for sets in [[s for p,s in req.values() if p==tier]]
                 for v in (sum(s<=covered for s in sets),sum(bool(s&covered) for s in sets),
                           sum(len(s&covered) for s in sets)))

def finish(r):
    notes=[dict(review_id=x["review_id"],quote=next(p["text"] for p in r["collection"]["pages"] if p["url"]==x["url"]),
       classification="SUPPORTS_CONTEXT",claim="Predeclared controlled fixture label",decision_effect="Independent review") for x in r["collection"]["review_items"]]
    return complete(r,notes,recheck_by="2027-01-05T00:00:00Z")

class CompleteLeadCoverageTests(unittest.TestCase):
    def test_search_receipt_exact_oracle_and_preserved_unresolved(self):
        from execution_workbench_queries import route_bounded_complete_coverage
        for c in CASES:
            q,a,s,b,d=fixture_with_leads(c);req=required(q)
            qp=plan(q,max_queries=36,anchors=a,skip_associations=s)
            sr=FixtureHits(c[4]);receipt=search(q,qp,reader=sr)
            old=route_bounded_coverage(q,qp,receipt,max_urls_per_association=1,max_unique_urls=b)
            new=route_bounded_complete_coverage(q,qp,receipt,max_urls_per_association=1,max_unique_urls=b)
            pool=sorted({u for x in d for u in x["urls"]})
            expected=max(score([x for x in d if set(x["urls"])&set(group)],req) for group in combinations(pool,b))
            self.assertEqual(score(new["directives"],req),expected)
            self.assertGreater(sum(expected[::3]),sum(score(old["directives"],req)[::3]))
            self.assertEqual(new["allocation_metrics"]["complete_tasks_covered"],sum(expected[::3]))
            self.assertTrue(new["first_cover_optimization"]["exact_first_cover_for_supplied_priority"])
            all_pairs=set().union(*(r for _,r in req.values()))
            delivered={(x["task_id"],x["alternative"]) for x in new["directives"]}
            unresolved={(x["task_id"],x["alternative"]) for x in new["unresolved_associations"]}
            self.assertEqual(delivered|unresolved,all_pairs)
            self.assertFalse(delivered&unresolved)
            self.assertFalse(new["source_context_authenticated"])
            self.assertEqual(new,dispatch(dict(operation="route_leads_bounded_complete_coverage",request=q,query_plan=qp,search_result=receipt,max_urls_per_association=1,max_unique_urls=b)))

    def test_actual_round_search_and_direct(self):
        for c in CASES:
            q,a,s,b,d=fixture_with_leads(c);req=required(q)
            for direct in (True,False):
                results=[]
                for policy in (OLD,NEW):
                    sr,rd=FixtureHits(c[4]),FixtureReader()
                    r=start(q,[],d if direct else [],max_queries=0 if direct else 36,max_urls_per_association=1,max_unique_urls=b,
                            anchors=a,defer_associations=s,lead_policy=policy,search_reader=sr,source_reader=rd)
                    done=finish(r)
                    self.assertFalse(done["execution_authorized"])
                    self.assertEqual(len(rd.calls),b)
                    results.append((r,done))
                def selected(r):
                    return [dict(task_id=x["task_id"],alternative=x["alternative"],urls=[x["url"]]) for x in r["collection"]["review_items"]]
                self.assertGreater(sum(score(selected(results[1][0]),req)[::3]),sum(score(selected(results[0][0]),req)[::3]))

    def test_missing_alternative_and_priority_fresh_limits(self):
        from execution_workbench_queries import route_bounded_complete_coverage,_allocate_priority_coverage,_complete_lead_groups
        c=CASES[0];q,a,s,b,d=fixture_with_leads(c,missing={("a","A2")})
        qp=plan(q,max_queries=36,anchors=a,skip_associations=s)
        receipt=search(q,qp,reader=FixtureHits(c[4]))
        r=route_bounded_complete_coverage(q,qp,receipt,max_urls_per_association=1,max_unique_urls=b)
        self.assertEqual(r["allocation_metrics"]["complete_tasks_covered"],1)
        tasks={"a":dict(task_id="a",alternatives=["x","y"],priority="BLOCKING"),
               "b":dict(task_id="b",alternatives=["z"],priority="MATERIAL")}
        groups=_complete_lead_groups([("a","x"),("a","y"),("b","z")],tasks)
        values=[["cached"],["fresh1"],["fresh2"]]
        o,m,opt=_allocate_priority_coverage(values,[0,0,1],1,2,bounded=True,complete_groups=groups,
                      cached_urls=frozenset(["cached"]),max_fresh_reads=1)
        self.assertEqual(o,[["cached"],["fresh1"],[]])
        self.assertEqual(m["read_budget"]["fresh_urls"],1)
        o,m,opt=_allocate_priority_coverage(values,[0,0,1],1,2,bounded=True,complete_groups=groups,
                      cached_urls=frozenset(["cached"]),max_fresh_reads=0)
        self.assertEqual(m["complete_tasks_covered"],0)
        self.assertEqual(o,[["cached"],[],[]])

    def test_actual_retained_body_competes_under_fresh_budget(self):
        rows=[("seed","BLOCKING",["S1","S2"]),("a","BLOCKING",["A1","A2"]),
              ("b","BLOCKING",["B1","B2"]),("c","BLOCKING",["C1","C2"])]
        inc={"S1":["cached"],"S2":["cached"],"A1":["broad","cached"],"A2":["cached"],
             "B1":["broad"],"B2":["b2"],"C1":["broad"],"C2":["c2"]}
        q,a,s,b,d=fixture_with_leads(("cache","Controlled cache scope",1,rows,inc))
        tasks={t["key"]:t["task_id"] for t in build(q)["next_tasks"] if t.get("key")}
        seed=[x for x in d if x["task_id"]==tasks["seed"]]
        rest=[x for x in d if x["task_id"]!=tasks["seed"]]
        first=finish(start(q,[],seed,max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                           source_reader=FixtureReader()))
        for fresh,old_calls,new_calls in ((1,1,0),(0,0,0)):
            for policy,calls in ((OLD,old_calls),(NEW,new_calls)):
                rd=FixtureReader()
                r=start(q,first["waves"],rest,max_queries=0,max_urls_per_association=1,max_unique_urls=1,
                        max_fresh_reads=fresh,anchors=[],source_reader=rd,lead_policy=policy)
                self.assertEqual(len(rd.calls),calls)
                ready={t.get("key") for t in finish(r)["workbench"]["review_queue"]}
                self.assertEqual("a" in ready,policy==NEW or fresh==0)
                if not calls:
                    self.assertEqual(r["collection"]["metrics"]["retained_page_reuses"],1)

    def test_actual_search_shared_url_respects_36_associations(self):
        from execution_workbench_queries import route_bounded_complete_coverage
        early=[f"S{i:02d}" for i in range(1,33)]
        rows=[("early1","BLOCKING",early),("early2","BLOCKING",early),
              ("late1","BLOCKING",["U1","U2"]),("late2","BLOCKING",["V1","V2"])]
        inc={a:["shared"] for _,_,alts in rows for a in alts}
        skip={("early1",a) for a in early[20:]}|{("early2",a) for a in early[16:]}
        q,a,s,b,_=fixture_with_leads(("cap","Controlled cap scope",1,rows,inc),missing=skip)
        qp=plan(q,max_queries=36,anchors=a,skip_associations=s);sr=FixtureHits(inc)
        receipt=search(q,qp,reader=sr)
        old=route_bounded_coverage(q,qp,receipt,max_urls_per_association=1,max_unique_urls=b)
        new=route_bounded_complete_coverage(q,qp,receipt,max_urls_per_association=1,max_unique_urls=b)
        self.assertEqual(len(sr.calls),24)
        self.assertEqual(old["allocation_metrics"]["covered_associations"],36)
        self.assertEqual(new["allocation_metrics"]["covered_associations"],36)
        self.assertEqual(new["allocation_metrics"]["complete_tasks_covered"],2)
        self.assertEqual(score(old["directives"],required(q))[0],0)
        self.assertEqual(new["unique_urls"],1)
        self.assertTrue(new["first_cover_optimization"]["exact_first_cover_for_supplied_priority"])

    def test_cap_and_large_fallback(self):
        from execution_workbench_queries import _allocate_priority_coverage,_complete_lead_groups
        tasks={str(i):dict(task_id=str(i),priority="BLOCKING",alternatives=["a","b"]) for i in range(25)}
        pairs=[(t,a) for a in ("a","b") for t in tasks]
        groups=_complete_lead_groups(pairs,tasks)
        o,m,opt=_allocate_priority_coverage([["shared"]]*50,[0]*50,1,1,bounded=True,complete_groups=groups)
        self.assertEqual(m["covered_associations"],36)
        self.assertEqual(m["complete_tasks_covered"],18)
        self.assertTrue(opt["exact_first_cover_for_supplied_priority"])
        values=[[f"{t}-{a}"] for t,a in pairs[:16]+pairs[25:41]]
        sub=pairs[:16]+pairs[25:41];groups=_complete_lead_groups(sub,tasks)
        o,m,opt=_allocate_priority_coverage(values,[0]*32,1,8,bounded=True,complete_groups=groups)
        self.assertEqual(m["complete_tasks_covered"],4)
        self.assertFalse(opt["exact_first_cover_for_supplied_priority"])
        self.assertEqual(opt["mode"],"GREEDY_FALLBACK")

if __name__=="__main__":unittest.main()
