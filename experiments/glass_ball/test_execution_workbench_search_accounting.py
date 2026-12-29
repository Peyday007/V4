"""Controlled query receipt structure and diagnostic regression tests."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_queries import plan,search,route
from test_execution_workbench_queries import Search,request


def rehash(receipt):
    receipt["search_fingerprint"]=_fingerprint({k:v for k,v in receipt.items() if k!="search_fingerprint"})
    return receipt


class SearchAccountingTests(unittest.TestCase):
    def setUp(self):
        self.q=request()
        self.p=plan(self.q,max_queries=2)
        self.hit=dict(url="https://one.example/terms",kind="web",title="Fixture",snippet="")
        self.r=search(self.q,self.p,reader=Search([self.hit]))

    def route(self,r):
        return route(self.q,self.p,r,max_urls_per_association=1,max_unique_urls=2)

    def bad(self,r):
        with self.assertRaises(ValueError):
            self.route(rehash(r))

    def test_invalid_row_and_overflow_accounting_rejected_before_route(self):
        for key,value in (("invalid_row_count",999),("invalid_row_count",-1),("invalid_row_count",True),
                          ("overflow_count",1),("overflow_count",-1),("overflow_count",False),
                          ("error",False)):
            with self.subTest(key=key,value=value):
                r=copy.deepcopy(self.r);r["queries"][0][key]=value;self.bad(r)

    def test_invalid_hit_types_and_oversized_fields_cannot_be_routed(self):
        for key,value in (("title",123),("snippet",None),("url",[]),("kind",{}),
                          ("snippet","x"*4001)):
            with self.subTest(key=key):
                r=copy.deepcopy(self.r);r["queries"][0]["hits"][0][key]=value;self.bad(r)

    def test_untrusted_flags_preserved(self):
        for key,value in (("search_freshness_authenticated",True),("source_context_authenticated",True),
                          ("authority","AUTHORIZED")):
            with self.subTest(key=key):
                r=copy.deepcopy(self.r);r[key]=value;self.bad(r)

    def test_valid_bounded_overflow_and_invalid_siblings_preserved(self):
        reader=Search([self.hit]*63+[None,self.hit])
        r=search(self.q,self.p,reader=reader)
        self.assertEqual(len(reader.calls),2)
        for row in r["queries"]:
            self.assertEqual(len(row["hits"]),63)
            self.assertEqual(row["invalid_row_count"],1)
            self.assertEqual(row["overflow_count"],1)
        self.assertEqual(self.route(r)["unique_urls"],1)
        # Historical error may be an empty string; replay its original route
        # rather than rewriting old capture or routing fingerprints.
        legacy=search(self.q,self.p,reader=Search([]))
        legacy["queries"][0]["error"]=""
        self.route(rehash(legacy))

    def test_new_silent_transport_failure_distinct_from_clean_empty(self):
        class Partial:
            def __init__(self):self.calls=0
            def search(self,item):
                self.calls+=1
                if self.calls==1:raise OSError()
                return []
        reader=Partial();r=search(self.q,self.p,reader=reader)
        self.assertEqual(reader.calls,2)
        self.assertTrue(r["queries"][0]["error"])
        self.assertIsNone(r["queries"][1]["error"])
        reasons={u["reason"] for u in self.route(r)["unresolved_associations"]}
        self.assertTrue({"SEARCH_ERROR","NO_RETURNED_LEADS"}<=reasons)


    def test_bound_silent_refresh_receipt_preserved_without_another_search(self):
        from unittest.mock import patch
        from execution_workbench_query_progress import prepare_query_progress,start_query_progress
        from test_execution_workbench_search_acquisition import AcquisitionReader,REJECTED,OPTS,rounds
        from test_execution_workbench_search_diagnostics import Script,source_for
        index,web=Script([[REJECTED]]),Script([[]])
        with patch("market_sources.web_search",web):
            prior=rounds(self.q,[AcquisitionReader(source_for(index))])
        retry=prepare_query_progress(self.q,[],prior,retry_failed_searches=True,**OPTS)
        class SilentRefresh:
            def __init__(self):self.calls=0
            def search(self,item):raise AssertionError("only explicit refresh permitted")
            def refresh_search_with_acquisition(self,item):
                self.calls+=1
                raise OSError()
        reader=SilentRefresh()
        result=start_query_progress(self.q,[],prior,expected_fingerprint=retry["progress_fingerprint"],
            retry_failed_searches=True,search_reader=reader,**OPTS)
        self.assertEqual(reader.calls,1)
        self.assertEqual(result["search_result"]["queries"][0]["error"],"OSError")
        self.assertEqual(result["lead_routing"]["directives"],[])
        self.assertTrue(any(x["reason"]=="SEARCH_ERROR" for x in result["lead_routing"]["unresolved_associations"]))
        self.assertFalse(result["execution_authorized"])


if __name__=="__main__":
    unittest.main()
