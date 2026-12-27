"""Controlled single-wave intake parity; never commercial or execution proof."""
import unittest

from execution_workbench import build
from execution_workbench_sources import collect
from execution_workbench_retention import merge_context
from test_execution_workbench import request
from test_execution_workbench_sources import Reader, A, B
from test_execution_workbench_ingest import ingest
from test_execution_workbench_query_progress import notes
from execution_workbench_empty_search_dependency_benchmark import CASES

C,D='https://fixture.example/new-association','https://fixture.example/independent'
CUTOFF='2027-01-04T12:00:00Z'
READY='INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW'
HELD='RESOLVE_CONFLICT'
DEFERRED='DEFER_PREREQUISITES'

def routes(out):
    return {t.get('key', t['lever']):t['route'] for t in out['workbench']['tasks']}

def capture(q,ds,bodies,select=lambda i:True,classification='SUPPORTS_CONTEXT'):
    reader=Reader(bodies)
    c=collect(q,ds,reader=reader)
    return dict(request=q,directives=ds,collection=c,
                notes=notes(dict(collection=c),select,classification),
                expected_fingerprint=c['collection_fingerprint'],recheck_by=CUTOFF),reader.reads

def single(w):
    return ingest(w['request'],w['directives'],w['collection'],w['notes'],w['recheck_by'])

def setup(case,missing=False,semantic=None):
    name,buyer,offer,_,_,_=case
    q=request(name,buyer,offer)
    q['as_of']='2027-01-04T09:00:00Z'
    q['focus']['permissions']=dict(question='Compare independently scoped operator conditions',
        alternatives=['Owned','Brokerage'],decision='Choose a permitted delivery route or hold')
    q['supplemental']=[dict(key='dependent_delivery',lever='fulfillment',priority='MATERIAL',
        depends_on=['permissions'],question='What is the next exact delivery requirement?',
        alternatives=[],decision='Keep unresolved',evidence_needed='Scoped delivery terms')]
    tasks={t['lever']:t['task_id'] for t in build(q)['next_tasks']}
    tid=tasks['permissions']; bid=tasks['buyer']
    first,reads=capture(q,[dict(task_id=tid,alternative='Owned',urls=[A]),
        dict(task_id=tid,alternative='Brokerage',urls=[B])],{A:'Original owned fixture',B:'Original brokerage fixture'})
    ready=single(first)
    assert routes(ready)['permissions']==READY
    q2=dict(ready['next_request'],as_of='2027-01-04T10:00:00Z')
    cd=dict(task_id=tid,alternative='Owned',urls=[C])
    buyer_url=D if missing else C
    pending,read2=capture(q2,[cd,dict(task_id=bid,alternative=None,urls=[buyer_url])],
        {C:None if missing else 'New exact shared fixture',D:'Independent buyer fixture'},
        lambda i:i['task_id']==bid or semantic is not None)
    if semantic:
        for n in pending['notes']:
            if n['review_id'] in {i['review_id'] for i in pending['collection']['review_items'] if i['task_id']==tid}:
                n['classification']=semantic
    return first,pending,cd,tid,read2

def case_trace(case,missing=False):
    first,pending,cd,tid,reads=setup(case,missing)
    actual=single(pending)
    baseline=merge_context(pending['request'],[first,pending])
    actual_routes, ref_routes=routes(actual),routes(baseline)
    row=next(x for x in actual['unresolved'] if x['task_id']==tid)
    return dict(fixture=case[0],missing_read=missing,
        parent_expected_bad_route=READY,permissions=actual_routes['permissions'],
        dependent=actual_routes['dependent_delivery'],buyer=actual_routes['buyer'],
        reference_permissions=ref_routes['permissions'],reference_dependent=ref_routes['dependent_delivery'],
        route_parity=all(actual_routes[k]==ref_routes[k] for k in ['permissions','dependent_delivery','buyer']),
        pending_exact_associations=len(row['pending']),source_reads=len(reads),
        original_findings_retained=actual['next_request']['findings'][:len(pending['request']['findings'])]==pending['request']['findings'],
        execution_authorized=actual['execution_authorized'])

class SingleWavePendingTests(unittest.TestCase):
    def test_four_mechanisms_hold_only_affected_ready_context(self):
        for case in CASES:
            for missing in [False,True]:
                with self.subTest(case=case[0],missing=missing):
                    r=case_trace(case,missing)
                    self.assertTrue(r['route_parity'],r)
                    self.assertEqual(r['permissions'],HELD)
                    self.assertEqual(r['dependent'],DEFERRED)
                    self.assertEqual(r['buyer'],READY)
                    self.assertEqual(r['pending_exact_associations'],1)
                    self.assertEqual(r['source_reads'],2 if missing else 1)
                    self.assertTrue(r['original_findings_retained'])
                    self.assertFalse(r['execution_authorized'])

    def test_exact_retained_recovery_retires_mechanical_only_hold(self):
        for missing in [False,True]:
            with self.subTest(missing=missing):
                first,pending,cd,tid,_=setup(CASES[0],missing)
                out=single(pending)
                hold=next(x for x in out['findings'] if x['task_id']==tid)
                self.assertEqual(hold['status'],'UNRESOLVED')
                q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
                later,_=capture(q3,[cd],{C:'Recovered fixture read' if missing else 'New exact shared fixture'})
                for waves in ([first,pending,later],[later,pending,first]):
                    result=merge_context(q3,waves)
                    self.assertEqual(routes(result)['permissions'],READY)
                    self.assertNotEqual(routes(result)['dependent_delivery'],DEFERRED)
                    self.assertNotIn(hold,result['next_request']['findings'])
                    self.assertIn(hold,later['request']['findings'])
                    self.assertEqual(result['resolved_pending_holds'][0]['finding'],hold)
                    self.assertFalse(result['execution_authorized'])
                no_original=merge_context(q3,[first,later])
                self.assertIn(hold,no_original['next_request']['findings'])
                self.assertEqual(routes(no_original)['permissions'],HELD)
                manual=dict(hold,summary='Unresolved independent scope review')
                manual_q=dict(q3,findings=[*q3['findings'],manual])
                result=merge_context(manual_q,[first,pending,later])
                self.assertIn(manual,result['next_request']['findings'])
                self.assertEqual(routes(result)['permissions'],HELD)
                if not missing:
                    different,_=capture(q3,[cd],{C:'Different body, not original review'})
                    result=merge_context(q3,[first,pending,different])
                    self.assertIn(hold,result['next_request']['findings'])
                    self.assertEqual(routes(result)['permissions'],HELD)

    def test_distinct_failed_originals_cannot_collide_or_cross_recover(self):
        first,pending,cd,tid,_=setup(CASES[0],missing=True)
        other,_=capture(pending['request'],[dict(cd,urls=[D])],{D:None})
        outcomes=[single(pending),single(other)]
        holds=[next(x for x in o['findings'] if x['task_id']==tid) for o in outcomes]
        self.assertNotEqual(holds[0],holds[1])
        q3=dict(outcomes[0]['next_request'],as_of='2027-01-04T11:00:00Z',
            findings=[*outcomes[0]['next_request']['findings'],holds[1]])
        one,_=capture(q3,[cd],{C:'Recovered fixture read'})
        result=merge_context(q3,[first,pending,other,one])
        self.assertIn(holds[1],result['next_request']['findings'])
        self.assertEqual(routes(result)['permissions'],HELD)
        both,_=capture(q3,[dict(cd,urls=[C,D])],{C:'Recovered fixture read',D:'Other recovered fixture'})
        result=merge_context(q3,[first,pending,other,both])
        self.assertEqual(routes(result)['permissions'],READY)
        self.assertCountEqual([r['finding'] for r in result['resolved_pending_holds']],holds)

    def test_wrong_alternative_and_forged_hold_not_recovered(self):
        first,pending,cd,tid,_=setup(CASES[0])
        out=single(pending)
        hold=next(x for x in out['findings'] if x['task_id']==tid)
        q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
        wrong,_=capture(q3,[dict(cd,alternative='Brokerage')],{C:'New exact shared fixture'})
        result=merge_context(q3,[first,pending,wrong])
        self.assertIn(hold,result['next_request']['findings'])
        forged=dict(hold,source_ids=['f'*64])
        badq=dict(q3,findings=[forged if f==hold else f for f in q3['findings']])
        good,_=capture(badq,[cd],{C:'New exact shared fixture'})
        result=merge_context(badq,[first,pending,good])
        self.assertIn(forged,result['next_request']['findings'])
        self.assertNotIn('resolved_pending_holds',result)

    def test_missing_read_requires_later_original_capture_not_stale_cache(self):
        from execution_workbench_cache import collect_reusing
        from test_execution_workbench_cache import later_wave
        first,pending,cd,tid,_=setup(CASES[0],missing=True)
        out=single(pending)
        hold=next(x for x in out['findings'] if x['task_id']==tid)
        q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
        bid=next(t['task_id'] for t in build(first['request'])['tasks'] if t['lever']=='buyer')
        bd=dict(task_id=bid,alternative=None,urls=[C])
        older,_=capture(first['request'],[bd],{C:'Controlled cached body'})
        reader=Reader({})
        stale=collect_reusing(q3,[cd],[first,older],reader=reader)
        self.assertEqual(reader.reads,[])
        stale_wave=later_wave(q3,[cd],stale,cutoff=CUTOFF)
        result=merge_context(q3,[first,older,pending,stale_wave])
        self.assertIn(hold,result['next_request']['findings'])
        self.assertEqual(routes(result)['permissions'],HELD)
        fresh,_=capture(q3,[bd],{C:'Controlled cached body'})
        q4=dict(q3,as_of='2027-01-04T11:30:00Z')
        reader=Reader({})
        newer=collect_reusing(q4,[cd],[first,older,pending,fresh],reader=reader)
        self.assertEqual(reader.reads,[])
        newer_wave=later_wave(q4,[cd],newer,cutoff=CUTOFF)
        result=merge_context(q4,[first,older,pending,fresh,newer_wave])
        self.assertEqual(routes(result)['permissions'],READY)
        self.assertNotIn(hold,result['next_request']['findings'])

    def test_semantic_partial_and_contradiction_stay_held(self):
        for label in ['PARTIAL','UNKNOWN','CONTRADICTS']:
            with self.subTest(label=label):
                first,pending,cd,tid,_=setup(CASES[0],semantic=label)
                out=single(pending)
                self.assertEqual(routes(out)['permissions'],HELD)
                q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
                later,_=capture(q3,[cd],{C:'New exact shared fixture'})
                result=merge_context(q3,[first,pending,later])
                self.assertEqual(routes(result)['permissions'],HELD)
                self.assertNotIn('resolved_pending_holds',result)

if __name__=='__main__':
    unittest.main()
