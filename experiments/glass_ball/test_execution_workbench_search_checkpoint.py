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

    def test_ordinary_configuration_failure_preserves_exact_search_and_no_repeat(self):
        from execution_workbench_round import SearchReceiptPending
        from market_sources import Sources
        from execution_intelligence import _fingerprint
        from test_execution_workbench_queries import Search
        from test_execution_workbench_round import OPTIONS
        for mechanism in ("Fixture device","Fixture service","Fixture license"):
            for mode in ("missing","origin","absent","noncallable","fixture_native"):
                with self.subTest(mechanism=mechanism,mode=mode):
                    req=request(mechanism,"Fixture buyer","Fixture offer")
                    search=Search([HIT]);reader=Reader({HIT["url"]:"Fixture controlled body"})
                    sources={"missing":None,"origin":reader,"absent":object(),
                        "noncallable":type("BadRead",(),{"read":0})(),"fixture_native":object.__new__(Sources)}
                    bad=dict(source_reader=sources[mode])
                    if mode=="origin":bad["source_capture_origin"]="BAD"
                    with self.assertRaises(SearchReceiptPending) as caught:
                        start(req,[],[],**OPTIONS,search_reader=search,**bad)
                    checkpoint=caught.exception.capture;calls=len(search.calls)
                    self.assertGreater(calls,0);self.assertEqual(reader.reads,[])
                    self.assertEqual(checkpoint["checkpoint_fingerprint"],_fingerprint({k:v for k,v in checkpoint.items() if k!="checkpoint_fingerprint"}))
                    self.assertEqual(checkpoint["query_plan_fingerprint"],checkpoint["round_preview"]["query_plan"]["query_plan_fingerprint"])
                    self.assertEqual(checkpoint["round_preview"]["fresh_source_urls"],[HIT["url"]])
                    self.assertIn("preserve captured search receipt",str(caught.exception))
                    result=start(req,[],[],**OPTIONS,search_result=checkpoint["search_result"],source_reader=reader)
                    self.assertEqual(len(search.calls),calls);self.assertEqual(reader.reads,[HIT["url"]])
                    self.assertEqual(result["search_result"],checkpoint["search_result"])
                    self.assertEqual(result["directives"],checkpoint["round_preview"]["directives"])
                    self.assertFalse(result["execution_authorized"])

    def test_completed_search_never_mislabels_real_callback_failure_as_preflight(self):
        from test_execution_workbench_queries import Search
        from test_execution_workbench_round import OPTIONS
        req=request("Fixture callback failure","Fixture buyer","Fixture offer")
        search=Search([HIT]);calls=[]
        class Broken:
            def read(self,item,parse):
                calls.append(item["url"])
                raise RuntimeError("controlled actual callback failure")
        with self.assertRaisesRegex(RuntimeError,"actual callback failure") as caught:
            start(req,[],[],**OPTIONS,search_reader=search,source_reader=Broken())
        self.assertGreater(len(search.calls),0)
        self.assertEqual(calls,[HIT["url"]]);self.assertFalse(hasattr(caught.exception,"capture"))

    def test_post_search_cache_only_unused_reader_and_exact_recovery(self):
        from execution_workbench_round import SearchReceiptPending,complete
        from test_execution_workbench_sources import inputs,A
        from test_execution_workbench_round import OPTIONS,notes
        from test_execution_workbench_queries import Search
        q,ds=inputs()
        first=start(q,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Retained exact fixture body"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        for bad in (None,object()):
            search=Search([dict(kind="web",url=A)])
            with self.assertRaises(SearchReceiptPending) as caught:
                start(done["next_request"],done["waves"],[],**OPTIONS,search_reader=search,source_reader=bad,source_capture_origin="BAD")
            receipt=caught.exception.capture
            self.assertEqual(receipt["round_preview"]["fresh_source_urls"],[])
            n=len(search.calls)
            got=start(done["next_request"],done["waves"],[],**OPTIONS,search_result=receipt["search_result"],source_reader=bad)
            self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
            self.assertEqual(got["collection"]["metrics"]["retained_page_reuses"],1)
            self.assertEqual(len(search.calls),n)

    def test_bound_configuration_errors_preserve_exact_outer_checkpoint(self):
        from execution_workbench_round import SearchReceiptPending
        from market_sources import Sources
        for mechanism in ("Fixture bound equipment","Fixture bound data","Fixture bound license"):
            for mode in ("origin","absent","fixture_native"):
                with self.subTest(mechanism=mechanism,mode=mode):
                    req=request(mechanism,"Fixture buyer","Fixture offer")
                    index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
                    reader=RefreshReader(source_for(index));opts={**OPTS,"retry_failed_searches":True}
                    page=Reader({HIT["url"]:"Fixture controlled body."})
                    bad=dict(source_reader={"origin":page,"absent":object(),"fixture_native":object.__new__(Sources)}[mode])
                    if mode=="origin":bad["source_capture_origin"]="BAD"
                    with patch("market_sources.web_search",web):
                        prior=rounds(req,[reader]);p=progress.prepare_query_progress(req,[],prior,**opts);fp=p["progress_fingerprint"]
                        with self.assertRaises(SearchReceiptPending) as caught:
                            progress.start_query_progress(req,[],prior,expected_fingerprint=fp,search_reader=reader,**bad,**opts)
                    cp=caught.exception.capture
                    self.assertEqual(cp["protocol"],"goal5_bound_query_search_checkpoint_v1")
                    self.assertEqual(cp["progress_fingerprint"],fp)
                    self.assertEqual(cp,progress.capture_query_progress_search(req,[],prior,expected_fingerprint=fp,
                        search_result=cp["search_result"],**opts))
                    self.assertEqual(page.reads,[]);self.assertEqual((len(index.calls),len(web.calls)),(2,2))
                    got=progress.start_query_progress(req,[],prior,expected_fingerprint=fp,search_result=cp["search_result"],source_reader=page,**opts)
                    self.assertEqual(got["search_result"],cp["search_result"])
                    self.assertEqual(page.reads,[HIT["url"]]);self.assertEqual((len(index.calls),len(web.calls)),(2,2))
                    self.assertFalse(got["execution_authorized"])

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
