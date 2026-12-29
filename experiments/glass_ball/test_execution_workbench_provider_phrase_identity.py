"""Distinct synthetic Unicode text is not one exact provider query."""
import unittest
from unittest.mock import patch
from copy import deepcopy
from execution_intelligence import _fingerprint,NOT_AUTHORIZED
from execution_workbench import build
from execution_workbench_queries import plan,search,route,_plan_from_work
from execution_workbench_round import start
from execution_workbench_query_progress import prepare_query_progress
from test_execution_workbench import request
from test_execution_workbench_queries import Search

CASES=(("Fixture documents","Straße","Strasse"),
       ("Fixture parts","ﬂow","flow"),
       ("Fixture scheduling","Σ","ς"))

def inputs(case):
    name,a,b=case
    req=request(name,"Assigned reviewers","Explicit handling")
    req["focus"]["permissions"]=dict(question="Compare stated permission paths",alternatives=[a,b],
                                    decision="Keep distinct permissions unknown")
    work=build(req)
    target=next(t for t in work["next_tasks"] if t["lever"]=="permissions")
    skip=[dict(task_id=t["task_id"],alternative=x) for t in work["next_tasks"] if t!=target
          for x in t["alternatives"] or [None]]
    return req,target,skip

def historical_plan(req,work,**kw):
    # Exact original algorithm; on the prior implementation itself, the
    # private compatibility switch did not yet exist.
    try:return _plan_from_work(req,work,_legacy_casefold=True,**kw)
    except TypeError as e:
        if "_legacy_casefold" not in str(e):raise
        return _plan_from_work(req,work,**kw)

def historical_round(req,skip,error=None,acquisition_id=None):
    # Build the exact legacy original round with synthetic recorded response,
    # not by performing any new provider search under an obsolete identity.
    def old_plan(req,work,**kw):return historical_plan(req,work,**kw)
    def capture(req,qp,**kw):
        p=dict(protocol="goal5_untrusted_search_leads_v1",query_plan_fingerprint=qp["query_plan_fingerprint"],
            queries=[dict(query_id=q["query_id"],phrase=q["phrase"],hits=[],invalid_row_count=0,
                          overflow_count=0,error=error) for q in qp["queries"]],
            captured_at="2026-12-25T13:01:00Z",capture_origin="CALLER_SUPPLIED_SEARCH_READER",
            search_freshness_authenticated=False,source_context_authenticated=False,
            execution_authorized=False,authority=NOT_AUTHORIZED)
        if acquisition_id is not None:
            from execution_workbench_queries import _search_body_fingerprint
            for row in p["queries"]:
                row["acquisition"]=dict(id=acquisition_id,mode="ACQUIRED",
                    provider_key=dict(kind="web",phrase=row["phrase"].lower()),
                    result_fingerprint=_search_body_fingerprint(row))
        return dict(p,search_fingerprint=_fingerprint(p))
    with patch("execution_workbench_round._plan_from_work",side_effect=old_plan),patch(
        "execution_workbench_round.search",side_effect=capture):
        return start(req,[],[],max_queries=2,max_urls_per_association=1,max_unique_urls=1,
                     anchors=[],defer_associations=skip,search_reader=Search())

class ProviderPhraseIdentity(unittest.TestCase):
    def test_new_plans_keep_distinct_provider_keys_and_bounded_unsearched_work(self):
        for case in CASES:
            for policy in ("ORDERED","PRIORITY_TASK_COVERAGE","BOUNDED_PRIORITY_TASK_COVERAGE"):
                with self.subTest(case=case[0],policy=policy):
                    req,target,skip=inputs(case)
                    p=plan(req,max_queries=2,skip_associations=skip,query_policy=policy)
                    self.assertEqual(len(p["queries"]),2)
                    self.assertEqual(len({q["query_id"] for q in p["queries"]}),2)
                    self.assertEqual({q["phrase"].lower() for q in p["queries"]},
                        {f"{case[0]} {a} operator eligibility rules terms".lower() for a in target["alternatives"]})
                    reader=Search();r=search(req,p,reader=reader)
                    self.assertEqual(len(reader.calls),2)
                    self.assertEqual(route(req,p,r,max_urls_per_association=1,max_unique_urls=1)["directives"],[])
                    limited=plan(req,max_queries=1,skip_associations=skip,query_policy=policy)
                    self.assertEqual(len(limited["queries"]),1)
                    self.assertEqual(sum(len(q["associations"]) for q in limited["queries"]),1)
                    self.assertEqual(sum(d["reason"]=="QUERY_BUDGET_DEFERRED" for d in limited["deferred_associations"]),1)

    def test_legacy_exact_receipt_replays_but_not_a_new_capture(self):
        for case in CASES:
            req,target,skip=inputs(case)
            old=historical_round(req,skip)
            qp,sr=old["query_plan"],old["search_result"]
            self.assertEqual(len(qp["queries"]),1)
            self.assertEqual(route(req,qp,sr,max_urls_per_association=1,max_unique_urls=1),old["lead_routing"])
            reader=Search()
            with self.assertRaises(ValueError):search(req,qp,reader=reader)
            self.assertEqual(reader.calls,[])
            bad=deepcopy(qp);bad["queries"][0]["phrase"]+=" changed"
            bad["query_plan_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="query_plan_fingerprint"})
            with self.assertRaises(ValueError):route(req,bad,sr,max_urls_per_association=1,max_unique_urls=1)

    def test_pending_legacy_capture_can_resume_exact_round_without_new_transport(self):
        for case in CASES:
            req,target,skip=inputs(case);old=historical_round(req,skip)
            reader=Search()
            options=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                         defer_associations=skip,search_reader=reader)
            resumed=start(req,[],[],**options,search_result=old["search_result"])
            self.assertEqual(reader.calls,[])
            self.assertEqual(resumed["query_plan"],old["query_plan"])
            self.assertEqual(resumed["lead_routing"],old["lead_routing"])
            invalid=deepcopy(old["search_result"])
            invalid["queries"][0]["phrase"]+=" tampered"
            invalid["search_fingerprint"]=_fingerprint({k:v for k,v in invalid.items() if k!="search_fingerprint"})
            with self.assertRaises(ValueError):start(req,[],[],**options,search_result=invalid)

    def test_legacy_empty_attempt_does_not_exhaust_other_provider_literal(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                req,target,skip=inputs(case);old=historical_round(req,skip)
                p=prepare_query_progress(req,[],[old],max_queries=2,max_urls_per_association=1,max_unique_urls=1)
                self.assertEqual(p["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
                self.assertEqual([h["alternative"] for h in p["temporary_empty_query_holds"]],[case[1]])
                pending=p["round_preview"]["query_plan"]["queries"]
                self.assertEqual(len(pending),1)
                self.assertEqual([a["alternative"] for a in pending[0]["associations"]],[case[2]])
                self.assertFalse(p["execution_authorized"])

    def test_legacy_failed_acquisitions_do_not_spend_unsearched_literal_and_refresh_exact_key(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                req,target,skip=inputs(case)
                prior=[historical_round(req,skip,"Controlled route error",acquisition_id=c*32) for c in ("a","b")]
                settings=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1)
                p=prepare_query_progress(req,[],prior,**settings)
                self.assertEqual([h["alternative"] for h in p["temporary_failed_search_query_holds"]],[case[1]])
                held=p["temporary_failed_search_query_holds"][0]
                self.assertEqual(held["observed_route_invocations"],2)
                self.assertEqual(held["hold_reason"],"DISTINCT_NO_LEAD_ACQUISITIONS_EXHAUSTED")
                self.assertEqual([a["alternative"] for q in p["round_preview"]["query_plan"]["queries"] for a in q["associations"]],[case[2]])
                retry=prepare_query_progress(req,[],prior,retry_failed_searches=True,**settings)
                current=retry["round_preview"]["query_plan"]["queries"]
                self.assertEqual(len(current),2)
                self.assertEqual(retry["explicit_search_refresh_query_ids"],
                    [q["query_id"] for q in current if q["associations"][0]["alternative"]==case[1]])

    def test_provider_equivalent_case_still_reuses_one_query(self):
        req,target,skip=inputs(("Fixture reports","Report","REPORT"))
        p=plan(req,max_queries=2,skip_associations=skip)
        self.assertEqual(len(p["queries"]),1)
        self.assertEqual(len(p["queries"][0]["associations"]),2)
        self.assertEqual(p,historical_plan(req,p["workbench"],max_queries=2,skip_associations=skip))

if __name__=="__main__":unittest.main()
