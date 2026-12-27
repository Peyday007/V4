"""Exact bound next-query collection; no real source transport."""
import unittest
from execution_workbench_bounded_query_benchmark import CASES
from test_execution_workbench_query_progress import first,Transport,PAGE,notes
from execution_workbench_query_progress import prepare_query_progress
from execution_workbench_round import start,complete

BUDGETS=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
def replay(case):
    from execution_workbench_query_progress import start_query_progress
    q,h,r,_,_=first(case)
    p=prepare_query_progress(q,h,[r],**BUDGETS)
    old=Transport();manual=start(q,h,[],**p["next_round_options"],search_reader=old,source_reader=old)
    new=Transport();round_=start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
        search_reader=new,source_reader=new,**BUDGETS)
    assert round_["query_plan"]==manual["query_plan"] and round_["directives"]==manual["directives"]
    assert round_["collection"]["review_items"]==manual["collection"]["review_items"]
    assert new.searches==old.searches and new.reads==old.reads
    assert round_["prior_waves"]==h and not round_["execution_authorized"]
    out=complete(round_,notes(round_),recheck_by="2027-01-04T12:00:00Z")
    assert out["waves"][:len(h)]==h
    return dict(fixture=case[0],matches_manual_query_directives_and_review_items=True,searches=len(new.searches),reads=len(new.reads),
        reviews=len(round_["collection"]["review_items"]),prior_waves=len(h),completed_waves=len(out["waves"]))

class BoundProgressTests(unittest.TestCase):
    def test_bound_parity(self):
        for case in CASES:
            with self.subTest(case=case[0]):self.assertEqual(replay(case)["reviews"],4)
    def test_stale_fingerprint_and_blocked_route_before_transport(self):
        from execution_workbench_query_progress import start_query_progress
        q,h,r,_,_=first(CASES[0]);p=prepare_query_progress(q,h,[r],**BUDGETS);t=Transport()
        with self.assertRaises(ValueError):start_query_progress(q,h,[r],expected_fingerprint="0"*64,
            search_reader=t,source_reader=t,**BUDGETS)
        with self.assertRaises(ValueError):start_query_progress(dict(q,as_of="2027-01-04T11:00:00Z"),h,[r],
            expected_fingerprint=p["progress_fingerprint"],search_reader=t,source_reader=t,**BUDGETS)
        q,h,r,_,_=first(CASES[0],partial=True);p=prepare_query_progress(q,h,[r],**BUDGETS)
        with self.assertRaises(ValueError):start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
            search_reader=t,source_reader=t,**BUDGETS)
        self.assertEqual(t.searches,[]);self.assertEqual(t.reads,[])
    def test_imported_receipt_and_cli_snapshots(self):
        from execution_workbench_query_progress import start_query_progress
        from execution_workbench_queries import search
        from execution_workbench_cli import dispatch
        q,h,r,_,_=first(CASES[0]);p=prepare_query_progress(q,h,[r],**BUDGETS);t=Transport()
        sr=search(p["round_preview"]["active_request"],p["round_preview"]["query_plan"],reader=t)
        copy=Transport()
        imported=start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],search_result=sr,
                                      source_reader=copy,**BUDGETS)
        self.assertEqual(imported["search_result"],sr);self.assertFalse(copy.searches);self.assertFalse(copy.reads)
        envelope=dict(operation="query_progress_round_snapshot",request=q,waves=h,prior_rounds=[r],options=BUDGETS,
            expected_fingerprint=p["progress_fingerprint"],search_snapshots={s:[dict(kind="web",url=PAGE)] for s in p["round_preview"]["search_phrases"]},
            source_snapshots={})
        snap=dispatch(envelope)
        self.assertEqual(snap["directives"],imported["directives"])
        self.assertEqual(snap["collection"]["review_items"],imported["collection"]["review_items"])
        with self.assertRaises(ValueError):dispatch(dict(envelope,search_snapshots={**envelope["search_snapshots"],"unused":[]}))
        with self.assertRaises(ValueError):dispatch(dict(envelope,source_snapshots={PAGE:"unused retained original replacement"}))
