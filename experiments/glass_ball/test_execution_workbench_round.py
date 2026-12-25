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
