"""Internal receipt consistency only, using controlled transport fixtures."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_cache import collect_reusing
from execution_workbench_sources import review
from test_execution_workbench_sources import A, B, Reader, inputs
from test_execution_workbench_retention import wave


def rehash(receipt):
    receipt["collection_fingerprint"]=_fingerprint({k:v for k,v in receipt.items() if k!="collection_fingerprint"})
    return receipt


class CollectionAccountingTests(unittest.TestCase):
    def setUp(self):
        from execution_workbench_sources import collect
        self.q,self.ds=inputs()
        self.r=collect(self.q,self.ds,reader=Reader({A:"Fixture A terms.",B:None}))

    def verify(self,receipt,ds=None):
        return review(self.q,ds or self.ds,receipt,[],expected_fingerprint=receipt["collection_fingerprint"])

    def assert_bad(self,receipt):
        with self.assertRaises(ValueError):
            self.verify(rehash(receipt))

    def test_inconsistent_counts_even_with_valid_recomputed_digest(self):
        for key,value in (("requested_reads",2),("unique_reads",4),("retrieved_pages",999),
                          ("avoided_duplicate_reads",-1),("retrieved_pages",True)):
            with self.subTest(key=key,value=value):
                r=copy.deepcopy(self.r);r["metrics"][key]=value;self.assert_bad(r)

    def test_missing_duplicate_unrelated_and_successful_url_errors(self):
        real=self.r["retrieval_errors"][0]
        for rows in ([],[real,real],[dict(real,url=A)],[dict(real,url="https://unrelated.example/x")],
                     [dict(real,error=23)]):
            with self.subTest(rows=rows):
                r=copy.deepcopy(self.r);r["retrieval_errors"]=rows;self.assert_bad(r)

    def test_authority_and_capture_origin_cannot_be_self_asserted(self):
        for key,value in (("source_freshness_authenticated",True),("best_proven",True),
                          ("source_context_authenticated",True),("capture_origin","ARBITRARY")):
            with self.subTest(key=key):
                r=copy.deepcopy(self.r);r[key]=value;self.assert_bad(r)

    def test_inconsistent_receipt_cannot_enter_retained_projection(self):
        from execution_workbench_retention import merge_context
        r=copy.deepcopy(self.r);r["metrics"]["retrieved_pages"]=999;rehash(r)
        data=dict(request=self.q,directives=self.ds,collection=r,notes=[],
                  expected_fingerprint=r["collection_fingerprint"],recheck_by="2027-01-05T00:00:00Z")
        with self.assertRaises(ValueError):
            merge_context(self.q,[data])
        # Empty exception text is possible on older ordinary OSError reads.
        r=copy.deepcopy(self.r);r["retrieval_errors"][0]["error"]=""
        self.assertEqual(len(self.verify(rehash(r))["missing_reads"]),1)

    def test_actual_callbacks_and_mixed_reuse_stay_compatible(self):
        self.assertEqual(len(self.verify(self.r)["missing_reads"]),1)
        prior=wave(self.q,self.ds[:1])
        reader=Reader({B:None})
        mixed=collect_reusing(self.q,self.ds,[prior],reader=reader)
        self.assertEqual(reader.reads,[B])
        self.assertEqual(mixed["metrics"]["reader_calls"],1)
        self.assertEqual(mixed["metrics"]["retained_page_reuses"],1)
        self.assertEqual(len(self.verify(mixed)["missing_reads"]),1)
        for key,value in (("reader_calls",0),("retained_page_reuses",2)):
            with self.subTest(key=key):
                r=copy.deepcopy(mixed);r["metrics"][key]=value;self.assert_bad(r)
        reader=Reader({})
        all_reused=collect_reusing(self.q,[self.ds[0],self.ds[2]],[prior],reader=reader)
        self.assertEqual(reader.reads,[])
        self.assertEqual(all_reused["metrics"]["reader_calls"],0)
        self.assertEqual(len(self.verify(all_reused,[self.ds[0],self.ds[2]])["missing_reads"]),0)
        # A cache-planned collection can legitimately have no hit and
        # therefore a standard capture origin with extended metrics.
        other=wave(self.q,self.ds[1:2])
        reader=Reader({A:"Fixture A terms."})
        fresh=collect_reusing(self.q,self.ds[:1],[other],reader=reader)
        self.assertEqual(reader.reads,[A])
        self.assertEqual(fresh["metrics"]["retained_page_reuses"],0)
        self.assertEqual(len(self.verify(fresh,self.ds[:1])["missing_reads"]),0)


if __name__=="__main__":
    unittest.main()
