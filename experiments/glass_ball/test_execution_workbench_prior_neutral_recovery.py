"""Controlled multi-wave mechanical hold with earlier neutral source context."""
import unittest
from test_execution_workbench_ingest_pending_recovery import setup,capture,routes,CASES,C,READY,HELD,DEFERRED
from test_execution_workbench_sources import A
from execution_workbench_retention import merge_context

EXCLUDED='https://fixture.example/earlier-distinct-exclusion'

def fixture(case,missing=False,recovery='SUPPORTS_CONTEXT',prior='OUT_OF_SCOPE',dispute=False):
    first,pending,cd,tid,_=setup(case,missing)
    q0=dict(pending['request'],as_of='2027-01-04T09:30:00Z')
    excluded,_=capture(q0,[dict(cd,urls=[A if dispute else EXCLUDED])],
        {A if dispute else EXCLUDED:'Original owned fixture' if dispute else 'Distinct earlier excluded fixture'},classification=prior)
    initial=merge_context(pending['request'],[first,excluded,pending])
    hold=next(x for x in initial['findings'] if x['task_id']==tid)
    q3=dict(initial['next_request'],as_of='2027-01-04T11:00:00Z')
    later,reads=capture(q3,[cd],{C:'Recovered fixture read' if missing else 'New exact shared fixture'},classification=recovery)
    return q3,[first,excluded,pending,later],hold,tid,reads

def trace(case,missing=False,recovery='SUPPORTS_CONTEXT'):
    q,w,hold,tid,reads=fixture(case,missing,recovery)
    r=merge_context(q,w);manual=merge_context(dict(q,findings=[x for x in q['findings'] if x!=hold]),w)
    found=r.get('resolved_pending_holds',[])
    return dict(fixture=case[0],missing_read=missing,recovery=recovery,
        held=hold in r['next_request']['findings'],permission=routes(r)['permissions'],dependent=routes(r)['dependent_delivery'],
        exact_manual_routes=routes(r)==routes(manual),original_waves=len(r['history']),
        exact_recovery=bool(found and found[0]['finding']==hold and found[0]['recovery_review_ids']==[w[-1]['notes'][0]['review_id']]),
        original_hold_retained=hold in w[-1]['request']['findings'],source_reads=len(reads),execution_authorized=r['execution_authorized'])

class PriorNeutralRecovery(unittest.TestCase):
    def test_prior_distinct_neutral_and_later_mechanical_recovery(self):
        for case in CASES:
            for missing in (False,True):
                for label in ('SUPPORTS_CONTEXT','OUT_OF_SCOPE'):
                    with self.subTest(case=case[0],missing=missing,recovery=label):
                        row=trace(case,missing,label)
                        self.assertFalse(row['held'])
                        self.assertTrue(row['exact_manual_routes'])
                        self.assertEqual(row['permission'],READY)
                        self.assertNotEqual(row['dependent'],DEFERRED)
                        self.assertTrue(row['exact_recovery'])
                        self.assertTrue(row['original_hold_retained'])
                        self.assertEqual(row['original_waves'],4)
                        self.assertFalse(row['execution_authorized'])
    def test_prior_disputed_and_semantic_hold_remains(self):
        for prior,dispute in (('OUT_OF_SCOPE',True),('PARTIAL',False),('UNKNOWN',False)):
            q,w,hold,tid,_=fixture(CASES[0],True,prior=prior,dispute=dispute)
            result=merge_context(q,w)
            self.assertIn(hold,result['next_request']['findings'])
            self.assertEqual(routes(result)['permissions'],HELD)
            self.assertFalse(result.get('resolved_pending_holds'))
    def test_original_hold_and_independent_manual_hold_not_interchangeable(self):
        q,w,hold,tid,_=fixture(CASES[0],True)
        no_original=merge_context(q,[w[0],w[1],w[-1]])
        self.assertIn(hold,no_original['next_request']['findings'])
        manual=dict(hold,summary='Independent unresolved scope assessment')
        r=merge_context(dict(q,findings=[*q['findings'],manual]),w)
        self.assertIn(manual,r['next_request']['findings'])
        self.assertEqual(routes(r)['permissions'],HELD)

if __name__=='__main__':unittest.main()
