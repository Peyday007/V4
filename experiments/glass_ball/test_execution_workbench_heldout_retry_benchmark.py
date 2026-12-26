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
        self.assertCountEqual(changed['fresh_source_urls'],[B])
        self.assertTrue(any(A in d['urls'] for batch in changed['retained_review_plan']['batches'] for d in batch['directives']))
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

    def test_automatic_search_routes_retained_body_before_unanchored_query(self):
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
            self.assertIn(assoc,changed['query_plan']['skip_associations'])
            self.assertTrue(any(r.get("reason")=="QUERY_RETAINED_REVIEW_REQUIRED"
                                and all(r[k]==assoc[k] for k in assoc) for r in changed["unresolved"]))
            self.assertTrue(any(all(d[k]==assoc[k] for k in assoc) for batch in changed["retained_review_plan"]["batches"]
                                for d in batch["directives"]))
            # Competent previous planner knows the association is changed
            # but would perform another query before reviewing saved bytes.
            from execution_workbench_queries import plan
            from test_execution_workbench_queries import Search
            qplan=changed["query_plan"]
            baseline=plan(changed["active_request"],max_queries=opts["max_queries"],anchors=[],
                skip_associations=[x for x in qplan["skip_associations"] if x!=assoc],
                query_policy=qplan.get("query_policy","ORDERED"))
            self.assertEqual(len(baseline["queries"]),len(qplan["queries"])+1)
            non_target=lambda p:{(x["task_id"],x["alternative"]) for q in p["queries"] for x in q["associations"]}-{(a["task_id"],a["alternative"])}
            self.assertEqual(non_target(baseline),non_target(qplan))
            reader=Search()
            ran=start(later,[*old["waves"],wf],[],**opts,search_reader=reader)
            self.assertEqual(len(reader.calls),len(qplan["queries"]))
            self.assertEqual(ran["retained_review_plan"],changed["retained_review_plan"])
            # Explicit focused query still runs, even on a retained body.
            anchor=dict(**assoc,scope_anchor=q["scope"]["business"],alternative_anchor=a["alternative"],intent="operator access")
            anchored=preview(later,[*old["waves"],wf],[],**dict(opts,anchors=[anchor]))
            self.assertNotIn(assoc,anchored["query_plan"]["skip_associations"])
            self.assertTrue(any(all(x[k]==assoc[k] for k in assoc) for query in anchored["query_plan"]["queries"] for x in query["associations"]))
            self.assertTrue(anchored["retained_review_plan"]["batches"])
            self.assertFalse(changed["execution_authorized"])

    def test_ready_task_reopened_by_later_unreviewed_shared_version(self):
        from execution_workbench_round import preview
        from execution_workbench_sources import collect
        from execution_workbench_retention import merge_context
        from execution_workbench_heldout_context_benchmark import OPTS, ts
        from test_execution_workbench_sources import inputs, Reader, A
        from test_execution_workbench_round import notes
        q,ds=inputs();q['as_of']=ts('09:00');buyer,other=ds[2],ds[0];tid=buyer['task_id']
        def capture(q,d,body):
            c=collect(q,[d],reader=Reader({A:body}))
            return dict(request=q,directives=[d],collection=c,notes=notes(dict(collection=c)),expected_fingerprint=c['collection_fingerprint'],recheck_by=ts('12:00'))
        old=capture(q,buyer,'Old fixture body');cur=merge_context(q,[old])['next_request']
        later=dict(cur,as_of=ts('10:00'));changed=capture(later,other,'New fixture body')
        out=merge_context(later,[old,changed]);self.assertIn(tid,{x['task_id'] for x in out['workbench']['next_tasks']})
        pending=next(x for x in out['unresolved'] if x['task_id']==tid)['pending']
        self.assertEqual(pending[0]['reason'],'LATER_SHARED_BODY_REQUIRES_EXACT_ASSOCIATION_REVIEW')
        self.assertFalse(out['execution_authorized'])
        # Archive order is not an implicit freshness decision.
        reverse=merge_context(later,[changed,old]);self.assertIn(tid,{x['task_id'] for x in reverse['workbench']['next_tasks']})
        # A later matching association review retires this mechanical hold,
        # but neither the old body nor the original hold disappears.
        next_q=dict(out['next_request'],as_of=ts('11:00'));reviewed=capture(next_q,buyer,'New fixture body')
        fixed=merge_context(next_q,[old,changed,reviewed]);self.assertIn(tid,{x['task_id'] for x in fixed['workbench']['review_queue']})
        self.assertEqual(len(fixed['history']),3);self.assertFalse(fixed['execution_authorized'])
