"""Controlled transport incidence only, not semantic or commercial decision proof."""
from collections import defaultdict
from itertools import combinations
from copy import deepcopy
import unittest

from execution_workbench import build
from execution_workbench_queries import plan,search,route_bounded_coverage
from execution_workbench_round import start,complete
from execution_workbench_cli import dispatch
from test_execution_workbench import request

OLD="BOUNDED_PRIORITY_TASK_COVERAGE"
NEW="BOUNDED_PRIORITY_COMPLETE_TASK_COVERAGE"
TIERS=("BLOCKING","MATERIAL","LATER")

# Entries: exact distinct question, declared priority, literal alternatives.
CASES=(
    ("repair-access","Repair access fixture",2,[
        ("full1","BLOCKING",["A1","B1"]),("full2","BLOCKING",["A1","B1"]),
        ("partial1","BLOCKING",["C1","D1"]),("partial2","BLOCKING",["C1","E1"]),
        ("partial3","BLOCKING",["C1","F1"]),("partial4","BLOCKING",["D1","G1"]),
        ("partial5","BLOCKING",["D1","H1"])]),
    ("surplus-shipment","Surplus shipment fixture",3,[
        ("full1","BLOCKING",["A1","B1","C1"]),("full2","BLOCKING",["A1","B1","C1"]),
        ("partial1","BLOCKING",["D1","E1","J1"]),("partial2","BLOCKING",["D1","F1","K1"]),
        ("partial3","BLOCKING",["E1","F1","L1"]),("partial4","BLOCKING",["D1","M1","N1"]),
        ("partial5","BLOCKING",["E1","P1","Q1"]),("partial6","BLOCKING",["F1","R1","S1"])]),
    ("compliance-export","Compliance export fixture",2,[
        ("full1","MATERIAL",["A1","B1"]),("full2","MATERIAL",["A1","B1"]),
        ("partial1","MATERIAL",["C1","D1"]),("partial2","MATERIAL",["C1","E1"]),
        ("partial3","MATERIAL",["D1","F1"]),("later","LATER",["C1","D1"])]),
)

def fixture(case,*,skip_pairs=(),overlong_pairs=()):
    _,business,budget,rows=case
    q=request(business,"Fixture supplied buyer","Fixture supplied offer")
    q["focus"]={};q["supplemental"]=[dict(key=k,lever="permissions",priority=p,depends_on=[],
        question="Verify terms for exact controlled "+k,evidence_needed="Exact supplied fixture terms",
        alternatives=list(a),decision="Compare the named scoped alternatives") for k,p,a in rows]
    tasks=build(q)["next_tasks"];anchors=[];skips=[]
    for t in tasks:
        for a in t["alternatives"] or [None]:
            key=(t.get("key"),a);assoc=dict(task_id=t["task_id"],alternative=a)
            if not t.get("key") or key in skip_pairs:skips.append(assoc);continue
            if key in overlong_pairs:continue
            anchors.append(dict(assoc,scope_anchor=business,alternative_anchor=a,intent="Verify terms"))
    return q,anchors,skips,budget

def chosen(groups):
    return {(a["task_id"],a["alternative"]) for p in groups for a in p["associations"]}

def required(q):
    tasks=build(q)["next_tasks"]
    return {t["task_id"]:(t.get("priority","MATERIAL"),{(t["task_id"],a) for a in t["alternatives"] or [None]}) for t in tasks}

def score(groups,req):
    covered=chosen(groups);vals=[]
    for tier in TIERS:
        sets=[s for p,s in req.values() if p==tier]
        vals.extend((sum(s<=covered for s in sets),sum(bool(s&covered) for s in sets),
                     sum(len(s&covered) for s in sets)))
    return tuple(vals)

class FixtureSearch:
    def __init__(self):self.calls=[]
    def search(self,item):
        self.calls.append(item["phrase"])
        return [dict(kind="web",url="https://fixture.example/terms/"+str(len(self.calls)))]

class FixtureReader:
    def __init__(self):self.calls=[]
    def read(self,item,parse):
        self.calls.append(item["url"]);return "Exact controlled fixture source "+item["url"]

class CompleteQueryCoverageTests(unittest.TestCase):
    def test_distinct_shapes_against_exhaustive_reference_and_current_baseline(self):
        for case in CASES:
            q,anchors,skips,budget=fixture(case);req=required(q)
            full=plan(q,max_queries=36,anchors=anchors,skip_associations=skips)
            baseline=plan(q,max_queries=budget,anchors=anchors,skip_associations=skips,query_policy=OLD)
            selected=plan(q,max_queries=budget,anchors=anchors,skip_associations=skips,query_policy=NEW)
            expected=max(score(group,req) for group in combinations(full["queries"],budget))
            self.assertEqual(score(selected["queries"],req),expected)
            self.assertGreater(sum(expected[::3]),sum(score(baseline["queries"],req)[::3]))
            all_pairs=set().union(*(r for _,r in req.values()))
            deferred={(a["task_id"],a["alternative"]) for a in selected["deferred_associations"]}
            self.assertEqual(chosen(selected["queries"])|deferred,all_pairs)
            self.assertFalse(chosen(selected["queries"])&deferred)
            self.assertEqual(selected["query_allocation"]["complete_tasks_covered"],sum(expected[::3]))
            self.assertEqual(selected["query_allocation"]["priority_complete_tasks"],
                             {tier:expected[i*3] for i,tier in enumerate(TIERS)})
            self.assertTrue(selected["query_allocation"]["exact_priority_complete_coverage"])
            reader=FixtureSearch();receipt=search(q,selected,reader=reader)
            routed=route_bounded_coverage(q,selected,receipt,max_urls_per_association=1,max_unique_urls=budget)
            self.assertEqual(len(reader.calls),budget)
            self.assertEqual({(d["task_id"],d["alternative"]) for d in routed["directives"]},chosen(selected["queries"]))
            self.assertFalse(selected["execution_authorized"]);self.assertFalse(routed["source_context_authenticated"])

    def test_skipped_and_unanchorable_are_not_complete_even_if_other_side_selected(self):
        long="Long literal "+("x"*85)
        case=("long-skip","Fixture short",2,[("skip","BLOCKING",["A1","B1"]),
            ("long","BLOCKING",["A1",long]),("real","BLOCKING",["A1","C1"])])
        q,a,s,b=fixture(case,skip_pairs={("skip","B1")},overlong_pairs={("long",long)})
        p=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=NEW)
        self.assertEqual(p["query_allocation"]["complete_tasks_covered"],1)
        self.assertEqual(p["query_allocation"]["distinct_tasks_eligible_for_complete_coverage"],1)
        did={t.get("key"):t["task_id"] for t in build(q)["tasks"] if t.get("key")}
        deferred={(x["task_id"],x["alternative"]):x["reason"] for x in p["deferred_associations"]}
        self.assertEqual(deferred[did["skip"],"B1"],"EXPLICIT_ASSOCIATION_DEFERRED")
        self.assertEqual(deferred[did["long"],long],"NEEDS_SHORT_SCOPE_ANCHOR")
        self.assertFalse(p["execution_authorized"])

    def test_priority_precedes_later_completion_and_fallback_report_is_honest(self):
        case=("priority","Fixture priority",1,[("urgent","BLOCKING",["A1","B1"]),
            ("later1","LATER",["C1","D1"]),("later2","LATER",["C1","D1"]),
            ("single","LATER",[])])
        q,a,s,b=fixture(case);p=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=NEW)
        self.assertEqual(p["query_allocation"]["priority_complete_tasks"]["LATER"],0)
        self.assertEqual(p["query_allocation"]["priority_distinct_tasks"]["BLOCKING"],1)
        case=("fallback","Fixture fallback",8,[(f"t{i}","BLOCKING",[f"X{i:02d}",f"Y{i:02d}"]) for i in range(8)])
        q,a,s,b=fixture(case);p=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=NEW)
        prior=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy="PRIORITY_TASK_COVERAGE")
        self.assertEqual(p["query_allocation"]["mode"],"GREEDY_FALLBACK")
        self.assertFalse(p["query_allocation"]["exact_priority_complete_coverage"])
        self.assertGreaterEqual(score(p["queries"],required(q)),score(prior["queries"],required(q)))
        self.assertEqual(len(p["queries"]),8)

    def test_actual_round_query_plan_search_review_and_historical_existing_policy(self):
        q,a,s,b=fixture(CASES[0]);old_before=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=OLD)
        expected=plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=NEW)
        sr,rd=FixtureSearch(),FixtureReader()
        r=start(q,[],[],max_queries=b,max_urls_per_association=1,max_unique_urls=b,anchors=a,
                defer_associations=s,query_policy=NEW,lead_policy="BOUNDED_PRIORITY_COVERAGE",
                search_reader=sr,source_reader=rd)
        self.assertEqual(r["query_plan"],expected)
        self.assertEqual(len(sr.calls),b);self.assertEqual(len(rd.calls),b)
        notes=[dict(review_id=x["review_id"],quote=next(p["text"] for p in r["collection"]["pages"] if p["url"]==x["url"]),
            classification="SUPPORTS_CONTEXT",claim="Predeclared controlled fixture label",decision_effect="Retain independent review")
            for x in r["collection"]["review_items"]]
        done=complete(r,notes,recheck_by="2027-01-05T00:00:00Z")
        self.assertFalse(done["execution_authorized"])
        self.assertEqual(plan(q,max_queries=b,anchors=a,skip_associations=s,query_policy=OLD),old_before)
        # Existing caller CLI carries new policy in the exact generic planning API.
        q2=request("Explicit controlled scope");p=plan(q2,max_queries=2,query_policy=NEW)
        self.assertEqual(p,dispatch(dict(operation="plan_queries",request=q2,max_queries=2,anchors=[],query_policy=NEW)))

if __name__=="__main__":unittest.main()
