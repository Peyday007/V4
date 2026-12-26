"""Synthetic source bodies only; exercise exact native frame transport, not proof."""
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

import investigation as inv
import native_frame_context as nfc
import native_source_resume as resume
import research_preflight as pre
import runtime


class FrameContextTest(unittest.TestCase):
    def setUp(self):
        self.name='last_mile_delivery_services'
        self.state={'cycles':[],'claims':{},'research_decisions':[],
                    'investigations':{'candidates':{self.name:{'origin':'existing_ledger'}},'dossiers':{},'decisions':[]}}
        self.catalog=[]
        self.task={'model':self.name,'kind':'source_search','variant':'decisive','facet':'service_unit_economics',
                   'question':'What price does an independent courier delivery operator collect for one service?','decision_id':'fixture-selected'}
        self.request={'model':self.name,'facet':self.task['facet'],'question':self.task['question'],
                      'query':'direct price cost courier delivery','known':[], 'topic_groups':[['courier','delivery']],'filings':[]}
        self.lead={'url':'https://example.org/courier-delivery-price','title':'Courier delivery price','provider':'bing_rss'}
        self.body='SYNTHETIC-ONLY hypothesis input for an independent courier delivery operator. Buyer and unit remain unknown. '*80
        with (patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),
              patch.object(runtime,'decisive_source_request',return_value=self.request),
              patch.object(runtime,'retrieve_decisive_sources',return_value={'query':self.request['query'],'leads':[self.lead],'provider_errors':[]})):
            plan=pre.prepare_plan(self.state,native_catalog=self.catalog)
            class Offline:
                errors=[]
                def search(_,request):raise AssertionError('native search already selected')
                def read(_,item,parse):return self.body
            self.bundle=pre.collect(plan,Offline(),str,max_queries=1,max_anchors=0)
            self.resumed=resume.resume(self.state,self.bundle,self.catalog)

    def context(self):
        with (patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),
              patch.object(runtime,'decisive_source_request',return_value=self.request)):
            return nfc.contexts(self.state,self.bundle,self.catalog,self.resumed)

    def test_exact_selected_cached_body_passed_to_existing_frame_not_admitted(self):
        before=copy.deepcopy((self.state,self.bundle,self.resumed));packet=self.context()[self.name]
        self.assertEqual(packet['authority'],nfc.AUTHORITY)
        self.assertEqual(len(packet['sources']),1)
        body=packet['sources'][0]
        self.assertEqual(body['body_sha256'],hashlib.sha256(self.body.encode()).hexdigest())
        self.assertLessEqual(len(body['untrusted_excerpt']),nfc.EXCERPT_LIMIT)
        self.assertIn('SYNTHETIC-ONLY',body['untrusted_excerpt'])
        self.assertEqual((self.state,self.bundle,self.resumed),before)
        seen=[]
        class Offline:
            def search(self,request):raise AssertionError('no actual research in framing test')
        def ask(step,instruction,data,max_tokens):
            self.assertEqual(step,'frame');self.assertIn('framing context only',instruction)
            self.assertEqual(data['native_unframed_source_context'],packet);seen.append(step)
            return {'business':'Synthetic hypothesis','customer':'Unverified buyer hypothesis','job':'Hypothetical unit','searches':[]}
        d=inv.investigate({'name':self.name,'origin':'existing_ledger'},[],ask,Offline(),str,time_left=lambda:0,max_rounds=0,native_frame_context=packet)
        self.assertEqual(seen,['frame']);self.assertEqual(d['findings'],[])
        self.assertEqual(d['work_receipt']['native_framing_context'],{'source_count':1,'authority':nfc.AUTHORITY})
        self.assertNotIn('SYNTHETIC-ONLY',json.dumps(d));self.assertEqual(d['verdict'],'OPEN')

    def test_unbound_and_corrupted_associations_fail_closed(self):
        for what in ('candidate','task','request','body','screen','receipt','prior','wrong_state','wrong_catalog'):
            with self.subTest(what=what):
                self.setUp()
                if what=='candidate': self.bundle['candidate_pages'][self.name]=['https://example.org/other']
                elif what=='task':self.bundle['candidates'][0]['native_decisive_task']['task_id']='unselected'
                elif what=='request':self.bundle['candidates'][0]['native_decisive_task']['request']['question']='different'
                elif what=='body':self.bundle['pages'][0]['text']+='corrupt'
                elif what=='screen':self.bundle['question_screen_receipts'][0]['own_question']=False
                elif what=='receipt':self.resumed.pop('native_source_receipt_history')
                elif what=='prior':self.state['investigations']['dossiers'][self.name]=[{'frame':{'customer':'old','job':'old','business':'old'}}];self.bundle['ledger_fingerprint']=pre.fingerprint(self.state)
                elif what=='wrong_state':self.bundle['ledger_fingerprint']='bad'
                else:self.bundle['native_catalog_fingerprint']='bad'
                self.assertEqual(self.context(),{})

    def test_unrelated_body_with_matching_candidate_pages_not_in_native_leads(self):
        original=self.context()
        unrelated='https://example.org/other'
        page=copy.deepcopy(self.bundle['pages'][0]);page['url']=unrelated
        page['text']='Unrelated hostile source context';page['text_sha256']=hashlib.sha256(page['text'].encode()).hexdigest()
        self.bundle['pages'].append(page);self.bundle['candidate_pages'][self.name].append(unrelated)
        row=copy.deepcopy(self.bundle['question_screen_receipts'][0]);row.update(url=unrelated,text_sha256=page['text_sha256']);self.bundle['question_screen_receipts'].append(row)
        self.assertEqual(self.context(),original)

    def test_exact_retained_direct_lead_uses_same_private_body_binding(self):
        # Derive a retained lead through the existing resume helper, then
        # present the next native selected direct task on that new copy.
        old=self.task
        self.state=self.resumed
        self.task={**old,'kind':'direct_deep','root':self.lead['url'],'decision_id':'fixture-direct-selected'}
        eligible=[{'url':self.lead['url'],'business_model':self.name,'mechanism':self.task['facet'],
                   'question':self.task['question'],'public_discovery':True,'metadata_eligible':True}]
        with (patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),
              patch.object(runtime,'decisive_source_request',return_value=self.request),
              patch.object(runtime,'catalog_with_discovered',return_value=eligible),
              patch.object(runtime,'retrieve_decisive_sources',side_effect=AssertionError('retained direct lead must not search'))):
            plan=pre.prepare_plan(self.state,native_catalog=self.catalog)
            class Offline:
                errors=[]
                def search(_,request):raise AssertionError('direct lead must not general search')
                def read(_,item,parse):return self.body
            self.bundle=pre.collect(plan,Offline(),str,max_queries=1,max_anchors=0)
            out=nfc.contexts(self.state,self.bundle,self.catalog,self.state)
            self.assertEqual(out[self.name]['sources'][0]['url'],self.lead['url'])
            self.assertEqual(out[self.name]['task_id'],self.task['decision_id'])
            self.bundle['native_direct_source_receipts'][0]['lead_id']='wrong'
            self.assertEqual(nfc.contexts(self.state,self.bundle,self.catalog,self.state),{})

    def test_missing_body_no_context_or_extra_work(self):
        self.bundle['pages']=[];self.bundle['candidate_pages']={}
        with patch.object(runtime,'mechanism_frontier',side_effect=AssertionError('no body; no rederivation needed')):
            self.assertEqual(nfc.contexts(self.state,self.bundle,self.catalog,self.resumed),{})


if __name__=='__main__':unittest.main()
