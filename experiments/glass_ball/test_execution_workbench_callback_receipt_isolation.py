"""Synthetic transport callbacks must not corrupt valid read receipts."""
from copy import deepcopy
import unittest
from execution_workbench_round import start,preview,complete
from execution_workbench_queries import search
from execution_workbench_query_progress import prepare_query_progress,capture_query_progress_search,start_query_progress
from execution_workbench_continuation import _prior_leads
from test_execution_workbench_residual_fresh_progress import CASES,setup,opts
from test_execution_workbench_complete_query_coverage import FixtureReader
from test_execution_workbench_complete_lead_coverage import FixtureHits,finish
from test_execution_workbench_sources import inputs
from test_execution_workbench_round import OPTIONS,notes

class CallbackReceiptIsolationTests(unittest.TestCase):
    def test_ordinary_query_source_callback_cannot_change_original_plan_or_import(self):
        q,waves,first,inc=setup(CASES[0]);p=prepare_query_progress(q,waves,[first],**opts(1))
        options=deepcopy(p["next_round_options"])
        qp=preview(q,waves,[],**options)["query_plan"]
        sr=search(q,qp,reader=FixtureHits(inc));expected=deepcopy(sr)
        class Reader(FixtureReader):
            def read(self,item,parse):
                options["anchors"][0]["scope_anchor"]="changed during source callback"
                sr["queries"][0]["phrase"]="changed during source callback"
                return super().read(item,parse)
        rd=Reader()
        r=start(q,waves,[],**options,search_result=sr,source_reader=rd)
        self.assertEqual(len(rd.calls),1)
        self.assertEqual(r["query_plan"],p["round_preview"]["query_plan"])
        self.assertEqual(r["search_result"],expected)
        _prior_leads(r);finish(r)

    def test_direct_fresh_source_callback_cannot_change_request_or_directives(self):
        q,ds=inputs();expected=deepcopy(q)
        chosen=deepcopy(ds[:1]);orig=deepcopy(chosen)
        class Reader(FixtureReader):
            def read(self,item,parse):
                q["scope"]["buyer"]="changed during callback"
                chosen[0]["urls"][:]=["https://wrong.example/changed"]
                return super().read(item,parse)
        rd=Reader();r=start(q,[],chosen,**OPTIONS,source_reader=rd)
        self.assertEqual(r["active_request"],expected)
        self.assertEqual(r["directives"],orig)
        self.assertEqual(rd.calls,orig[0]["urls"])
        done=complete(r,notes(r),recheck_by="2027-01-05T00:00:00Z")
        self.assertFalse(done["execution_authorized"])

    def test_bound_ordinary_import_source_callback_cannot_change_receipt(self):
        q,waves,first,inc=setup(CASES[0]);o=opts(1);p=prepare_query_progress(q,waves,[first],**o)
        cp=capture_query_progress_search(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_reader=FixtureHits(inc),**o)
        sr=deepcopy(cp["search_result"])
        class Reader(FixtureReader):
            def read(self,item,parse):
                sr["queries"][0]["phrase"]="changed during callback"
                return super().read(item,parse)
        reader=Reader()
        r=start_query_progress(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_result=sr,source_reader=reader,**o)
        self.assertEqual(len(reader.calls),1)
        self.assertEqual(r["search_result"],cp["search_result"])
        _prior_leads(r);finish(r)

if __name__=="__main__":unittest.main()
