"""Explicit caller-bound refresh uses the exact held query, not stale cache."""
import unittest
from unittest.mock import patch

from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from execution_workbench_round import start
from execution_workbench_queries import search
from test_execution_workbench_search_acquisition import AcquisitionReader,REJECTED,OPTS,rounds
from test_execution_workbench_search_diagnostics import Script,source_for,HIT
from test_execution_workbench_sources import Reader
from test_execution_workbench import request


class RefreshReader(AcquisitionReader):
    def refresh_search_with_acquisition(self,item):
        return self.source.refresh_search_with_acquisition(item)


class SearchRefresh(unittest.TestCase):
    def test_explicit_bound_retry_invokes_only_the_held_exact_query(self):
        for fixture in ("Fixture equipment refresh","Fixture license refresh"):
            with self.subTest(fixture=fixture):
                req=request(fixture,"Fixture buyer","Fixture offer")
                index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
                reader=RefreshReader(source_for(index))
                with patch("market_sources.web_search",web):
                    prior=rounds(req,[reader,reader])
                    regular=prepare_query_progress(req,[],prior,**OPTS)
                    retry=prepare_query_progress(req,[],prior,retry_failed_searches=True,**OPTS)
                    self.assertNotEqual(regular["round_preview"]["search_phrases"],retry["round_preview"]["search_phrases"])
                    qp=retry["round_preview"]["query_plan"]
                    self.assertEqual(retry["explicit_search_refresh_query_ids"],[qp["queries"][0]["query_id"]])
                    with self.assertRaises(ValueError):
                        start_query_progress(req,[],prior,expected_fingerprint=regular["progress_fingerprint"],
                            retry_failed_searches=True,search_reader=reader,**OPTS)
                    self.assertEqual((len(index.calls),len(web.calls)),(1,1))
                    result=start_query_progress(req,[],prior,expected_fingerprint=retry["progress_fingerprint"],
                        retry_failed_searches=True,search_reader=reader,
                        source_reader=Reader({HIT["url"]:"Controlled fixture source body."}),**OPTS)
                self.assertEqual((len(index.calls),len(web.calls)),(2,2))
                self.assertEqual(index.calls[0],index.calls[1])
                self.assertEqual(result["search_result"]["queries"][0]["hits"],[HIT])
                self.assertEqual(result["search_result"]["queries"][0]["acquisition"]["mode"],"ACQUIRED")
                self.assertNotEqual(result["search_result"]["queries"][0]["acquisition"]["id"],
                    prior[0]["search_result"]["queries"][0]["acquisition"]["id"])
                self.assertTrue(result["lead_routing"]["directives"])
                self.assertFalse(result["execution_authorized"])

    def test_unsupported_reader_and_old_import_fail_before_transport(self):
        req=request("Fixture explicit refresh prerequisite","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED]]),Script([[]])
        reader=AcquisitionReader(source_for(index))
        with patch("market_sources.web_search",web):
            prior=rounds(req,[reader,reader])
            retry=prepare_query_progress(req,[],prior,retry_failed_searches=True,**OPTS)
            with self.assertRaisesRegex(ValueError,"refresh"):
                start_query_progress(req,[],prior,expected_fingerprint=retry["progress_fingerprint"],
                    retry_failed_searches=True,search_reader=reader,**OPTS)
            with self.assertRaisesRegex(ValueError,"refresh"):
                start_query_progress(req,[],prior,expected_fingerprint=retry["progress_fingerprint"],
                    retry_failed_searches=True,search_result=prior[0]["search_result"],**OPTS)
        self.assertEqual((len(index.calls),len(web.calls)),(1,1))

    def test_explicit_retry_after_first_rejected_capture_does_not_require_wasteful_replay(self):
        req=request("Fixture first failed capture","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
        reader=RefreshReader(source_for(index))
        with patch("market_sources.web_search",web):
            prior=rounds(req,[reader])
            retry=prepare_query_progress(req,[],prior,retry_failed_searches=True,**OPTS)
            self.assertEqual(retry["explicit_search_refresh_query_ids"],[prior[0]["query_plan"]["queries"][0]["query_id"]])
            finished=start_query_progress(req,[],prior,expected_fingerprint=retry["progress_fingerprint"],
                retry_failed_searches=True,search_reader=reader,
                source_reader=Reader({HIT["url"]:"Controlled fixture body."}),**OPTS)
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))
        self.assertEqual(finished["search_result"]["queries"][0]["hits"],[HIT])

    def test_two_exact_refreshes_cannot_claim_the_same_new_invocation(self):
        req=request("Fixture dual query","Fixture buyer","Fixture offer")
        opts={**OPTS,"max_queries":2}
        index,web=Script([[REJECTED],[REJECTED]]),Script([[],[]])
        reader=RefreshReader(source_for(index))
        with patch("market_sources.web_search",web):
            prior=[start(req,[],[],anchors=[],search_reader=reader,**opts) for _ in range(2)]
        retry=prepare_query_progress(req,[],prior,retry_failed_searches=True,**opts)
        self.assertEqual(len(retry["explicit_search_refresh_query_ids"]),2)
        class ReusedID:
            def search(self,item):raise AssertionError("only explicit exact refresh should run")
            def refresh_search_with_acquisition(self,item):
                return [REJECTED],None,{"id":"b"*32,"mode":"ACQUIRED",
                    "provider_key":{"kind":item["kind"],"phrase":" ".join(item["phrase"].split())[:80].lower()}}
        with self.assertRaisesRegex(ValueError,"conflicting explicit refresh"):
            start_query_progress(req,[],prior,expected_fingerprint=retry["progress_fingerprint"],
                retry_failed_searches=True,search_reader=ReusedID(),**opts)

    def test_fresh_exact_import_and_nonselected_query_cache_behavior(self):
        req=request("Fixture two-query scope","Fixture buyer","Fixture offer")
        prior_index,prior_web=Script([[REJECTED]]),Script([[]])
        prior_reader=RefreshReader(source_for(prior_index))
        with patch("market_sources.web_search",prior_web):
            prior=rounds(req,[prior_reader])
        opts={**OPTS,"max_queries":2}
        retry=prepare_query_progress(req,[],prior,retry_failed_searches=True,**opts)
        qp=retry["round_preview"]["query_plan"]
        self.assertEqual(len(qp["queries"]),2)
        self.assertEqual(len(retry["explicit_search_refresh_query_ids"]),1)
        index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
        reader=RefreshReader(source_for(index))
        other=next(q for q in qp["queries"] if q["query_id"] not in retry["explicit_search_refresh_query_ids"])
        with patch("market_sources.web_search",web):
            reader.search_with_acquisition({"kind":other["kind"],"phrase":other["phrase"]})
            receipt=search(retry["round_preview"]["active_request"],qp,reader=reader,
                refresh_query_ids=retry["explicit_search_refresh_query_ids"])
        modes={r["query_id"]:r["acquisition"]["mode"] for r in receipt["queries"]}
        self.assertEqual(modes[other["query_id"]],"CACHE_REPLAY")
        self.assertEqual(modes[retry["explicit_search_refresh_query_ids"][0]],"ACQUIRED")
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))
        finished=start_query_progress(req,[],prior,expected_fingerprint=retry["progress_fingerprint"],
            retry_failed_searches=True,search_result=receipt,
            source_reader=Reader({HIT["url"]:"Controlled fixture body."}),**opts)
        self.assertEqual(finished["search_result"],receipt)
        self.assertFalse(finished["execution_authorized"])
