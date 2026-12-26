"""No real-world outcome; exact held-out mechanism retry coverage."""
import unittest
from execution_workbench_heldout_retry_benchmark import evaluate

class RetryBenchmark(unittest.TestCase):
    def test_competent_baseline_no_duplicate_successful_association(self):
        r=evaluate()
        self.assertEqual(r["matched_cases"],4)
        self.assertEqual((r["baseline_reviews"],r["workbench_reviews"]),(4,4))
        self.assertEqual((r["baseline_fresh_reads"],r["workbench_fresh_reads"]),(1,1))
        self.assertTrue(all(c["original_waves_retained"]==2 for c in r["cases"]))
        self.assertFalse(r["cases"][-1]["workbench"]["ready"])
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])

    def test_pending_retry_does_not_hide_changed_body_expiry_or_counterevidence(self):
        from execution_workbench_round import start, complete, preview
        from execution_workbench_sources import collect
        from execution_workbench_heldout_context_benchmark import OPTS, ts
        from test_execution_workbench_sources import inputs, Reader, A, B
        from test_execution_workbench_round import notes
        q,ds=inputs();q['as_of']=ts('09:00');a,b,buyer=ds
        first=start(q,[],[a,b],**OPTS,source_reader=Reader({A:'Fixture original A',B:None}))
        old=complete(first,notes(first),recheck_by=ts('12:00'))
        now=dict(old['next_request'],as_of=ts('10:00'))
        # New independently captured context with a changed body at A. It
        # cannot be ignored even though the same URL was already reviewed.
        c=collect(now,[buyer],reader=Reader({A:'Fixture changed A'}))
        wf=dict(request=now,directives=[buyer],collection=c,notes=notes(dict(collection=c)),expected_fingerprint=c['collection_fingerprint'],recheck_by=ts('12:00'))
        later=dict(now,as_of=ts('11:00'))
        changed=preview(later,[*old['waves'],wf],[a,b],**OPTS)
        self.assertCountEqual(changed['fresh_source_urls'],[A,B])
        # Exact old review expires, so neither original link is suppressed.
        stale=preview(dict(now,as_of=ts('12:00')),old['waves'],[a,b],**OPTS)
        self.assertCountEqual(stale['fresh_source_urls'],[A,B])
        # An explicit contrary review at A must still route both leads in
        # conflict resolution, without declaring the opportunity unviable.
        c=collect(now,[a],reader=Reader({A:'Fixture contrary A'}))
        contrary=notes(dict(collection=c));contrary[0]['classification']='CONTRADICTS'
        wf=dict(request=now,directives=[a],collection=c,notes=contrary,expected_fingerprint=c['collection_fingerprint'],recheck_by=ts('12:00'))
        held=preview(later,[*old['waves'],wf],[a,b],**OPTS)
        self.assertCountEqual(held['fresh_source_urls'],[A,B])
        self.assertFalse(held['execution_authorized'])

    def test_automatic_search_does_not_hide_changed_cross_task_body(self):
        from execution_workbench_round import start, complete, preview
        from execution_workbench_sources import collect
        from execution_workbench_heldout_context_benchmark import OPTS, ts
        from test_execution_workbench_sources import inputs, Reader, A, B
        from test_execution_workbench_round import notes
        q,ds=inputs();q['as_of']=ts('09:00');a,b,buyer=ds
        first=start(q,[],[a,b],**OPTS,source_reader=Reader({A:'Fixture original A',B:None}))
        old=complete(first,notes(first),recheck_by=ts('12:00'))
        now=dict(old['next_request'],as_of=ts('10:00'))
        c=collect(now,[buyer],reader=Reader({A:'Fixture changed A'}))
        wf=dict(request=now,directives=[buyer],collection=c,notes=notes(dict(collection=c)),expected_fingerprint=c['collection_fingerprint'],recheck_by=ts('12:00'))
        later=dict(now,as_of=ts('11:00')); assoc={k:a[k] for k in ('task_id','alternative')}
        for opts in (dict(OPTS,max_queries=36),dict(max_queries=36,max_urls_per_association=4,max_unique_urls=8,anchors=[])):
            intact=preview(later,old['waves'],[],**opts)
            self.assertIn(assoc,intact['query_plan']['skip_associations'])
            changed=preview(later,[*old['waves'],wf],[],**opts)
            self.assertNotIn(assoc,changed['query_plan']['skip_associations'])
            # No actual query or reader is invoked by preview; every
            # association either receives a query or an explicit deferral.
            listed=[v for query in changed['query_plan']['queries'] for v in query['associations']]+changed['query_plan']['deferred_associations']
            self.assertTrue(any(all(v[k]==assoc[k] for k in assoc) for v in listed))
            self.assertFalse(changed['execution_authorized'])
