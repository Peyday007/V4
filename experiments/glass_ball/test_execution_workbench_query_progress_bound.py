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
    def test_offline_exact_keys_and_single_import_preparation(self):
        from unittest.mock import patch
        from execution_workbench_query_progress import capture_query_progress_search
        import execution_workbench_query_progress as progress
        from execution_workbench_cli import dispatch
        from execution_workbench_round import SearchReceiptPending
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        from test_execution_workbench_queries import Search
        fresh_url="https://fixture.example/new-bound-page"
        for case in CASES:
            q,h,r,_,_=first(case)
            p=prepare_query_progress(q,h,[r],**BUDGETS)
            for mode in ("fresh","cached","empty"):
                with self.subTest(case=case[0],mode=mode):
                    hits=[] if mode=="empty" else [dict(kind="web",url=fresh_url if mode=="fresh" else PAGE)]
                    search_snapshots={phrase:hits for phrase in p["round_preview"]["search_phrases"]}
                    source_snapshots={fresh_url:"Synthetic exact next-page context"} if mode=="fresh" else {}
                    env=dict(operation="query_progress_round_snapshot",request=q,waves=h,prior_rounds=[r],options=BUDGETS,
                             expected_fingerprint=p["progress_fingerprint"],search_snapshots=search_snapshots,source_snapshots=source_snapshots)
                    with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                        capture=capture_query_progress_search(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
                            search_reader=Search(hits),search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",**BUDGETS)
                        self.assertEqual(capture["round_preview"]["fresh_source_urls"],list(source_snapshots))
                        imported={k:v for k,v in env.items() if k!="search_snapshots"}
                        imported["search_result"]=capture["search_result"]
                        actual=dispatch(env)
                        with patch.object(progress,"_prepare_query_progress",wraps=progress._prepare_query_progress) as calls:
                            self.assertEqual(dispatch(imported),actual)
                            self.assertEqual(calls.call_count,1)
                        self.assertEqual(actual["search_result"],capture["search_result"])
                        self.assertFalse(actual["execution_authorized"])
                        for wrong in ({},{**search_snapshots,"unrequested":[]}):
                            with patch("execution_workbench_queries._read_search_capture",side_effect=AssertionError("unexpected query callback")) as queried, \
                                 patch("execution_workbench_sources.SnapshotReader.read",side_effect=AssertionError("unexpected page callback")) as read:
                                with self.assertRaises(ValueError) as bad:dispatch(dict(env,search_snapshots=wrong))
                                self.assertNotIsInstance(bad.exception,SearchReceiptPending)
                                queried.assert_not_called();read.assert_not_called()
                        for route in (env,imported):
                            invalid=[{**source_snapshots,"https://fixture.example/unused":"Unrequested fixture body"}]
                            if source_snapshots:invalid.append({})
                            for wrong in invalid:
                                with patch("execution_workbench_sources.SnapshotReader.read",side_effect=AssertionError("unexpected page callback")) as read:
                                    with self.assertRaises(SearchReceiptPending) as bad:dispatch(dict(route,source_snapshots=wrong))
                                    read.assert_not_called();self.assertEqual(bad.exception.capture,capture)
                        if mode=="fresh":
                            unavailable=dispatch(dict(imported,source_snapshots={fresh_url:None}))
                            self.assertEqual(unavailable["collection"]["retrieval_errors"][0]["url"],fresh_url)
                        elif mode=="empty":
                            self.assertIsNone(actual["collection"])
                        else:
                            self.assertEqual(actual["collection"]["metrics"]["reader_calls"],0)

    def test_bound_capture_and_pending_checkpoint_detach_caller_inputs(self):
        from copy import deepcopy
        from unittest.mock import patch
        from execution_workbench_query_progress import capture_query_progress_search,start_query_progress
        from execution_workbench_round import SearchReceiptPending
        from execution_intelligence import _fingerprint
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        from test_execution_workbench_queries import Search
        fresh_url="https://fixture.example/new-bound-page"
        for case in CASES:
            with self.subTest(case=case[0]):
                q,h,r,_,_=first(case);p=prepare_query_progress(q,h,[r],**BUDGETS)
                with patch("execution_workbench_queries.datetime",FixedCaptureTime):
                    fresh=capture_query_progress_search(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
                        search_reader=Search([dict(kind="web",url=fresh_url)]),**BUDGETS)
                sr=deepcopy(fresh["search_result"])
                imported=capture_query_progress_search(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
                    search_result=sr,**BUDGETS)
                with self.assertRaises(SearchReceiptPending) as pending:
                    start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],search_result=sr,**BUDGETS)
                baseline=deepcopy(fresh)
                self.assertEqual(imported,baseline);self.assertEqual(pending.exception.capture,baseline)
                def check():
                    for returned in (fresh,imported,pending.exception.capture):
                        self.assertEqual(returned,baseline)
                        for obj,key in ((returned,"checkpoint_fingerprint"),(returned["round_preview"],"preview_fingerprint")):
                            self.assertEqual(obj[key],_fingerprint({k:v for k,v in obj.items() if k!=key}))
                sr["queries"][0]["phrase"]="Changed caller search phrase"
                check()
                q["scope"]["objective"]="Changed caller objective"
                check()
                # Earlier exact receipts remain caller-owned; changing them
                # must not mutate the already captured independent checkpoint.
                r["active_request"]["scope"]["business"]="Changed caller historical scope"
                check()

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
