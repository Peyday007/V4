"""Synthetic request-mutation failures; no live source reads."""
from copy import deepcopy
import unittest
from execution_workbench_sources import collect,review
from execution_workbench_cache import collect_reusing
from execution_workbench_retention import merge_context
from execution_workbench_round import start,complete
from test_execution_workbench_sources import inputs,A,B
from test_execution_workbench_cache import fixture,later_wave
from test_execution_workbench_round import OPTIONS,notes

class MutatingReader:
    def __init__(self,changed=None,*,new_url=None,new_kind=None,missing=None):
        self.changed=changed;self.new_url=new_url;self.new_kind=new_kind;self.missing=missing;self.reads=[]
    def read(self,item,parse):
        self.reads.append(item["url"])
        if item["url"]==self.missing:raise OSError("fixture read failure")
        if item["url"]==self.changed:
            if self.new_url:item["url"]=self.new_url
            if self.new_kind:item["kind"]=self.new_kind
        return "Fixture exact body "+item["kind"]+" "+item["url"]

def make_notes(c):
    return [dict(review_id=x["review_id"],
        quote=next(p["text"] for p in c["pages"] if p["url"]==x["url"]),
        classification="SUPPORTS_CONTEXT",claim="Synthetic fixture context",decision_effect="Check independently")
        for x in c["review_items"]]

def without_time(c):
    return {k:v for k,v in c.items() if k not in ("captured_at","collection_fingerprint")}

class SourceCallbackScopeTests(unittest.TestCase):
    def test_direct_changed_url_or_kind_is_missing_for_all_affected_associations(self):
        for change in ({"new_url":B},{"new_kind":"guide"}):
            with self.subTest(change=change):
                req,ds=inputs();reader=MutatingReader(A,**change)
                c=collect(req,ds,reader=reader)
                self.assertCountEqual(reader.reads,[A,B])
                self.assertEqual([p["url"] for p in c["pages"]],[B])
                self.assertEqual([x["url"] for x in c["missing_reads"]],[A,A])
                self.assertEqual([x["url"] for x in c["review_items"]],[B])
                self.assertEqual(len(c["retrieval_errors"]),1)
                self.assertEqual(c["retrieval_errors"][0]["url"],A)
                self.assertIn("changed exact source request",c["retrieval_errors"][0]["error"])
                r=review(req,ds,c,make_notes(c),expected_fingerprint=c["collection_fingerprint"])
                self.assertEqual(len(r["reviewed"]),1)
                self.assertEqual(len(r["missing_reads"]),2)
                self.assertFalse(c["source_context_authenticated"]);self.assertFalse(r["execution_authorized"])

    def test_cache_keeps_exact_original_reuse_but_rejects_mutated_fresh_source(self):
        req,first,ds=fixture();reader=MutatingReader(B,new_url=A)
        c=collect_reusing(req,ds,[first],reader=reader)
        self.assertEqual(reader.reads,[B])
        self.assertEqual(c["metrics"]["retained_page_reuses"],1)
        self.assertEqual(c["metrics"]["reader_calls"],1)
        self.assertEqual(c["pages"],first["collection"]["pages"])
        self.assertEqual([x["url"] for x in c["missing_reads"]],[B])
        self.assertEqual([x["url"] for x in c["review_items"]],[A])
        self.assertIn("changed exact source request",c["retrieval_errors"][0]["error"])
        merged=merge_context(req,[first,later_wave(req,ds,c)])
        self.assertEqual(len(merged["history"]),2)
        self.assertFalse(merged["execution_authorized"])

    def test_round_preserves_sibling_and_original_read_failure_recovery(self):
        req,ds=inputs();r=start(req,[],ds,**OPTIONS,source_reader=MutatingReader(A,new_url=B))
        c=r["collection"]
        self.assertEqual([p["url"] for p in c["pages"]],[B])
        self.assertEqual(len(c["missing_reads"]),2)
        done=complete(r,notes(r),recheck_by="2027-01-01T00:00:00Z")
        self.assertFalse(done["execution_authorized"])
        retry=start(done["next_request"],done["waves"],[ds[0],ds[2]],**OPTIONS,source_reader=MutatingReader())
        self.assertEqual(retry["collection"]["metrics"]["reader_calls"],1)
        self.assertEqual(len(retry["collection"]["review_items"]),2)
        self.assertFalse(retry["execution_authorized"])
        done2=complete(retry,notes(retry),recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(len(done2["waves"]),2)

    def test_ordinary_body_and_failure_controls(self):
        req,ds=inputs()
        a=collect(req,ds,reader=MutatingReader())
        b=collect(req,ds,reader=MutatingReader())
        self.assertEqual(without_time(a),without_time(b))
        self.assertEqual(len(a["review_items"]),3)
        c=collect(req,ds,reader=MutatingReader(missing=A))
        self.assertEqual(len(c["missing_reads"]),2)
        self.assertIn("fixture read failure",c["retrieval_errors"][0]["error"])

if __name__=="__main__":unittest.main()
