"""Controlled invocation-local reconstruction regression; no real research."""
import unittest
from copy import deepcopy
from unittest.mock import patch
from test_execution_workbench_sources import inputs, Reader, A, B
from test_execution_workbench_cache import fixture
import execution_workbench_round as rounds
import execution_workbench_sources as sources
from execution_workbench_cache import collect_reusing, plan_reuse, _collect_from_plan

class InvocationDuplicationTests(unittest.TestCase):
    def test_retained_round_reuses_projected_current_workbench(self):
        req,first,ds=fixture()
        opts=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=2,anchors=[])
        with patch.object(rounds,'build',wraps=rounds.build) as build:
            result=rounds.preview(req,[first],ds,**opts)
        self.assertEqual(build.call_count,0)
        self.assertEqual(result['fresh_source_urls'],[B])
        self.assertFalse(result['execution_authorized'])

    def test_retained_collection_does_not_rebuild_exact_prepared_source_plan(self):
        req,first,ds=fixture()
        with patch.object(sources,'build',wraps=sources.build) as build:
            reader=Reader({B:'Synthetic fresh source'})
            c=collect_reusing(req,ds,[first],reader=reader)
        # One original review replay and one current source plan preparation.
        self.assertEqual(build.call_count,2)
        self.assertEqual(reader.reads,[B])
        self.assertEqual(c['metrics']['retained_page_reuses'],1)
        self.assertFalse(c['execution_authorized'])

    def test_changed_current_input_refused_before_reader(self):
        req,first,ds=fixture()
        plan=plan_reuse(req,ds,[first])
        changed=deepcopy(req); changed['scope']['business']='Different supplied business'
        different=deepcopy(ds); different[0]['urls']=[B]
        for request,directives in ((changed,ds),(req,different)):
            with self.subTest(changed=request!=req):
                reader=Reader({})
                with self.assertRaisesRegex(ValueError,'changed after exact source plan'):
                    _collect_from_plan(request,directives,plan,reader=reader,capture_origin='CALLER_SUPPLIED_READER')
                self.assertEqual(reader.reads,[])

if __name__=='__main__':unittest.main()
