"""Controlled empty search suppression; no negative evidence or implicit retry authority."""
import unittest
from execution_workbench import build
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from execution_workbench_empty_search_dependency_benchmark import CASES
from test_execution_workbench_query_progress import notes

BUDGET=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)

class Reader:
    def __init__(self,outcome): self.outcome=outcome; self.searches=[]; self.reads=[]
    def search(self,request):
        self.searches.append(request['phrase'])
        if self.outcome=='error': raise ValueError('controlled transport failure')
        if self.outcome=='invalid': return [None]
        if self.outcome=='overflow': return [None]*65
        if self.outcome=='empty': return []
        return [dict(kind='web',url='https://fixture.example/primary')]
    def read(self,item,parse): self.reads.append(item['url']);return 'Controlled exact original body.'

def fixture(case,anchored=True):
    name,buyer,offer,gate,dependent,_=case
    q=dict(origin='FIXTURE',scope=dict(plan_id=name,business=name,buyer=buyer,offer=offer,
        geography='Fixture',channel='Fixture',fulfillment='Fixture',payment='Fixture',objective='Controlled scoped terms'),
        as_of='2027-01-04T09:00:00Z',findings=[],focus={},supplemental=[
            dict(key='first_gate',lever=gate,priority='BLOCKING',depends_on=[],question='Find exact primary terms',
                alternatives=[],decision='Retain unknown',evidence_needed='Resolve original scope'),
            dict(key='second_gate',lever=dependent,priority='MATERIAL',depends_on=[],question='Find distinct primary terms',
                alternatives=[],decision='Retain unknown',evidence_needed='Resolve distinct scope')])
    w=build(q); ids={x['key']:x['task_id'] for x in w['next_tasks'] if x.get('key') in ('first_gate','second_gate')}
    skip=[dict(task_id=x['task_id'],alternative=a) for x in w['next_tasks'] if x['task_id'] not in ids.values() for a in x['alternatives'] or [None]]
    anchors=[dict(task_id=ids[key],alternative=None,scope_anchor=buyer,alternative_anchor=None,
                  intent=('Find exact primary terms' if key=='first_gate' else 'Find distinct primary terms')) for key in ids] if anchored else []
    opts=dict(BUDGET,anchors=anchors,defer_associations=skip,query_policy='BOUNDED_PRIORITY_TASK_COVERAGE',lead_policy='BOUNDED_PRIORITY_COVERAGE')
    return q,ids,opts

def first(case,outcome='empty',anchored=True):
    q,ids,opts=fixture(case,anchored);t=Reader(outcome)
    r=start(q,[],[],**opts,search_reader=t)
    assert r['collection'] is None and len(t.searches)==1 and not t.reads
    assert [a['task_id'] for p in r['query_plan']['queries'] for a in p['associations']]==[ids['first_gate']]
    return dict(q,as_of='2027-01-04T10:00:00Z'),ids,opts,r,t

def run_case(case):
    q,ids,opts,r,t=first(case)
    p=prepare_query_progress(q,[],[r],**BUDGET)
    # Competent indexed manual comparator: do not retry successful empty same
    # literal query automatically; prioritize never-searched association.
    manual=Reader('hit');refopts=dict(opts,anchors=[a for a in opts['anchors'] if a['task_id']==ids['second_gate']],
        defer_associations=opts['defer_associations']+[dict(task_id=ids['first_gate'],alternative=None)])
    ref=start(q,[],[],**refopts,search_reader=manual,source_reader=manual)
    assert p['next_action']=='IMPORT_EXACT_SEARCH_RESULT' and p['next_round_options'] is None
    assert p['round_preview']['search_phrases']==manual.searches
    held=p['temporary_empty_query_holds']; assert [(x['task_id'],x['alternative']) for x in held]==[(ids['first_gate'],None)]
    attempt=held[0]['attempts'][0]; assert attempt['origin_round_fingerprint']==r['round_fingerprint']
    assert attempt['search_fingerprint']==r['search_result']['search_fingerprint']
    assert attempt['query_id']==r['query_plan']['queries'][0]['query_id']
    w=Reader('hit');new=start_query_progress(q,[],[r],expected_fingerprint=p['progress_fingerprint'],search_reader=w,source_reader=w,**BUDGET)
    assert w.searches==manual.searches and w.reads==manual.reads
    assert new['query_plan']['queries']==ref['query_plan']['queries'] and new['directives']==ref['directives']
    assert len(new['collection']['review_items'])==1 and new['collection']['review_items'][0]['task_id']==ids['second_gate']
    assert any(x.get('task_id')==ids['first_gate'] and x.get('reason')=='EXACT_EMPTY_QUERY_NEEDS_EXPLICIT_REFRESH_OR_NEW_EVIDENCE' for x in new['unresolved'])
    assert not any(x.get('task_id')==ids['first_gate'] and x.get('reason')=='EXPLICIT_RESEARCH_DEFERRAL_RETAINED' for x in new['unresolved'])
    out=complete(new,notes(new),recheck_by='2027-01-04T12:00:00Z');q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
    p3=prepare_query_progress(q3,out['waves'],[r,new],**BUDGET)
    assert p3['next_action']=='SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH' and not p3['round_preview']['search_phrases']
    assert len(p3['round_preview']['task_worksheet'])==21
    gate=next(x for x in p3['round_preview']['task_worksheet'] if x['task_id']==ids['first_gate'])
    assert gate['route']=='RETRIEVE_PRIMARY_CONTEXT' and not gate['source_context_ids']
    assert not p3['execution_authorized'] and not out['execution_authorized']
    for changed in (False,True):
        # Ordinary explicit request can refresh the identical phrase or choose
        # a changed literal anchor. Holds are never global or permanent.
        a=[dict(x,intent='Resolve original scope') if changed else x for x in opts['anchors'] if x['task_id']==ids['first_gate']]
        retry=Reader('hit');refresh=start(q3,out['waves'],[],**dict(opts,anchors=a),search_reader=retry,source_reader=retry)
        assert len(retry.searches)==1
        assert (retry.searches!=t.searches)==changed
        assert refresh['collection']['review_items'][0]['task_id']==ids['first_gate']
    return dict(fixture=case[0],parent_repeated_query=t.searches[0],new_query=w.searches[0],
        initial_empty_searches=1,automatic_repeat_empty_searches=0,automatic_unsearched_queries=1,
        source_reads=len(w.reads),review_associations=len(new['collection']['review_items']),unknown_retained=True,
        exact_manual_trace=True,explicit_refresh_and_changed_anchor_available=True)

class EmptyQueryProgressTests(unittest.TestCase):
    def test_four_distinct_mechanisms(self):
        for case in CASES:
            with self.subTest(case=case[0]): self.assertTrue(run_case(case)['exact_manual_trace'])
    def test_error_invalid_and_overflow_are_not_successful_empty(self):
        for outcome in ('error','invalid','overflow'):
            with self.subTest(outcome=outcome):
                q,ids,opts,r,t=first(CASES[0],outcome)
                p=prepare_query_progress(q,[],[r],**BUDGET)
                self.assertEqual(p['round_preview']['search_phrases'],t.searches)
                self.assertFalse(p.get('temporary_empty_query_holds'))
    def test_unanchored_exact_query_also_held(self):
        q,ids,opts,r,t=first(CASES[0],anchored=False)
        p=prepare_query_progress(q,[],[r],**BUDGET)
        self.assertNotEqual(p['round_preview']['search_phrases'],t.searches)
        self.assertEqual(p['temporary_empty_query_holds'][0]['task_id'],ids['first_gate'])
    def test_mixed_failure_prevents_clean_empty_hold_but_exhausts_no_lead_retry_budget(self):
        q,ids,opts,r,t=first(CASES[0]);e=Reader('error')
        r2=start(q,[],[],**opts,search_reader=e)
        for rounds in ([r,r2],[r2,r]):
            p=prepare_query_progress(q,[],rounds,**BUDGET)
            self.assertNotEqual(p['round_preview']['search_phrases'],t.searches)
            self.assertFalse(p.get('temporary_empty_query_holds'))
            self.assertEqual(p['temporary_failed_search_query_holds'][0]['task_id'],ids['first_gate'])
    def test_new_prerequisite_unlocked_association_can_use_same_literal_phrase(self):
        q,_,_=fixture(CASES[0],anchored=False)
        base=q['supplemental'][0]['lever'];q['supplemental'][1].update(lever=base,depends_on=['bridge'])
        q['supplemental'].insert(1,dict(key='bridge',lever='buyer',priority='MATERIAL',depends_on=[],
            question='Verify independent bridge terms',alternatives=[],decision='Retain bridge unknown',evidence_needed='Bridge evidence'))
        w=build(q);ids={x['key']:x['task_id'] for x in w['tasks'] if x.get('key')}
        skip=[dict(task_id=x['task_id'],alternative=a) for x in w['next_tasks'] if x['task_id'] not in ids.values() for a in x['alternatives'] or [None]]
        opts=dict(BUDGET,anchors=[],defer_associations=skip,query_policy='BOUNDED_PRIORITY_TASK_COVERAGE',lead_policy='BOUNDED_PRIORITY_COVERAGE')
        r=start(q,[],[],**opts,search_reader=Reader('empty'))
        q2=dict(q,as_of='2027-01-04T10:00:00Z');p=prepare_query_progress(q2,[],[r],**BUDGET);t=Reader('hit')
        rr=start_query_progress(q2,[],[r],expected_fingerprint=p['progress_fingerprint'],search_reader=t,source_reader=t,**BUDGET)
        self.assertEqual([i['task_id'] for i in rr['collection']['review_items']],[ids['bridge']])
        out=complete(rr,notes(rr),recheck_by='2027-01-04T12:00:00Z');q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
        m=prepare_query_progress(q3,out['waves'],[r,rr],**BUDGET);t3=Reader('hit')
        self.assertEqual(m['round_preview']['search_phrases'],[r['query_plan']['queries'][0]['phrase']])
        self.assertEqual([x['task_id'] for x in m['temporary_empty_query_holds']],[ids['first_gate']])
        with self.assertRaises(ValueError):
            start_query_progress(q3,out['waves'],[r,rr],expected_fingerprint='0'*64,search_reader=t3,source_reader=t3,**BUDGET)
        self.assertFalse(t3.searches)
        third=start_query_progress(q3,out['waves'],[r,rr],expected_fingerprint=m['progress_fingerprint'],search_reader=t3,source_reader=t3,**BUDGET)
        self.assertEqual([x['task_id'] for x in third['query_plan']['queries'][0]['associations']],[ids['second_gate']])
        self.assertEqual(t3.reads,[])
        self.assertEqual([x['task_id'] for x in third['collection']['review_items']],[ids['second_gate']])
