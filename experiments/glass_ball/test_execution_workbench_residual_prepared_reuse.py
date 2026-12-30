"""Synthetic exact-receipt reuse in one invocation; not commercial evidence."""
import unittest
from copy import deepcopy
from unittest.mock import patch
import execution_workbench_queries as queries
from execution_intelligence import _fingerprint
from execution_workbench_query_progress import prepare_query_progress,capture_query_progress_search,start_query_progress
from execution_workbench_round import start,preview
from test_execution_workbench_residual_fresh_progress import CASES,setup,opts,NEW,ready
from test_execution_workbench_complete_lead_coverage import FixtureHits,finish
from test_execution_workbench_complete_query_coverage import FixtureReader

class ResidualPreparedReuseTests(unittest.TestCase):
    def test_bound_exact_plan_reuses_only_same_invocation_validation(self):
        q,waves,first,inc=setup(CASES[0]);o=dict(opts(1),fresh_allocation_policy=NEW)
        original=queries._rebuild_residual_query_context
        searcher,reader=FixtureHits(inc),FixtureReader()
        with patch.object(queries,"_rebuild_residual_query_context",wraps=original) as rebuild:
            p=prepare_query_progress(q,waves,[first],**o)
            cp=capture_query_progress_search(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_reader=searcher,**o)
            r=start_query_progress(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_result=cp["search_result"],source_reader=reader,**o)
            self.assertEqual(rebuild.call_count,0)
            self.assertEqual(len(searcher.calls),1);self.assertEqual(len(reader.calls),1)
            self.assertEqual(ready(finish(r)),{"a","b"})
            external=queries.search(q,p["round_preview"]["query_plan"],reader=FixtureHits(inc),prior_waves=waves)
            self.assertEqual(rebuild.call_count,1)
            route=queries.route_residual_coverage(q,p["round_preview"]["query_plan"],external,max_urls_per_association=1,max_unique_urls=1,prior_waves=waves)
            self.assertEqual(rebuild.call_count,2)
            self.assertEqual(route["directives"],r["lead_routing"]["directives"])

    def test_changed_callback_anchor_is_not_trusted_before_collection(self):
        q,waves,first,inc=setup(CASES[0]);o=dict(opts(1),fresh_allocation_policy=NEW)
        p=prepare_query_progress(q,waves,[first],**o)
        options=deepcopy(p["next_round_options"])
        self.assertTrue(options["anchors"])
        reader=FixtureReader()
        class Mutator(FixtureHits):
            def search(self,item):
                options["anchors"][0]["scope_anchor"]="changed after preparation"
                return super().search(item)
        with self.assertRaises(ValueError):
            start(q,waves,[],**options,search_reader=Mutator(inc),source_reader=reader)
        self.assertFalse(reader.calls)

    def test_mutating_caller_during_source_read_preserves_exact_returned_receipt(self):
        from execution_workbench_continuation import _prior_leads
        q,waves,first,inc=setup(CASES[0]);o=dict(opts(1),fresh_allocation_policy=NEW)
        p=prepare_query_progress(q,waves,[first],**o)
        options=deepcopy(p["next_round_options"])
        qp=preview(q,waves,[],**options)["query_plan"]
        sr=queries.search(q,qp,reader=FixtureHits(inc),prior_waves=waves)
        expected=deepcopy(sr)
        class SourceMutator(FixtureReader):
            def read(self,item,parse):
                options["anchors"][0]["scope_anchor"]="changed during source callback"
                sr["queries"][0]["phrase"]="changed during source callback"
                return super().read(item,parse)
        reader=SourceMutator()
        r=start(q,waves,[],**options,search_result=sr,source_reader=reader)
        self.assertEqual(len(reader.calls),1)
        self.assertEqual(r["query_plan"],p["round_preview"]["query_plan"])
        self.assertEqual(r["search_result"],expected)
        _prior_leads(r)
        self.assertEqual(ready(finish(r)),{"a","b"})

    def test_rehashed_invalid_import_still_rejects_before_reads(self):
        q,waves,first,inc=setup(CASES[0]);o=dict(opts(1),fresh_allocation_policy=NEW)
        p=prepare_query_progress(q,waves,[first],**o)
        cp=capture_query_progress_search(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_reader=FixtureHits(inc),**o)
        for kind in ("wrong_query","authority","bad_counts"):
            sr=deepcopy(cp["search_result"])
            if kind=="wrong_query":sr["queries"][0]["phrase"]="wrong"
            elif kind=="authority":sr["source_context_authenticated"]=True
            else:sr["queries"][0]["invalid_row_count"]=100
            sr["search_fingerprint"]=_fingerprint({k:v for k,v in sr.items() if k!="search_fingerprint"})
            rd=FixtureReader()
            with self.assertRaises(ValueError):start_query_progress(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_result=sr,source_reader=rd,**o)
            self.assertFalse(rd.calls)

if __name__=="__main__":unittest.main()
