"""Controlled exclusion-only result routing; no actual negative market evidence."""
import unittest

from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from test_execution_workbench_empty_query_progress import fixture
from test_execution_workbench_scope_exclusion_progress import Transport,A,B,C,CUTOFF,BUDGET
from test_execution_workbench_query_progress import notes
from execution_workbench_empty_search_dependency_benchmark import CASES

def setup(case,classification='OUT_OF_SCOPE',unreviewed=False,urls=(A,),budget=1):
    q,ids,opts=fixture(case)
    opts.update(BUDGET,max_urls_per_association=budget)
    first=Transport(list(urls));r=start(q,[],[],**opts,search_reader=first,source_reader=first)
    ns=notes(r,label=classification)
    out=complete(r,[] if unreviewed else ns,recheck_by=CUTOFF)
    return dict(out['next_request'],as_of='2027-01-04T10:00:00Z'),out['waves'],r,opts,ids,first

def case_trace(case):
    q,waves,r,opts,ids,first=setup(case)
    p=prepare_query_progress(q,waves,[r],**BUDGET)
    manual=Transport([C])
    ref=start(q,waves,[],**dict(opts,anchors=[a for a in opts['anchors'] if a['task_id']==ids['second_gate']],
        defer_associations=opts['defer_associations']+[dict(task_id=ids['first_gate'],alternative=None)]),
        search_reader=manual,source_reader=manual)
    class StableTransport(Transport):
        def search(self,query):
            self.urls=[A] if query['phrase']==first.searches[0] else [C]
            return super().search(query)
    auto=StableTransport([C])
    rr=start_query_progress(q,waves,[r],expected_fingerprint=p['progress_fingerprint'],**BUDGET,
                            search_reader=auto,source_reader=auto)
    out=complete(rr,notes(rr,label='OUT_OF_SCOPE' if auto.searches==first.searches else 'SUPPORTS_CONTEXT'),recheck_by=CUTOFF)
    return dict(fixture=case[0],repeat=int(auto.searches==first.searches),
        manual_trace=(auto.searches==manual.searches and auto.reads==manual.reads
                      and rr['directives']==ref['directives'] and rr['query_plan']['queries']==ref['query_plan']['queries']),
        new_decision_review=rr['collection']['review_items'][0]['task_id']==ids['second_gate'],
        original_exact_exclusion_retained=out['waves'][0]==waves[0],
        original_unknown=any(t['task_id']==ids['first_gate'] for t in out['workbench']['next_tasks']),
        source_reads=len(auto.reads),review_associations=len(rr['collection']['review_items']),
        hold_receipt=p.get('temporary_excluded_query_holds',[]),
        execution_authorized=out['execution_authorized'])

class ExcludedQueryTests(unittest.TestCase):
    def test_four_independent_mechanisms(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                x=case_trace(case)
                self.assertTrue(x['manual_trace'],x)
                self.assertEqual(x['repeat'],0)
                self.assertTrue(x['new_decision_review'])
                self.assertTrue(x['original_unknown'])
                self.assertTrue(x['original_exact_exclusion_retained'])
                self.assertEqual(len(x['hold_receipt']),1)
                self.assertFalse(x['execution_authorized'])

    def test_partial_unknown_unreviewed_and_unread_lead_never_held(self):
        for classification,unreviewed,urls in [('PARTIAL',False,(A,)),('UNKNOWN',False,(A,)),
                ('OUT_OF_SCOPE',True,(A,)),('OUT_OF_SCOPE',False,(A,B))]:
            with self.subTest(classification=classification,unreviewed=unreviewed,urls=urls):
                q,waves,r,_,ids,_=setup(CASES[0],classification,unreviewed,urls)
                p=prepare_query_progress(q,waves,[r],**BUDGET)
                self.assertFalse(p.get('temporary_excluded_query_holds'))

    def test_last_excluded_question_waits_for_new_scope_not_false_completion(self):
        q,waves,r,opts,ids,_=setup(CASES[0])
        p=prepare_query_progress(q,waves,[r],**BUDGET)
        t=Transport([C])
        rr=start_query_progress(q,waves,[r],expected_fingerprint=p['progress_fingerprint'],**BUDGET,
                                search_reader=t,source_reader=t)
        out=complete(rr,notes(rr),recheck_by=CUTOFF)
        later=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
        p2=prepare_query_progress(later,out['waves'],[r,rr],**BUDGET)
        self.assertEqual(p2['next_action'],'SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH')
        self.assertFalse(p2['round_preview']['search_phrases'])
        self.assertEqual(p2['temporary_excluded_query_holds'][0]['task_id'],ids['first_gate'])
        self.assertFalse(p2['execution_authorized'])

    def test_expiry_explicit_repeat_new_literal_and_fingerprint(self):
        q,waves,r,opts,ids,first=setup(CASES[0])
        p=prepare_query_progress(q,waves,[r],**BUDGET)
        self.assertTrue(p.get('temporary_excluded_query_holds'))
        self.assertNotEqual(p['round_preview']['search_phrases'],first.searches)
        with self.assertRaises(ValueError):
            start_query_progress(q,waves,[r],expected_fingerprint='0'*64,**BUDGET,search_reader=Transport([C]))
        # Explicit ordinary query can refresh the same literal, or use a new
        # supplied literal. No permanent association deferral is created.
        for changed in [False,True]:
            a=[dict(x,intent='Resolve original scope') if changed else x for x in opts['anchors'] if x['task_id']==ids['first_gate']]
            t=Transport([C]);other=start(q,waves,[],**dict(opts,anchors=a),search_reader=t,source_reader=t)
            self.assertEqual(t.searches!=first.searches,changed)
            self.assertEqual(other['collection']['review_items'][0]['task_id'],ids['first_gate'])
        future=dict(q,as_of='2027-01-04T13:00:00Z')
        p2=prepare_query_progress(future,waves,[r],**BUDGET)
        self.assertFalse(p2.get('temporary_excluded_query_holds'))

if __name__=='__main__':
    unittest.main()
