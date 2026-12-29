"""Synthetic scope rechecks through the same callable query/round operations."""
import copy
import unittest
from execution_workbench import build
from execution_workbench_cli import dispatch
from execution_workbench_queries import plan, search
from execution_workbench_round import start, complete, preview, ResearchRoundSession
from test_execution_workbench_round import notes, OPTIONS
from test_execution_workbench_sources import inputs, Reader, A, B

C="https://three.example/terms"


def ready():
    req,ds=inputs()
    first=start(req,[],ds[:2],**OPTIONS,source_reader=Reader({A:"Fixture A",B:"Fixture B"}))
    done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
    return done["next_request"],done["waves"],[{k:ds[0][k] for k in ("task_id","alternative")}]


def keys(packet):
    return {(a["task_id"],a["alternative"]) for q in packet["queries"] for a in q["associations"]}


class RecheckEntrypoints(unittest.TestCase):
    def test_standalone_cli_reuses_exact_planner_for_explicit_review_recheck(self):
        req,waves,selected=ready()
        env=dict(operation="plan_queries",request=req,max_queries=36,anchors=[])
        prior=dispatch(env)
        self.assertEqual(prior,plan(req,max_queries=36,anchors=[]))
        expected=plan(req,max_queries=36,anchors=[],recheck_associations=selected)
        target=(selected[0]["task_id"],selected[0]["alternative"])
        self.assertEqual(keys(expected)-keys(prior),{target})
        self.assertEqual(dispatch(dict(env,recheck_associations=selected)),expected)
        self.assertFalse(expected["execution_authorized"])
        for bad in (selected+selected,[dict(selected[0],alternative="wrong")]):
            with self.assertRaises(ValueError):dispatch(dict(env,recheck_associations=bad))

    def test_single_collection_session_exact_scope_and_no_old_link_repeat(self):
        req,waves,selected=ready()
        opts=dict(OPTIONS,max_queries=36)
        original=copy.deepcopy(selected)
        target=(original[0]["task_id"],original[0]["alternative"])
        expected=preview(req,waves,[],**opts,recheck_associations=original)
        old=preview(req,waves,[],**opts)
        self.assertEqual(keys(expected["query_plan"])-keys(old["query_plan"]),{target})
        session=ResearchRoundSession(req,waves,[],**opts,recheck_associations=selected)
        selected[0]["alternative"]="changed caller"
        self.assertEqual(session.preview(),expected)
        q=next(q for q in expected["query_plan"]["queries"] if target in
               {(a["task_id"],a["alternative"]) for a in q["associations"]})
        class Search:
            def __init__(self):self.calls=[]
            def search(self,item):
                self.calls.append(item["phrase"])
                return [{"kind":"web","url":A},{"kind":"web","url":C}] if item["phrase"]==q["phrase"] else []
        s=Search()
        receipt=search(expected["active_request"],expected["query_plan"],reader=s)
        self.assertEqual(len(s.calls),len(expected["query_plan"]["queries"]))
        session.attach_search_result(receipt)
        pre=session.preview()
        self.assertEqual(pre["fresh_source_urls"],[C])
        self.assertEqual(pre["directives"],[dict(original[0],urls=[C])])
        read=Reader({C:"Fresh fixture result"})
        result=session.collect(source_reader=read,expected_preview_fingerprint=pre["preview_fingerprint"])
        self.assertEqual(read.reads,[C])
        self.assertEqual(result["prior_waves"],waves)
        self.assertTrue(any(x["url"]==C for x in result["collection"]["review_items"]))
        self.assertFalse(result["execution_authorized"])
        with self.assertRaises(ValueError):session.collect(source_reader=read)
        self.assertEqual(read.reads,[C])

    def test_invalid_session_scope_fails_closed_and_legacy_default_unchanged(self):
        req,waves,selected=ready()
        opts=dict(OPTIONS,max_queries=36)
        default=ResearchRoundSession(req,waves,[],**opts).preview()
        self.assertEqual(default,preview(req,waves,[],**opts))
        self.assertEqual(default,ResearchRoundSession(req,waves,[],**opts,recheck_associations=[]).preview())
        for bad in (selected+selected,[dict(selected[0],task_id="unbound")]):
            with self.assertRaises(ValueError):
                ResearchRoundSession(req,waves,[],**opts,recheck_associations=bad)
