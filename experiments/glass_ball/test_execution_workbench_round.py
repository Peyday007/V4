"""Integrated bounded round with synthetic transport only."""
import copy
import unittest
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_queries import Search
from execution_workbench import build

OPTIONS=dict(max_queries=3,max_urls_per_association=1,max_unique_urls=2,anchors=[])

def notes(round_):
    c=round_["collection"]
    return [dict(review_id=x["review_id"],quote=next(p["text"] for p in c["pages"] if p["url"]==x["url"]),
                 classification="SUPPORTS_CONTEXT",claim="Fixture exact context",decision_effect="Check independently")
            for x in c["review_items"]]


class RoundTests(unittest.TestCase):
    def test_explicit_leads_first_then_search_missing_alternative_and_reuse_body(self):
        from execution_workbench_round import start,complete
        req,ds=inputs()
        search=Search([{"kind":"web","url":A}])
        read=Reader({A:"Fixture source A"})
        first=start(req,[],ds[:1],**OPTIONS,search_reader=search,source_reader=read)
        self.assertEqual(search.calls,[])
        self.assertEqual(read.reads,[A])
        self.assertEqual(first["phase"],"DIRECT_LEADS")
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        self.assertFalse(done["execution_authorized"])
        second=start(done["next_request"],done["waves"],[],**OPTIONS,
                     search_reader=search,source_reader=Reader({}))
        self.assertEqual(second["phase"],"SEARCH_LEADS")
        self.assertEqual(len(search.calls),3)
        self.assertEqual(second["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(second["collection"]["metrics"]["retained_page_reuses"],1)
        self.assertNotIn("Owned",[x["alternative"] for x in second["collection"]["review_items"]])
        done2=complete(second,notes(second),recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(len(done2["waves"]),2)
        self.assertEqual(len(done2["workbench"]["tasks"]),19)

    def test_budget_and_empty_sources_preserve_work_without_read_or_review(self):
        from execution_workbench_round import start,complete
        req,_=inputs()
        search=Search(); read=Reader({})
        r=start(req,[],[],max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                search_reader=search,source_reader=read)
        self.assertIsNone(r["collection"])
        self.assertEqual(read.reads,[])
        self.assertEqual(len(search.calls),1)
        self.assertEqual(len(r["workbench"]["tasks"]),19)
        self.assertTrue(r["unresolved"])
        with self.assertRaises(ValueError):complete(r,[],recheck_by="2027-01-01T00:00:00Z")

    def test_tamper_and_offline_snapshot_boundary(self):
        from execution_workbench_cli import dispatch
        from execution_workbench_round import complete
        req,ds=inputs()
        env=dict(operation="research_round_snapshot",request=req,waves=[],directives=ds[:1],options=OPTIONS,
                 search_snapshots={},source_snapshots={A:"Fixture A"})
        r=dispatch(env)
        self.assertEqual(r["collection"]["capture_origin"],"IMPORTED_EXPLICIT_SNAPSHOT")
        bad=copy.deepcopy(r);bad["collection"]["pages"][0]["text"]="fabricated"
        with self.assertRaises(ValueError):complete(bad,notes(r),recheck_by="2027-01-01T00:00:00Z")
        result=dispatch(dict(operation="complete_round",round=r,notes=notes(r),recheck_by="2027-01-01T00:00:00Z"))
        self.assertFalse(result["execution_authorized"])
        with self.assertRaises(ValueError):dispatch(dict(env,source_snapshots={A:"Fixture A",B:"Unrequested"}))

    def test_preview_exact_next_reads_and_resume_without_duplicate_search(self):
        from execution_workbench_round import preview,start,complete
        from execution_workbench_queries import search as query_search
        from execution_workbench_cli import dispatch
        req,ds=inputs()
        pre=preview(req,[],ds[:1],**OPTIONS)
        self.assertEqual(pre["phase"],"DIRECT_LEADS")
        self.assertEqual(pre["fresh_source_urls"],[A])
        self.assertEqual(pre["search_phrases"],[])
        self.assertEqual(len(pre["task_worksheet"]),19)
        self.assertTrue(any(t["route"]=="DEFER_PREREQUISITES" for t in pre["task_worksheet"]))
        self.assertFalse(pre["execution_authorized"])
        env=dict(operation="preview_research_round",request=req,waves=[],directives=ds[:1],options=OPTIONS,search_result=None)
        self.assertEqual(dispatch(env),pre)
        first=start(req,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Fixture A"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        current=done["next_request"];waves=done["waves"]
        upcoming=preview(current,waves,[],**OPTIONS)
        self.assertEqual(upcoming["phase"],"SEARCH_LEADS")
        self.assertEqual(upcoming["search_phrases"],[q["phrase"] for q in upcoming["query_plan"]["queries"]])
        self.assertIsNone(upcoming["fresh_source_urls"])
        sr=Search([{"kind":"web","url":A}])
        receipt=query_search(upcoming["active_request"],upcoming["query_plan"],reader=sr)
        after=preview(current,waves,[],**OPTIONS,search_result=receipt)
        self.assertEqual(after["fresh_source_urls"],[])
        self.assertEqual(after["reused_source_urls"],[A])
        self.assertEqual(after["search_phrases"],[])
        before_calls=len(sr.calls)
        run=start(current,waves,[],**OPTIONS,search_result=receipt,search_reader=sr,source_reader=Reader({}))
        self.assertEqual(len(sr.calls),before_calls)
        self.assertEqual(run["directives"],after["directives"])
        self.assertEqual(run["collection"]["metrics"]["reader_calls"],0)
        snapshot=dispatch(dict(operation="research_round_snapshot",request=current,waves=waves,directives=[],options=OPTIONS,
            search_snapshots={},source_snapshots={},search_result=receipt))
        self.assertEqual(snapshot["directives"],run["directives"])
        bad=copy.deepcopy(receipt);bad["queries"][0]["hits"][0]["url"]=B
        with self.assertRaises(ValueError):preview(current,waves,[],**OPTIONS,search_result=bad)

    def test_in_memory_session_validates_once_isolates_mutation_and_does_not_repeat_reads(self):
        from unittest.mock import patch
        from execution_workbench_round import ResearchRoundSession,_validate_history
        from execution_workbench_queries import search as query_search
        req,_=inputs();original=copy.deepcopy(req)
        reader=Search([{"kind":"web","url":A}])
        with patch("execution_workbench_round._validate_history",wraps=_validate_history) as validation:
            session=ResearchRoundSession(req,[],[],**OPTIONS)
            first=session.preview()
            req["scope"]["business"]="Other unrelated supplied scope"
            first["active_request"]["scope"]["business"]="Tampered"
            clean=session.preview()
            self.assertEqual(clean["active_request"],original)
            receipt=query_search(clean["active_request"],clean["query_plan"],reader=reader)
            with self.assertRaises(ValueError):session.collect(source_reader=Reader({A:"Fixture A"}))
            session.attach_search_result(receipt)
            after=session.preview()
            receipt["queries"][0]["hits"][0]["url"]=B
            self.assertEqual(after["fresh_source_urls"],[A])
            read=Reader({A:"Fixture A"})
            done=session.collect(source_reader=read)
            self.assertEqual(read.reads,[A])
            self.assertEqual(done["directives"],after["directives"])
            self.assertEqual(validation.call_count,1)
            with self.assertRaises(ValueError):session.collect(source_reader=read)

    def test_explicit_lead_policies_reuse_allocator_through_direct_search_session_and_cli(self):
        from execution_workbench_round import start,preview,ResearchRoundSession
        from execution_workbench_queries import search as query_search,route_bounded_coverage
        from execution_workbench_cli import dispatch
        req,ds=inputs()
        # Two alternatives can use B; first association also has an unrelated A.
        direct=[dict(ds[0],urls=[A,B]),ds[1],dict(ds[2],urls=[B])]
        opts=dict(OPTIONS,max_unique_urls=1)
        old=preview(req,[],direct,**opts)
        self.assertEqual(len(old["directives"]),1)
        self.assertEqual(old,preview(req,[],direct,**opts,lead_policy="ORDERED"))
        for mode in ("GREEDY_PRIORITY_COVERAGE","BOUNDED_PRIORITY_COVERAGE"):
            options=dict(opts,lead_policy=mode)
            pre=preview(req,[],direct,**options)
            self.assertEqual(pre["lead_policy"],mode)
            self.assertEqual(len(pre["directives"]),3)
            self.assertEqual(pre["fresh_source_urls"],[B])
            self.assertTrue(any(A in x.get("urls",[]) for x in pre["unresolved"]))
            read=Reader({B:"Synthetic shared source"})
            session=ResearchRoundSession(req,[],direct,**options)
            self.assertEqual(session.preview(),pre)
            got=session.collect(source_reader=read)
            self.assertEqual(read.reads,[B])
            self.assertEqual(got["directives"],pre["directives"])
            self.assertEqual(got["lead_policy"],mode)
            self.assertEqual(got["direct_allocation"],pre["direct_allocation"])
            via=dispatch(dict(operation="preview_research_round",request=req,waves=[],directives=direct,options=options,search_result=None))
            self.assertEqual(via,pre)
        options=dict(opts,lead_policy="BOUNDED_PRIORITY_COVERAGE")
        ses=ResearchRoundSession(req,[],[],**options);pre=ses.preview()
        reader=Search([{"kind":"web","url":A},{"kind":"web","url":B}])
        receipt=query_search(req,pre["query_plan"],reader=reader)
        expected=route_bounded_coverage(req,pre["query_plan"],receipt,max_unique_urls=1,max_urls_per_association=1)
        ses.attach_search_result(receipt)
        after=ses.preview()
        self.assertEqual(after["lead_routing"],expected)
        self.assertEqual(after,preview(req,[],[],**options,search_result=receipt))
        read=Reader({A:"Fixture A",B:"Fixture B"})
        calls=len(reader.calls)
        got=start(req,[],[],**options,search_result=receipt,search_reader=reader,source_reader=read)
        self.assertEqual(got["lead_routing"],expected)
        self.assertEqual(len(reader.calls),calls)
        self.assertEqual(read.reads,after["fresh_source_urls"])
        with self.assertRaises(ValueError):preview(req,[],[],**opts,lead_policy="UNREVIEWED")
