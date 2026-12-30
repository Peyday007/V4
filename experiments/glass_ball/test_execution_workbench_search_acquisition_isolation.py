"""Synthetic transport capture isolation; no provider invocations."""
from copy import deepcopy
import unittest
from execution_workbench_queries import plan,search,route,_provider_phrase_key
from test_execution_workbench_sources import inputs,A

def without_time(r):
    return {k:v for k,v in r.items() if k not in ("captured_at","search_fingerprint")}

class AcquiringReader:
    def __init__(self,*,reuse=False,mutate_index=None,invalid_index=None):
        self.calls=[];self.keys=[];self.shared={};self.reuse=reuse
        self.mutate_index=mutate_index;self.invalid_index=invalid_index
    def search(self,item):
        raise AssertionError("explicit acquisition method required")
    def _capture(self,item):
        self.calls.append(dict(item))
        index=len(self.calls)-1
        if index==self.mutate_index:item["phrase"]="changed transport request"
        key=self.shared if self.reuse else {}
        key.update(kind=item["kind"],phrase=_provider_phrase_key(item["phrase"]))
        if index==self.invalid_index:key["phrase"]="unrelated acquisition"
        self.keys.append(key)
        return [{"kind":"web","url":A}],None,dict(id=f"{index+1:032x}",mode="ACQUIRED",provider_key=key)
    def search_with_acquisition(self,item):
        return self._capture(item)
    def refresh_search_with_acquisition(self,item):
        return self._capture(item)

class SearchAcquisitionIsolationTests(unittest.TestCase):
    def capture(self,reader,*,refresh=False,max_queries=5):
        req,_=inputs();qp=plan(req,max_queries=max_queries)
        kwargs=dict(refresh_query_ids=[q["query_id"] for q in qp["queries"]]) if refresh else {}
        result=search(req,qp,reader=reader,**kwargs)
        return req,qp,result
    def validate(self,req,qp,result):
        routed=route(req,qp,result,max_urls_per_association=1,max_unique_urls=1)
        self.assertEqual(routed["search_result"],result)
        self.assertFalse(routed["execution_authorized"])
        return routed
    def test_reused_key_and_post_return_mutation_do_not_corrupt_prior_rows(self):
        for refresh in (False,True):
            with self.subTest(refresh=refresh):
                ordinary=AcquiringReader();req,qp,baseline=self.capture(ordinary,refresh=refresh)
                self.assertGreater(len(qp["queries"]),1)
                reader=AcquiringReader(reuse=True);_,_,result=self.capture(reader,refresh=refresh)
                self.assertEqual(without_time(result),without_time(baseline))
                original=deepcopy(result)
                reader.shared["phrase"]="mutated after receipt returned"
                self.assertEqual(result,original)
                self.assertEqual(reader.calls,ordinary.calls)
                self.validate(req,qp,result)
    def test_only_mutated_or_invalid_query_fails_and_siblings_route(self):
        for refresh in (False,True):
            reader=AcquiringReader(mutate_index=1,invalid_index=2)
            req,qp,r=self.capture(reader,refresh=refresh)
            self.assertGreaterEqual(len(qp["queries"]),3)
            rows=r["queries"]
            self.assertIsNone(rows[0]["error"])
            self.assertIn("changed exact search request",rows[1]["error"])
            self.assertIn("invalid untrusted search acquisition lineage",rows[2]["error"])
            for i in (1,2):
                self.assertNotIn("acquisition",rows[i]);self.assertEqual(rows[i]["hits"],[])
            self.assertEqual(len(reader.calls),len(qp["queries"]))
            for row in rows[3:]:self.assertIsNone(row["error"])
            self.validate(req,qp,r)
    def test_legacy_and_diagnostic_mutation_is_also_a_scoped_failed_query(self):
        for diagnostic in (False,True):
            class Reader:
                def __init__(self):self.calls=[]
                def search(self,item):
                    self.calls.append(dict(item))
                    if len(self.calls)==2:item["kind"]="guide"
                    return [{"kind":"web","url":A}]
            if diagnostic:
                Reader.search_with_diagnostics=lambda self,item:(self.search(item),None)
            reader=Reader();req,qp,r=self.capture(reader)
            self.assertIsNone(r["queries"][0]["error"])
            self.assertIn("changed exact search request",r["queries"][1]["error"])
            self.assertEqual(r["queries"][1]["hits"],[])
            self.assertEqual(len(reader.calls),len(qp["queries"]))
            self.validate(req,qp,r)

if __name__=="__main__":unittest.main()
