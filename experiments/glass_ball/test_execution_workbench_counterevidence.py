"""Controlled exact-source fixture: novel direct context must not be buried."""
import unittest
from execution_workbench_round import start,complete,preview
from execution_workbench import build
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_round import notes

OPTS=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=2,anchors=[],
          lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=2)
CUTOFF="2027-01-01T00:00:00Z"
class ExplicitEvidence(unittest.TestCase):
    def test_new_explicit_counterevidence_routes_without_repeating_reviewed_association(self):
        req,ds=inputs();d=ds[2];tid=d['task_id']
        first=start(req,[],[d],**OPTS,source_reader=Reader({A:'Controlled supporting context'}))
        old=complete(first,notes(first),recheck_by=CUTOFF)
        current=old['next_request'];waves=old['waves']
        self.assertEqual(next(t for t in build(current)['tasks'] if t['task_id']==tid)['route'],
                         'INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW')
        duplicate=preview(current,waves,[d],**OPTS)
        self.assertEqual(duplicate['fresh_source_urls'],[])
        d2=dict(d,urls=[A,B]);r=Reader({B:'Controlled counter context'})
        second=start(current,waves,[d2],**OPTS,source_reader=r)
        self.assertEqual(r.reads,[B])
        self.assertEqual(second['directives'],[dict(d,urls=[B])])
        reviewed=notes(second);reviewed[0]['classification']='CONTRADICTS'
        out=complete(second,reviewed,recheck_by=CUTOFF)
        self.assertEqual(next(t for t in out['workbench']['tasks'] if t['task_id']==tid)['route'],'RESOLVE_CONFLICT')
        self.assertEqual(len(out['waves']),2)
        self.assertFalse(out['execution_authorized'])
        self.assertFalse(out['independent_review_authenticated'])
if __name__=='__main__':unittest.main()
