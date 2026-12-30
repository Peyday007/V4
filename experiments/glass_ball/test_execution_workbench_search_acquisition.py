"""Controlled acquisition/cache lineage, never authenticated source freshness."""
import copy
import unittest
from unittest.mock import patch

from execution_intelligence import _fingerprint
from execution_workbench_queries import plan, route, search, _read_search_capture
from execution_workbench_query_progress import prepare_query_progress
from execution_workbench_round import start
from test_execution_workbench import request
from test_execution_workbench_search_diagnostics import ControlledReader, Script, source_for

REJECTED = {"kind":"web", "url":"https://unsafe.local/fixture", "title":"Fixture rejected lead", "snippet":""}
OPTS = dict(max_queries=1, max_urls_per_association=1, max_unique_urls=1)


class AcquisitionReader(ControlledReader):
    def search_with_acquisition(self, item):
        return self.source.search_with_acquisition(item)


def rounds(req, readers):
    return [start(req, [], [], anchors=[], search_reader=reader, **OPTS) for reader in readers]


def progress(req, prior):
    return prepare_query_progress(req, [], prior, **OPTS)


class SearchAcquisitionTests(unittest.TestCase):
    def test_four_mechanisms_distinguish_cached_and_genuine_retries(self):
        for name, kind, expected_count, expected_mode in (
            ("Fixture equipment rental", "cached", 1, "CACHE_REPLAY"),
            ("Fixture data service", "partial_cache", 1, "CACHE_REPLAY"),
            ("Fixture license", "distinct", 2, "ACQUIRED"),
            ("Fixture fulfillment", "prepared", 0, "CACHE_UNOBSERVED"),
        ):
            with self.subTest(kind=kind):
                req=request(name,"Fixture buyer","Fixture offer")
                index1=Script([] if kind=="prepared" else [[REJECTED]])
                index2=Script([[REJECTED]] if kind=="distinct" else [])
                web=Script([OSError("fixture partial failure")] if kind=="partial_cache" else [[],[]] if kind=="distinct" else [] if kind=="prepared" else [[]])
                src=source_for(index1)
                reader=AcquisitionReader(src)
                if kind=="prepared":
                    phrase=plan(req,max_queries=1)["queries"][0]["phrase"]
                    src.cache[("web",phrase.lower())]=[REJECTED]
                other=AcquisitionReader(source_for(index2)) if kind=="distinct" else reader
                with patch("market_sources.web_search",web):
                    historical=rounds(req,[reader,other])
                a,b=[r["search_result"]["queries"][0]["acquisition"] for r in historical]
                self.assertEqual(b["mode"],expected_mode)
                if kind=="distinct":self.assertNotEqual(a["id"],b["id"])
                else:self.assertEqual(a["id"],b["id"])
                self.assertEqual(len(index1.calls)+len(index2.calls),expected_count)
                self.assertEqual(len(web.calls),expected_count)
                self.assertNotEqual(historical[0]["search_result"]["search_fingerprint"],historical[1]["search_result"]["search_fingerprint"])
                p=progress(req,historical)
                hold=p["temporary_failed_search_query_holds"][0]
                self.assertEqual(hold["observed_route_invocations"],expected_count)
                self.assertEqual(hold["hold_reason"],"DISTINCT_NO_LEAD_ACQUISITIONS_EXHAUSTED" if kind=="distinct" else "CACHE_REPEATED_NEEDS_REFRESH")
                self.assertEqual(len(hold["attempts"]),2 if kind=="distinct" else 1)
                self.assertNotEqual(p["round_preview"]["search_phrases"], [historical[0]["query_plan"]["queries"][0]["phrase"]])
                self.assertFalse(p["execution_authorized"])

    def test_untagged_legacy_is_replayed_but_not_a_known_new_acquisition(self):
        req=request("Fixture legacy mixed","Fixture buyer","Fixture offer")
        old=ControlledReader(source_for(Script([[REJECTED]])))
        new=AcquisitionReader(source_for(Script([[REJECTED]])))
        with patch("market_sources.web_search",Script([[],[]])):
            prior=rounds(req,[old,new])
        self.assertNotIn("acquisition",prior[0]["search_result"]["queries"][0])
        self.assertIn("acquisition",prior[1]["search_result"]["queries"][0])
        self.assertNotIn("temporary_failed_search_query_holds",progress(req,prior))
        # Prior untagged protocol continues to count distinct retained receipt
        # identities for local routing; not evidence of fresh provider work.
        legacy=ControlledReader(source_for(Script([[REJECTED]])))
        with patch("market_sources.web_search",Script([[]])):
            other=rounds(req,[legacy])[0]
        p=progress(req,[prior[0],other])
        self.assertEqual(len(p["temporary_failed_search_query_holds"][0]["attempts"]),2)

    def test_same_acquisition_conflicting_body_and_mismatched_key_are_not_spendable(self):
        req=request("Fixture inconsistent acquisition","Fixture buyer","Fixture offer")
        class Conflicting:
            def __init__(self):self.n=0
            def search(self,item):raise AssertionError("explicit acquisition used")
            def search_with_acquisition(self,item):
                self.n+=1
                hit={**REJECTED,"url":"https://unsafe.local/fixture"+str(self.n)}
                return [hit],None,{"id":"a"*32,"mode":"ACQUIRED","provider_key":{"kind":item["kind"],"phrase":" ".join(item["phrase"].split())[:80].lower()}}
        reader=Conflicting()
        prior=rounds(req,[reader,reader])
        hold=progress(req,prior)["temporary_failed_search_query_holds"][0]
        self.assertEqual(hold["hold_reason"],"CONFLICTING_ACQUISITION_REQUIRES_EXPLICIT_REFRESH")
        self.assertEqual(hold["observed_route_invocations"],0)
        self.assertEqual(len(hold["attempts"]),2)
        qp=prior[0]["query_plan"]
        forged=copy.deepcopy(prior[0]["search_result"])
        forged["queries"][0]["acquisition"]["provider_key"]["phrase"]="different fixture"
        forged["search_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="search_fingerprint"})
        with self.assertRaises(ValueError):route(req,qp,forged,max_urls_per_association=1,max_unique_urls=1)
        forged=copy.deepcopy(prior[0]["search_result"])
        forged["queries"][0]["hits"][0]["title"]="Changed fixture body"
        forged["search_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="search_fingerprint"})
        with self.assertRaises(ValueError):route(req,qp,forged,max_urls_per_association=1,max_unique_urls=1)

    def test_duplicate_original_receipt_is_not_a_second_capture(self):
        req=request("Fixture repeat receipt","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED]]),Script([[]])
        with patch("market_sources.web_search",web):
            first=rounds(req,[AcquisitionReader(source_for(index))])[0]
        with self.assertRaisesRegex(ValueError,"unique original rounds required"):
            progress(req,[first,copy.deepcopy(first)])
        self.assertEqual((len(index.calls),len(web.calls)),(1,1))

    def test_explicit_diagnostic_override_remains_the_transport(self):
        index,web,custom=Script([]),Script([]),Script([[REJECTED]])
        source=source_for(index)
        item={"kind":"web","phrase":"  FIXTURE   transport "}
        source.search_with_diagnostics=lambda q:(custom(q["phrase"]),"FIXTURE_DIAGNOSTIC")
        with patch("market_sources.web_search",web):
            self.assertEqual(_read_search_capture(source,item),([REJECTED],"FIXTURE_DIAGNOSTIC",None))
        self.assertEqual(len(custom.calls),1)
        self.assertEqual((index.calls,web.calls),([],[]))

    def test_failed_empty_retries_get_distinct_observed_route_ids(self):
        req=request("Fixture retry","Fixture buyer","Fixture offer")
        index,web=Script([OSError("fixture index"),[REJECTED]]),Script([OSError("fixture web"),[]])
        reader=AcquisitionReader(source_for(index))
        with patch("market_sources.web_search",web):
            prior=rounds(req,[reader,reader])
        a,b=[r["search_result"]["queries"][0]["acquisition"] for r in prior]
        self.assertEqual((a["mode"],b["mode"]),("ACQUIRED","ACQUIRED"))
        self.assertNotEqual(a["id"],b["id"])
        self.assertEqual(progress(req,prior)["temporary_failed_search_query_holds"][0]["observed_route_invocations"],2)
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))

    def test_external_cache_replacement_or_mutation_loses_old_lineage(self):
        index,web=Script([[],[REJECTED]]),Script([[],[]])
        source=source_for(index)
        item={"kind":"web","phrase":"fixture external cache"}
        key=("web",item["phrase"])
        with patch("market_sources.web_search",web):
            rows,err,first=source.search_with_acquisition(item)
            self.assertEqual((rows,err),([],None))
            source.cache[key]=[]  # a different unobserved empty object
            rows,err,second=source.search_with_acquisition(item)
            self.assertEqual((rows,err),([REJECTED],None))
            self.assertNotEqual(first["id"],second["id"])
            self.assertEqual(second["mode"],"ACQUIRED")
            # Legacy contract returns a raw mutable list, and its replacement
            # or mutation is not attributable to the old provider invocation.
            rows.append({**REJECTED,"title":"Externally changed fixture"})
            row,err,mutated=source.search_with_acquisition(item)
            self.assertEqual(len(row),2)
            self.assertEqual((err,mutated["mode"],mutated["id"]),("SEARCH_CACHE_COMPLETENESS_UNKNOWN","CACHE_UNOBSERVED",None))
            source.cache[key]=[REJECTED]
            _,err,replaced=source.search_with_acquisition(item)
            self.assertEqual((err,replaced["mode"],replaced["id"]),("SEARCH_CACHE_COMPLETENESS_UNKNOWN","CACHE_UNOBSERVED",None))
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))
