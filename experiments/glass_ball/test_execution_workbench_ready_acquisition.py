"""Controlled acquisition-bound READY search failure recovery, no live research."""
import unittest
from copy import deepcopy
from execution_workbench_round import start,preview
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from test_execution_workbench_incomplete_ready import CASES,Capture,ready_case
from test_execution_workbench_ready_search_retry import OPTIONS
from test_execution_workbench_sources import A

class NoLead(Capture):
    def search_with_acquisition(self,q):
        rows,err,meta=super().search_with_acquisition(q)
        if self.mode=="transport" and q["phrase"]==self.phrase:
            return [],"FIXTURE_TRANSPORT",meta
        return rows,err,meta

class ReadyAcquisitionTests(unittest.TestCase):
    def context(self,case):
        req,waves,pair=ready_case(*case)
        opts=dict(OPTIONS,anchors=[],recheck_associations=[pair])
        qp=preview(req,waves,[],**opts)["query_plan"]
        q=next(q for q in qp["queries"] if pair in [{k:a[k] for k in pair} for a in q["associations"]])
        def capture(mode,identity,acquisition="ACQUIRED",url=A):
            return start(req,waves,[],**opts,search_reader=NoLead(q["phrase"],mode,identity,acquisition_mode=acquisition,url=url))
        def state(rounds,retry=True):
            return prepare_query_progress(req,waves,rounds,retry_failed_searches=retry,**OPTIONS)
        return req,waves,pair,q,capture,state

    def test_cache_empty_and_usable_cannot_hide_no_lead_failure(self):
        for case in CASES:
            for failure,url,expected in (("transport",A,"TRANSPORT_ERROR"),
                    ("clean","https://127.0.0.1/fixture","REJECTED_LEADS")):
                with self.subTest(case=case,failure=failure):
                    req,waves,pair,q,capture,state=self.context(case)
                    failed=capture(failure,"failed",url=url)
                    for mode in ("empty","clean"):
                        with self.subTest(mode=mode):
                            cached=capture(mode,"cached-"+mode,"CACHE_REPLAY")
                            frozen=deepcopy([failed,cached])
                            for prior in ([failed,cached],[cached,failed]):
                                p=state(prior)
                                self.assertEqual(p["explicit_search_refresh_query_ids"],[q["query_id"]])
                                self.assertEqual(p["round_preview"]["search_phrases"],[q["phrase"]])
                                hold=state(prior,False)["temporary_failed_search_query_holds"][0]
                                self.assertEqual(hold["observed_route_invocations"],1)
                                self.assertIn(expected,hold["attempts"][0]["outcomes"])
                                self.assertFalse(p["execution_authorized"])
                            self.assertEqual([failed,cached],frozen)
                    p=state([failed,cached])
                    reader=NoLead(q["phrase"],"empty","fresh-recovery")
                    recovered=start_query_progress(req,waves,[failed,cached],expected_fingerprint=p["progress_fingerprint"],
                        retry_failed_searches=True,search_reader=reader,**OPTIONS)
                    self.assertEqual(reader.refreshes,[q["phrase"]])
                    self.assertNotIn("explicit_search_refresh_query_ids",state([failed,cached,recovered]))

    def test_fresh_recovery_is_not_reopened_by_old_failure_replay(self):
        req,waves,pair,q,capture,state=self.context(CASES[0])
        original=capture("transport","failure")
        recovery=capture("empty","fresh")
        replay=capture("transport","failure","CACHE_REPLAY")
        for history in ([original,recovery,replay],[replay,recovery,original]):
            self.assertNotIn("explicit_search_refresh_query_ids",state(history))
        later=capture("transport","new-failure")
        self.assertEqual(state([original,recovery,replay,later])["explicit_search_refresh_query_ids"],[q["query_id"]])

    def test_colliding_clean_id_never_clears_or_counts_failure(self):
        req,waves,pair,q,capture,state=self.context(CASES[1])
        failed=capture("transport","collision")
        colliding=capture("empty","collision")
        cached=capture("transport","collision","CACHE_REPLAY")
        for history in ([failed,colliding,cached],[cached,colliding,failed]):
            self.assertEqual(state(history)["explicit_search_refresh_query_ids"],[q["query_id"]])
            hold=state(history,False)["temporary_failed_search_query_holds"][0]
            self.assertEqual(hold["observed_route_invocations"],0)
            self.assertEqual(len(hold["attempts"]),1)
            self.assertEqual(set(hold["attempts"][0]["origin_search_fingerprints"]),
                {x["search_result"]["search_fingerprint"] for x in (failed,cached)})
        independent=capture("empty","independent")
        self.assertNotIn("explicit_search_refresh_query_ids",state([failed,colliding,cached,independent]))

if __name__=="__main__":unittest.main()
