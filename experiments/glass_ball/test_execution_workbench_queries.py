"""Generic query planning with explicitly synthetic search transport."""
import copy
import unittest
from test_execution_workbench import request
from execution_workbench import build
from execution_intelligence import _fingerprint

class Search:
    def __init__(self, hits=None):self.calls=[];self.hits=hits or []
    def search(self,item):self.calls.append(item);return self.hits


class QueryTests(unittest.TestCase):
    def test_three_mechanisms_are_scoped_not_discovered_and_keep_all_unknowns(self):
        from execution_workbench_queries import plan
        for business,buyer,offer in [
            ("Fixture repair membership","Maintenance buyers","Periodic repair access"),
            ("Fixture materials distribution","Material buyers","Matched delivery"),
            ("Fixture export service","Administrative buyers","Recurring reports")]:
            req=request(business,buyer,offer)
            r=plan(req,max_queries=2)
            self.assertEqual(len(r["queries"]),2)
            self.assertTrue(all(business in q["phrase"] for q in r["queries"]))
            self.assertEqual(len(r["workbench"]["tasks"]),19)
            self.assertTrue(r["deferred_associations"])
            self.assertFalse(r["execution_authorized"])

    def test_same_query_reuses_search_but_keeps_alternative_jobs(self):
        from execution_workbench_queries import plan, search, route
        req=request()
        req["focus"]["permissions"]=dict(question="Compare provider rule",alternatives=["Provider plan A","Provider plan B"],decision="Review permissions")
        task=next(t for t in build(req)["next_tasks"] if t["lever"]=="permissions")
        anchors=[dict(task_id=task["task_id"],alternative=a,scope_anchor="Equipment rental",alternative_anchor="Provider plan",intent="provider rule")
                 for a in task["alternatives"]]
        r=plan(req,max_queries=3,anchors=anchors)
        reader=Search([{"kind":"web","url":"https://one.example/terms","title":"Fixture","snippet":""},
                       {"kind":"web","url":"https://one.local/terms","title":"Unsafe","snippet":""}])
        receipt=search(req,r,reader=reader)
        self.assertEqual(len(reader.calls),3)
        self.assertEqual(len(r["queries"][-1]["associations"]),2)
        routed=route(req,r,receipt,max_urls_per_association=1,max_unique_urls=1)
        self.assertEqual(len(routed["directives"]),4)
        self.assertEqual(routed["unique_urls"],1)
        self.assertEqual(len(routed["rejected_leads"]),3)
        self.assertFalse(routed["source_context_authenticated"])

    def test_long_anchor_unresolved_and_unsafe_or_forged_scope_refused(self):
        from execution_workbench_queries import plan,search,route
        req=request("An exceptionally long explicit fixture business name that must not be truncated under the source provider's query limit")
        r=plan(req,max_queries=10)
        self.assertEqual(r["queries"],[])
        self.assertTrue(all(x["reason"]=="NEEDS_SHORT_SCOPE_ANCHOR" for x in r["deferred_associations"]))
        req=request(); r=plan(req,max_queries=2)
        bad=copy.deepcopy(r);bad["queries"][0]["phrase"]="Unrelated business"
        with self.assertRaises(ValueError):search(req,bad,reader=Search())
        result=search(req,r,reader=Search([{"kind":"web","url":"https://one.example/terms"}]))
        tamper=copy.deepcopy(result);tamper["queries"][0]["hits"][0]["url"]="https://two.example/terms"
        with self.assertRaises(ValueError):route(req,r,tamper,max_urls_per_association=1,max_unique_urls=1)

    def test_offline_snapshot_cli_requires_exact_queries_and_retains_empty_leads(self):
        from execution_workbench_cli import dispatch
        req=request()
        r=dispatch(dict(operation="plan_queries",request=req,max_queries=2,anchors=[]))
        snapshots={q["phrase"]:[] for q in r["queries"]}
        receipt=dispatch(dict(operation="search_snapshot",request=req,query_plan=r,snapshots=snapshots))
        routed=dispatch(dict(operation="route_leads",request=req,query_plan=r,search_result=receipt,
                             max_urls_per_association=1,max_unique_urls=1))
        self.assertEqual(routed["directives"],[])
        self.assertEqual(len(routed["unresolved_associations"]),3)
        self.assertEqual({x["reason"] for x in routed["unresolved_associations"]},{"NO_RETURNED_LEADS","QUERY_BUDGET_DEFERRED"})
        with self.assertRaises(ValueError):
            dispatch(dict(operation="search_snapshot",request=req,query_plan=r,snapshots={}))

    def test_exact_anchor_options_preserve_original_receipts_and_distinct_supplemental_questions(self):
        from execution_workbench_queries import plan,suggest_anchors
        from execution_workbench_cli import dispatch
        req=request("An exceptionally long explicit fixture business name that must not be truncated under the source provider's query limit")
        req["supplemental"]=[dict(key=k,lever="permissions",priority="BLOCKING",depends_on=[],question=q,
            alternatives=[],decision="Verify exact fixture terms",evidence_needed="Primary terms")
            for k,q in (("export_rule","Export license rule"),("access_rule","Operator access rule"))]
        original=plan(req,max_queries=8)
        s=suggest_anchors(req,original)
        self.assertEqual(s,dispatch(dict(operation="suggest_query_anchors",request=req,query_plan=original)))
        proposals={r["task_id"]:r for r in s["associations"]}
        tasks={t["key"]:t for t in original["workbench"]["tasks"] if "key" in t}
        selected=[]
        for key in ("export_rule","access_rule"):
            t=tasks[key]
            choices=proposals[t["task_id"]]["options"]
            self.assertTrue(choices)
            selected.append(next(c["anchor"] for c in choices if c["anchor"]["intent"]==t["question"]))
        anchored=plan(req,max_queries=8,anchors=selected)
        self.assertEqual(len({q["phrase"] for q in anchored["queries"] if any(a["task_id"] in [t["task_id"] for t in tasks.values()] for a in q["associations"])}),2)
        self.assertEqual(plan(req,max_queries=8),original)
        self.assertFalse(s["execution_authorized"])

    def test_composable_literal_components_cover_long_question_and_alternative_without_guessing(self):
        from execution_workbench_queries import plan,suggest_anchor_components
        from execution_workbench_anchor_benchmark import fixtures,_expected
        from execution_workbench_cli import dispatch
        for fixture in fixtures():
            req=fixture["request"];base=plan(req,max_queries=36);expected=_expected(fixture)
            receipt=suggest_anchor_components(req,base)
            by_key={(r["task_id"],r["alternative"]):r for r in receipt["associations"]}
            for anchor in expected:
                row=by_key[anchor["task_id"],anchor["alternative"]]
                self.assertIn(anchor["scope_anchor"],[x["text"] for x in row["scope_options"]])
                self.assertIn(anchor["alternative_anchor"],[x["text"] for x in row["alternative_options"]])
                self.assertIn(anchor["intent"],[x["text"] for x in row["intent_options"]])
                self.assertTrue(row["requires_explicit_selection"])
            self.assertEqual(receipt,dispatch(dict(operation="suggest_query_anchor_components",request=req,query_plan=base)))
            self.assertEqual(plan(req,max_queries=36),base)
            self.assertFalse(receipt["execution_authorized"])

    def test_reviewed_anchor_selection_preserves_original_deferrals_and_association_identity(self):
        from execution_workbench_queries import plan,apply_anchor_review
        from execution_workbench_cli import dispatch
        req=request()
        req["supplemental"]=[dict(key=k,lever="permissions",priority="BLOCKING",depends_on=[],question=q,
            alternatives=[],decision="Verify fixture",evidence_needed="Primary access terms")
            for k,q in (("access_contract","Contract access rule"),("access_platform","Platform access rule"))]
        tasks={t.get("key",t["lever"]):t["task_id"] for t in build(req)["next_tasks"]}
        skip=dict(task_id=tasks["buyer"],alternative=None)
        base=plan(req,max_queries=3,skip_associations=[skip])
        selections=[dict(task_id=tasks[k],alternative=None,action="USE_LITERAL_ANCHOR",
            anchor=dict(task_id=tasks[k],alternative=None,scope_anchor="Equipment rental",alternative_anchor=None,intent=intent))
            for k,intent in (("access_contract","access rule"),("access_platform","access rule"))]
        reviewed=apply_anchor_review(req,base,selections)
        self.assertEqual(reviewed,dispatch(dict(operation="apply_query_anchor_review",request=req,query_plan=base,selections=selections)))
        shared=next(q for q in reviewed["shared_query_reviews"] if len(q["associations"])==2)
        self.assertTrue(shared["distinct_decision_questions"])
        self.assertTrue(shared["independent_context_review_required"])
        self.assertEqual({a["task_id"] for a in shared["associations"]},{tasks["access_contract"],tasks["access_platform"]})
        self.assertIn(skip,reviewed["query_plan"]["skip_associations"])
        self.assertEqual(plan(req,max_queries=3,skip_associations=[skip]),base)
        self.assertFalse(reviewed["execution_authorized"])
        wrong=dict(task_id=tasks["buyer"],alternative=None,action="USE_LITERAL_ANCHOR",
            anchor=dict(task_id=tasks["buyer"],alternative=None,scope_anchor="Equipment rental",alternative_anchor=None,intent="buyer"))
        with self.assertRaises(ValueError):apply_anchor_review(req,base,[wrong])
        resumed=apply_anchor_review(req,base,[dict(wrong,action="RESUME_WITH_LITERAL_ANCHOR")])
        self.assertNotIn(skip,resumed["query_plan"]["skip_associations"])
        with self.assertRaises(ValueError):apply_anchor_review(req,base,[dict(selections[0],anchor=dict(selections[0]["anchor"],intent="fabricated claim"))])
        with self.assertRaises(ValueError):apply_anchor_review(req,base,[selections[0],selections[0]])

    def test_coverage_first_lead_budget_avoids_starving_distinct_questions(self):
        from execution_workbench_queries import plan,search,route,route_coverage
        from execution_workbench_cli import dispatch
        req=request();qp=plan(req,max_queries=3)
        class Snapshot:
            def __init__(self,rows):self.rows=iter(rows)
            def search(self,item):return [dict(kind="web",url="https://fixture.example/"+u) for u in next(self.rows)]
        sr=search(req,qp,reader=Snapshot([["a","b","c"],["d","e"],["f","g"]]))
        old=route(req,qp,sr,max_urls_per_association=3,max_unique_urls=3)
        new=route_coverage(req,qp,sr,max_urls_per_association=3,max_unique_urls=3)
        self.assertEqual(len(old["directives"]),1)
        self.assertEqual(len(new["directives"]),3)
        self.assertEqual(new["unique_urls"],3)
        self.assertEqual(new["allocation_metrics"]["covered_associations"],3)
        self.assertEqual(new,dispatch(dict(operation="route_leads_coverage",request=req,query_plan=qp,search_result=sr,
            max_urls_per_association=3,max_unique_urls=3)))
        self.assertEqual(sum(len(x["remaining_urls"]) for x in new["lead_routing"]),4)
        self.assertFalse(new["execution_authorized"])
        shared=search(req,qp,reader=Snapshot([["a","shared"],["b","shared"],["c","shared"]]))
        better=route_coverage(req,qp,shared,max_urls_per_association=2,max_unique_urls=1)
        self.assertEqual(len(better["directives"]),3)
        self.assertEqual(better["unique_urls"],1)
        self.assertTrue(all(d["urls"]==["https://fixture.example/shared"] for d in better["directives"]))
        self.assertEqual(better["allocation_metrics"]["shared_source_urls"],1)
        # A blocker dominates material coverage under a genuinely tight budget.
        req["supplemental"]=[dict(key="block",lever="permissions",priority="BLOCKING",depends_on=[],question="Fixture binding rule",
            alternatives=[],decision="Resolve prerequisite",evidence_needed="Primary binding rule")]
        blocker=next(t for t in build(req)["next_tasks"] if t.get("key")=="block")
        qp=plan(req,max_queries=4,anchors=[dict(task_id=blocker["task_id"],alternative=None,scope_anchor="Equipment rental",alternative_anchor=None,intent="Fixture binding rule")])
        sr=search(req,qp,reader=Snapshot([["blocker"],["shared"],["shared"],["shared"]]))
        prior=route_coverage(req,qp,sr,max_urls_per_association=2,max_unique_urls=1)
        self.assertEqual(prior["allocation_metrics"]["priority"]["BLOCKING"]["covered"],1)
        self.assertEqual(prior["allocation_metrics"]["priority"]["MATERIAL"]["covered"],0)
        self.assertEqual(len(prior["unresolved_associations"]),3)

    def test_bounded_exact_coverage_solves_overlap_trap_and_falls_back_cheaply(self):
        from execution_workbench_queries import plan,search,route_coverage,route_bounded_coverage
        from execution_workbench_lead_budget_benchmark import fixtures,Reader
        from execution_workbench_cli import dispatch
        req,qp,_,rows,budget=fixtures()[-1]
        sr=search(req,qp,reader=Reader(rows))
        greedy=route_coverage(req,qp,sr,max_urls_per_association=3,max_unique_urls=budget)
        exact=route_bounded_coverage(req,qp,sr,max_urls_per_association=3,max_unique_urls=budget)
        self.assertEqual(greedy["allocation_metrics"]["covered_associations"],5)
        self.assertEqual(exact["allocation_metrics"]["covered_associations"],6)
        self.assertEqual(exact["unique_urls"],2)
        self.assertEqual(exact["first_cover_optimization"]["mode"],"EXACT_BOUNDED")
        self.assertEqual(exact,dispatch(dict(operation="route_leads_bounded_coverage",request=req,query_plan=qp,search_result=sr,
            max_urls_per_association=3,max_unique_urls=budget)))
        req=request();qp=plan(req,max_queries=3)
        sr=search(req,qp,reader=Reader([[str(i)+"-"+str(j) for j in range(7)] for i in range(3)]))
        fall=route_bounded_coverage(req,qp,sr,max_urls_per_association=4,max_unique_urls=6)
        # Equivalent incidence masks compress to only 3 first-cover choices,
        # despite 21 distinct links; depth and every unused URL are retained.
        self.assertEqual(fall["first_cover_optimization"]["mode"],"EXACT_BOUNDED")
        self.assertEqual(fall["first_cover_optimization"]["distinct_incidence_masks"],3)
        self.assertEqual(fall["allocation_metrics"]["covered_associations"],3)
        self.assertEqual(sum(len(x["selected_urls"])+len(x["remaining_urls"]) for x in fall["lead_routing"]),21)
        req=request()
        req["supplemental"]=[dict(key="k"+str(i),lever="permissions",priority="MATERIAL",depends_on=[],question="Fixture distinct "+str(i),
            alternatives=[],decision="Fixture decision "+str(i),evidence_needed="Primary terms") for i in range(15)]
        anchors=[dict(task_id=t["task_id"],alternative=None,scope_anchor="Equipment rental",alternative_anchor=None,intent=t["question"])
            for t in build(req)["next_tasks"] if "key" in t]
        qp=plan(req,max_queries=36,anchors=anchors)
        sr=search(req,qp,reader=Reader([[str(i)] for i in range(len(qp["queries"]))]))
        large=route_bounded_coverage(req,qp,sr,max_urls_per_association=1,max_unique_urls=6)
        self.assertEqual(large["first_cover_optimization"]["mode"],"GREEDY_FALLBACK")
        self.assertEqual(large["allocation_metrics"]["covered_associations"],6)
        self.assertFalse(large["execution_authorized"])

    def test_priority_query_breadth_prevents_first_task_alternatives_starving_distinct_decisions(self):
        from execution_workbench_queries import plan,search,route_bounded_coverage,apply_anchor_review
        from execution_workbench_round import preview,ResearchRoundSession
        from execution_workbench_cli import dispatch
        for business,buyer,offer in [
            ("Fixture repair membership","Maintenance buyers","Repair access"),
            ("Fixture material exchange","Fabricators","Matched stock"),
            ("Fixture administrative service","Office teams","Document preparation"),
            ("Fixture inspection coordination","Inspection teams","Coordination")]:
            req=request(business,buyer,offer)
            req["focus"]["buyer"]=dict(question="Compare buyer requirements",alternatives=["Buyer A","Buyer B","Buyer C"],decision="Select exact buyer scope")
            old=plan(req,max_queries=2)
            self.assertEqual(len({a["task_id"] for q in old["queries"] for a in q["associations"]}),1)
            self.assertEqual(old,plan(req,max_queries=2,query_policy="ORDERED"))
            new=plan(req,max_queries=2,query_policy="PRIORITY_TASK_COVERAGE")
            self.assertEqual(len({a["task_id"] for q in new["queries"] for a in q["associations"]}),2)
            self.assertEqual(new["query_allocation"]["distinct_tasks_covered"],2)
            all_pairs={(t["task_id"],a) for t in build(req)["next_tasks"] for a in t["alternatives"] or [None]}
            self.assertEqual({(a["task_id"],a["alternative"]) for q in new["queries"] for a in q["associations"]}|{(a["task_id"],a["alternative"]) for a in new["deferred_associations"]},all_pairs)
            reader=Search([{"kind":"web","url":"https://fixture.example/terms"}])
            sr=search(req,new,reader=reader)
            self.assertEqual(len(reader.calls),2)
            self.assertTrue(route_bounded_coverage(req,new,sr,max_unique_urls=1,max_urls_per_association=1)["directives"])
            opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],query_policy="PRIORITY_TASK_COVERAGE")
            self.assertEqual(preview(req,[],[],**opts)["query_plan"],new)
            session=ResearchRoundSession(req,[],[],**opts)
            session.attach_search_result(sr)
            self.assertEqual(session.preview()["query_plan"],new)
            self.assertEqual(dispatch(dict(operation="plan_queries",request=req,max_queries=2,anchors=[],query_policy="PRIORITY_TASK_COVERAGE")),new)
            first=new["queries"][0]["associations"][0]
            self.assertEqual(apply_anchor_review(req,new,[dict(task_id=first["task_id"],alternative=first["alternative"],action="KEEP_ORIGINAL",anchor=None)])["query_plan"],new)
        # Explicit BLOCKING tasks get their first queries before MATERIAL roots.
        req=request()
        req["supplemental"]=[dict(key="critical_"+str(i),lever="permissions",priority="BLOCKING",depends_on=[],question=f"Fixture specific blocking question {i}",
            alternatives=["One","Two"],decision="Verify constraint",evidence_needed="Exact primary fixture rule") for i in range(2)]
        tasks=[t for t in build(req)["next_tasks"] if t.get("priority")=="BLOCKING"]
        anchors=[dict(task_id=t["task_id"],alternative=a,scope_anchor=req["scope"]["business"],alternative_anchor=a,intent=t["question"]) for t in tasks for a in t["alternatives"]]
        new=plan(req,max_queries=2,anchors=anchors,query_policy="PRIORITY_TASK_COVERAGE")
        self.assertEqual({a["task_id"] for q in new["queries"] for a in q["associations"]},{t["task_id"] for t in tasks})
