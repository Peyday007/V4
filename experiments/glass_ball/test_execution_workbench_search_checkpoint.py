"""Controlled exact search capture before page-reader prerequisites."""
import unittest
from unittest.mock import patch

import execution_workbench_query_progress as progress
from execution_workbench_cli import dispatch
from execution_workbench_round import start
from test_execution_workbench import request
from test_execution_workbench_search_acquisition import REJECTED,OPTS,rounds
from test_execution_workbench_search_diagnostics import Script,source_for,HIT
from test_execution_workbench_search_refresh import RefreshReader
from test_execution_workbench_sources import Reader


class SearchCheckpoint(unittest.TestCase):
    def test_ordinary_round_missing_page_reader_preserves_exact_capture(self):
        for mechanism in ("Fixture ordinary device","Fixture ordinary service","Fixture ordinary license"):
            with self.subTest(mechanism=mechanism):
                req=request(mechanism,"Fixture buyer","Fixture offer")
                index,web=Script([[HIT]]),Script([[]])
                reader=RefreshReader(source_for(index))
                with patch("market_sources.web_search",web):
                    with self.assertRaises(ValueError) as caught:
                        start(req,[],[],anchors=[],search_reader=reader,**OPTS)
                    checkpoint=caught.exception.capture
                    self.assertEqual(checkpoint["round_preview"]["fresh_source_urls"],[HIT["url"]])
                    result=start(req,[],[],anchors=[],search_result=checkpoint["search_result"],
                        source_reader=Reader({HIT["url"]:"Fixture controlled body."}),**OPTS)
                self.assertEqual((len(index.calls),len(web.calls)),(1,1))
                self.assertEqual(result["search_result"],checkpoint["search_result"])
                self.assertFalse(checkpoint["execution_authorized"])

    def test_direct_only_missing_reader_is_not_mislabeled_captured_search(self):
        from test_execution_workbench_sources import inputs
        req,directives=inputs()
        with self.assertRaises(ValueError) as caught:
            start(req,[],directives,anchors=[],**{**OPTS,"max_queries":0,"max_unique_urls":3})
        self.assertEqual(str(caught.exception),"explicit source reader required")
        self.assertFalse(hasattr(caught.exception,"capture"))

    def test_bound_capture_can_resume_with_no_second_search(self):
        for name in ("Fixture equipment checkpoint","Fixture data checkpoint","Fixture licensing checkpoint"):
            with self.subTest(name=name):
                req=request(name,"Fixture buyer","Fixture offer")
                index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
                reader=RefreshReader(source_for(index))
                opts={**OPTS,"retry_failed_searches":True}
                with patch("market_sources.web_search",web):
                    prior=rounds(req,[reader])
                    p=progress.prepare_query_progress(req,[],prior,**opts)
                    capture=progress.capture_query_progress_search(req,[],prior,expected_fingerprint=p["progress_fingerprint"],
                        search_reader=reader,**opts)
                self.assertEqual(capture["round_preview"]["fresh_source_urls"],[HIT["url"]])
                self.assertFalse(capture["execution_authorized"])
                self.assertEqual((len(index.calls),len(web.calls)),(2,2))
                result=progress.start_query_progress(req,[],prior,expected_fingerprint=p["progress_fingerprint"],
                    search_result=capture["search_result"],source_reader=Reader({HIT["url"]:"Fixture controlled body."}),**opts)
                self.assertEqual(result["search_result"],capture["search_result"])
                self.assertEqual((len(index.calls),len(web.calls)),(2,2))

    def test_start_missing_page_reader_returns_exact_capture_via_valueerror(self):
        req=request("Fixture missing reader","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
        reader=RefreshReader(source_for(index));opts={**OPTS,"retry_failed_searches":True}
        with patch("market_sources.web_search",web):
            prior=rounds(req,[reader])
            p=progress.prepare_query_progress(req,[],prior,**opts)
            with self.assertRaises(ValueError) as caught:
                progress.start_query_progress(req,[],prior,expected_fingerprint=p["progress_fingerprint"],search_reader=reader,**opts)
        capture=caught.exception.capture
        self.assertEqual(capture["round_preview"]["fresh_source_urls"],[HIT["url"]])
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))

    def test_cli_exact_search_receipt_preview_and_import(self):
        req=request("Fixture CLI receipt","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
        reader=RefreshReader(source_for(index));opts={**OPTS,"retry_failed_searches":True}
        with patch("market_sources.web_search",web):
            prior=rounds(req,[reader])
            p=progress.prepare_query_progress(req,[],prior,**opts)
            capture=progress.capture_query_progress_search(req,[],prior,expected_fingerprint=p["progress_fingerprint"],
                search_reader=reader,**opts)
        envelope=dict(request=req,waves=[],prior_rounds=prior,options=opts,
            expected_fingerprint=p["progress_fingerprint"],search_result=capture["search_result"])
        self.assertEqual(dispatch(dict(operation="preview_query_progress_search_receipt",**envelope)),capture)
        with self.assertRaisesRegex(ValueError,"exact fresh"):
            dispatch(dict(operation="query_progress_round_snapshot",**envelope,source_snapshots={}))
        result=dispatch(dict(operation="query_progress_round_snapshot",**envelope,
            source_snapshots={HIT["url"]:"Fixture body."}))
        self.assertEqual(result["search_result"],capture["search_result"])
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))
