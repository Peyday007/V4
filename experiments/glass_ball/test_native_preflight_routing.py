"""Controlled transport tests, not commercial evidence."""
import copy
import unittest
from unittest.mock import patch

import investigation as inv
import market_sources
import research_preflight as pre
import runtime


class NativePreflight(unittest.TestCase):
    def setUp(self):
        self.frame={'business':'Event organizer','customer':'Ticket buyer',
                    'job':'One Saturday admission ($25 hypothesis; $100 venue hypothesis)'}
        self.ordinary={'kind':'web','phrase':'event liability insurance','to_learn':'Event organizer insurance'}
        self.state={'investigations':{'candidates':{'last_mile':{'origin':'existing_ledger'},
                                                   'event':{'origin':'existing_ledger','price_page':'https://example.org/venue'},
                                                   'other':{'price_page':'https://example.org/guide'}},
                                      'dossiers':{'event':[{'version':inv.VERSION,'economic_profile':'transaction_specific','verdict':'OPEN',
                                      'frame':self.frame,'model':{'next_searches':[self.ordinary]}}]}}}
        self.tasks=[{'model':name,'kind':'source_search','variant':'decisive','facet':'service_unit_economics',
                     'question':f'What is the matched actual price and cost for {name}?','decision_id':name+'-id'}
                    for name in ('last_mile','event')]
        self.requests={t['model']:{'model':t['model'],'facet':t['facet'],'question':t['question'],
                         'query':'direct price cost '+t['model'],'known':[['example.org','/old','']],
                         'topic_groups':[[t['model']]],'filings':[]} for t in self.tasks}

    def plan(self, **kwargs):
        with (patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':self.tasks})),
              patch.object(runtime,'decisive_source_request',side_effect=lambda s,n,c:self.requests[n])):
            return pre.prepare_plan(self.state,native_catalog=[],**kwargs)

    def test_native_selected_tasks_first_but_unframed_source_is_not_a_review_question(self):
        before=copy.deepcopy(self.state)
        old=pre.prepare_plan(self.state)
        p=self.plan()
        self.assertEqual(p['queries'][:2][0]['candidates'],['last_mile'])
        self.assertEqual(p['queries'][:2][1]['candidates'],['event'])
        self.assertIsNone(p['queries'][0]['decision_target'])
        self.assertEqual(p['queries'][1]['decision_target'],'dimension_unit_margin')
        self.assertEqual(p['candidates'][1]['frame'],self.frame)
        self.assertIn('unverified hypothesis',p['queries'][1]['to_learn'])
        self.assertTrue(set(c['name'] for c in old['candidates'])<=set(c['name'] for c in p['candidates']))
        self.assertEqual(set(p['commercial_screening']),set(self.state['investigations']['candidates']))
        self.assertEqual(p['decision_evidence_readiness'],'NOT_VERIFIED')
        self.assertEqual(self.state,before)

    def test_shared_native_search_path_collects_only_selected_bodies_and_retains_provider_failure(self):
        p=self.plan()
        self.calls=[]
        def fake_native(request,**kwargs):
            self.calls.append(request)
            return {'query':request['query'],'leads':[{'provider':'sec_full_text','url':'https://example.org/'+request['model'],
                      'title':'Controlled source fixture'}] if request['model']=='event' else [],
                    'provider_errors':[] if request['model']=='event' else [{'provider':'bing_rss','error':'controlled denied'}]}
        class Offline:
            errors=[]
            def search(self,request):raise AssertionError('native query must use native search, not generic search')
            def read(self,item,parse):return 'Controlled source body for transport, no commercial evidence. '*20
        with patch.object(runtime,'retrieve_decisive_sources',side_effect=fake_native):
            bundle=pre.collect(p,Offline(),str,max_queries=2,max_anchors=0)
        self.assertEqual({r['model'] for r in self.calls},{'last_mile','event'})
        self.assertEqual(len(self.calls),2)
        self.assertEqual(bundle['candidate_pages'],{'event':['https://example.org/event']})
        self.assertEqual(bundle['question_screen_receipts'][0]['decision_target'],'dimension_unit_margin')
        self.assertEqual(bundle['question_screen_receipts'][0]['candidate'],'event')
        self.assertEqual(bundle['retrieval_errors'][0]['task_id'],'last_mile-id')
        self.assertIsNone(bundle['decision_evidence_ready_candidate_count'])
        self.assertEqual(bundle['attempted_queries'],2)

    def test_unscoped_readable_body_preserved_but_has_no_decision_target(self):
        p=self.plan()
        class Offline:
            errors=[]
            def search(self,request):raise AssertionError('generic search not authorized in test')
            def read(self,item,parse):return 'Controlled source body, not matched buyer scope. '*20
        with patch.object(runtime,'retrieve_decisive_sources',return_value={'leads':[{'provider':'bing_rss','url':'https://example.org/transport',
                           'title':'Controlled source fixture'}],'provider_errors':[]}):
            bundle=pre.collect(p,Offline(),str,max_queries=1,max_anchors=0)
        self.assertEqual(bundle['candidate_pages'],{'last_mile':['https://example.org/transport']})
        self.assertIsNone(bundle['question_screen_receipts'][0]['decision_target'])
        self.assertEqual(bundle['decision_evidence_readiness'],'NOT_VERIFIED')

    def test_native_only_never_fills_budget_with_legacy_questions_or_anchors(self):
        before=copy.deepcopy(self.state)
        p=self.plan(native_only=True)
        self.assertEqual({c['name'] for c in p['candidates']},{'event','last_mile'})
        self.assertEqual(p['query_count'],2)
        self.assertEqual(len(p['commercial_screening']),3)
        self.assertTrue(all(c['price_page'] is None and len(c['queries'])==1 for c in p['candidates']))
        calls=[]
        def lookup(request,**kwargs):
            calls.append(request['model'])
            return {'leads':[],'provider_errors':[]}
        class Offline:
            errors=[]
            def search(self,request):raise AssertionError('legacy query escaped native-only scope')
            def read(self,item,parse):raise AssertionError('unrelated anchor escaped native-only scope')
        with patch.object(runtime,'retrieve_decisive_sources',side_effect=lookup):
            bundle=pre.collect(p,Offline(),str,max_queries=36)
        self.assertCountEqual(calls,['event','last_mile'])
        self.assertEqual(bundle['attempted_queries'],2)
        self.assertEqual(bundle['prepared_candidate_count'],0)
        self.assertEqual(self.state,before)

    def test_native_only_preserves_duplicate_candidate_selection_as_explicit_hold(self):
        # Candidate-keyed schema admits only one transport task per candidate.
        # Two selected tasks must not silently overwrite each other's receipt.
        second=dict(self.tasks[1],decision_id='event-second')
        self.tasks=[self.tasks[1],second]
        p=self.plan(native_only=True)
        self.assertEqual([c['name'] for c in p['candidates']],['event'])
        self.assertEqual(p['native_decisive_source_tasks'],[
            {'candidate':'event','task_id':'event-id','status':'SCOPED_QUESTION_TRANSPORT'}])
        self.assertEqual(p['native_candidate_slot_holds'],[
            {'candidate':'event','task_id':'event-second','status':'NATIVE_CANDIDATE_SLOT_HOLD',
             'prior_status':'SCOPED_QUESTION_TRANSPORT'}])
        class Offline:
            errors=[]
            def search(self,request):raise AssertionError('generic search forbidden')
            def read(self,item,parse):raise AssertionError('no results to read')
        with patch.object(runtime,'retrieve_decisive_sources',return_value={
                'query':self.requests['event']['query'],'leads':[],'provider_errors':[]}) as fetch:
            bundle=pre.collect(p,Offline(),str)
        self.assertEqual(fetch.call_count,1)
        self.assertEqual([r['task_id'] for r in bundle['native_source_search_receipts']],['event-id'])
        self.assertEqual(bundle['native_candidate_slot_holds'],p['native_candidate_slot_holds'])
        self.assertIsNone(bundle['decision_evidence_ready_candidate_count'])

    def test_native_only_refuses_duplicate_exact_task_identity(self):
        self.tasks=[self.tasks[1],dict(self.tasks[1])]
        with self.assertRaisesRegex(ValueError,'duplicate exact native task ID'):
            self.plan(native_only=True)

    def test_native_only_does_not_fall_back_when_no_native_task_exists(self):
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[]})):
            p=pre.prepare_plan(self.state,native_catalog=[],native_only=True)
        self.assertEqual(p['queries'],[])
        self.assertEqual(p['candidates'],[])
        self.assertEqual(len(p['commercial_screening']),3)
        with self.assertRaisesRegex(ValueError,'exact native catalog'):
            pre.prepare_plan(self.state,native_only=True)

    def test_explicit_focus_not_replaced_by_native_tasks(self):
        focus={'protocol':'gb2_codex_focus_v1','ledger_fingerprint':pre.fingerprint(self.state),'focus':{
            'event':{'question':{'kind':'web','phrase':'matching event ticket price','to_learn':'Find the exact admission price.',
                                'decision_target':'dimension_unit_margin'},'sources':[{'url':'https://example.org/ticket'}]}}}
        with patch.object(runtime,'mechanism_frontier',side_effect=AssertionError('explicit focus already selected')):
            p=pre.prepare_plan(self.state,focus=focus,native_catalog=[])
        self.assertEqual(p['focus']['names'],['event'])
        self.assertNotIn('native_decisive_source_tasks',p)


if __name__=='__main__':unittest.main()
