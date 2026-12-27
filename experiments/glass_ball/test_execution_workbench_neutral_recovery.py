"""Controlled recovery of exact mechanical holds by distinct neutral exclusion."""
import unittest
from test_execution_workbench_ingest_pending_recovery import (
    setup,single,capture,routes,CASES,C,READY,HELD,DEFERRED)
from execution_workbench_retention import merge_context


def fixture(case,missing=False):
    first,pending,cd,tid,_=setup(case,missing)
    out=single(pending)
    hold=next(x for x in out['findings'] if x['task_id']==tid)
    q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
    body='Recovered fixture read' if missing else 'New exact shared fixture'
    later,reads=capture(q3,[cd],{C:body},classification='OUT_OF_SCOPE')
    return q3,[first,pending,later],hold,cd,tid,body,reads


def trace(case,missing=False):
    q,waves,hold,_,tid,_,reads=fixture(case,missing)
    result=merge_context(q,waves)
    manual=merge_context(dict(q,findings=[r for r in q['findings'] if r!=hold]),waves)
    expected=routes(manual);actual=routes(result)
    recovery=result.get('resolved_pending_holds',[])
    return dict(fixture=case[0],missing_read=missing,held=hold in result['next_request']['findings'],
        permissions=actual['permissions'],dependent=actual['dependent_delivery'],
        manual_parity=actual==expected,manual_permissions=expected['permissions'],manual_dependent=expected['dependent_delivery'],
        exact_recovery=bool(recovery and recovery[0]['finding']==hold and recovery[0]['recovery_review_ids']==[waves[-1]['notes'][0]['review_id']]),
        original_hold_in_history=hold in waves[-1]['request']['findings'],original_waves=len(result['history']),
        source_reads=len(reads),execution_authorized=result['execution_authorized'])


class NeutralRecovery(unittest.TestCase):
    def test_exact_neutral_recovery_and_competent_manual_parity(self):
        for case in CASES:
            for missing in (False,True):
                with self.subTest(case=case[0],missing=missing):
                    result=trace(case,missing)
                    self.assertFalse(result['held'])
                    self.assertTrue(result['manual_parity'])
                    self.assertEqual(result['permissions'],READY)
                    self.assertNotEqual(result['dependent'],DEFERRED)
                    self.assertTrue(result['exact_recovery'])
                    self.assertTrue(result['original_hold_in_history'])
                    self.assertEqual(result['original_waves'],3)
                    self.assertFalse(result['execution_authorized'])

    def test_disputed_same_body_wrong_association_and_changed_body_remain_held(self):
        for missing in (False,True):
            q,w,hold,cd,tid,body,_=fixture(CASES[0],missing)
            later=dict(q,as_of='2027-01-04T11:10:00Z')
            extra,_=capture(later,[cd],{C:body},classification='SUPPORTS_CONTEXT')
            disputed=merge_context(later,[*w,extra])
            self.assertIn(hold,disputed['next_request']['findings'])
            self.assertEqual(routes(disputed)['permissions'],HELD)
            wrong,_=capture(q,[dict(cd,alternative='Brokerage')],{C:body},classification='OUT_OF_SCOPE')
            result=merge_context(q,[*w[:2],wrong])
            self.assertIn(hold,result['next_request']['findings'])
            if not missing:
                wrong,_=capture(q,[cd],{C:'Wrong body'},classification='OUT_OF_SCOPE')
                result=merge_context(q,[*w[:2],wrong])
                self.assertIn(hold,result['next_request']['findings'])
            manual=dict(hold,summary='Independent unresolved scope review')
            result=merge_context(dict(q,findings=[*q['findings'],manual]),w)
            self.assertIn(manual,result['next_request']['findings'])
            self.assertEqual(routes(result)['permissions'],HELD)

    def test_no_positive_required_alternative_cannot_be_covered_by_neutral_review(self):
        q,w,hold,_,_,_,_=fixture(CASES[0],True)
        result=merge_context(q,w[1:])
        self.assertIn(hold,result['next_request']['findings'])
        self.assertEqual(routes(result)['permissions'],HELD)

if __name__=='__main__':unittest.main()
