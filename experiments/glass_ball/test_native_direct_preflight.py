"""Synthetic metadata fixtures; never retrieved sources or real findings."""
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

import native_direct_preflight as ndp
import runtime


class NativeDirectPreflightTest(unittest.TestCase):
    def setUp(self):
        self.name='last_mile_delivery_services'
        self.facet='service_unit_economics'
        self.question='What price does an independent last mile courier delivery operator collect, and what direct costs apply to that same specific service, payer and unit?'
        self.phrase='direct cost price last mile courier delivery operator per service'
        self.url='https://example.org/delivery-tariff'
        self.key=hashlib.sha256(json.dumps(runtime.source_identity(self.url)).encode()).hexdigest()
        self.task={'model':self.name,'facet':self.facet,'question':self.question,'kind':'direct_deep','root':self.url,'decision_id':'fixture-task'}
        self.request={'model':self.name,'facet':self.facet,'question':self.question,'query':self.phrase}
        self.catalog=[{'business_model':self.name,'mechanism':self.facet,'url':'https://example.net/retained','question':self.question}]
        self.receipt_key=runtime.decisive_search_key(self.name,self.question)
        self.state={'cycles':[],'investigations':{'candidates':{self.name:{'origin':'existing_ledger'}},'dossiers':{}},
                    'public_discovery_leads':{self.key:{'row':{'url':self.url,'business_model':self.name,'mechanism':self.facet,'question':self.question},
                        'query':self.phrase,'title':'Courier delivery tariff','provider':'bing_rss','authority':'UNVERIFIED_DISCOVERY_METADATA_ONLY'}},
                    'search_receipts':{self.receipt_key:{'model':self.name,'facet':self.facet,'question':self.question,'query':self.phrase,
                        'variant':'decisive','lead_ids':[self.key],'authority':'UNVERIFIED_DISCOVERY_METADATA_ONLY'}}}

    def run_task(self):
        with patch.object(runtime,'decisive_source_request',return_value=self.request):
            return ndp.retained_direct_task(self.state,self.task,self.catalog)

    def test_exact_retained_lead_unscoped_no_search(self):
        before=copy.deepcopy(self.state)
        result=self.run_task()
        self.assertEqual(result['scope_status'],'UNSCOPED_SOURCE_TRANSPORT_ONLY')
        self.assertEqual(result['direct_source']['url'],self.url)
        self.assertEqual(result['query']['phrase'],self.phrase)
        self.assertIs(result['search_required'],False)
        self.assertIsNone(result['query']['decision_target'])
        self.assertIsNone(result['frame'])
        self.assertNotIn('text',result['direct_source'])
        self.assertEqual(before,self.state)

    def test_existing_compatible_frame_is_hypothesis_only(self):
        frame={'customer':'Fixture buyer','job':'Fixture job','business':'Fixture business'}
        self.state['investigations']['dossiers'][self.name]=[{'economic_profile':'transaction_specific','frame':frame}]
        result=self.run_task()
        self.assertEqual(result['frame'],frame)
        self.assertEqual(result['scope_status'],'EXACT_RETAINED_FRAME_HYPOTHESIS')
        self.assertIn('unverified hypothesis',result['query']['to_learn'])
        self.assertEqual(result['query']['decision_target'],'dimension_unit_margin')

    def test_explicit_checkpoint_constraint_hint_is_not_provider_fact_or_margin(self):
        lead=self.state['public_discovery_leads'][self.key]
        title='Exact retained scope only; permit/fee/lead-time constraints'
        lead.update(provider='public_connector',title_authority='CHECKPOINT_DESCRIPTION_NOT_PROVIDER_TITLE',
                    connector_receipt_id='fixture-connector',title=title)
        self.state['search_receipts'][self.receipt_key]['connector_receipt_ids']=['fixture-connector']
        frame={'customer':'Fixture buyer','job':'Fixture job','business':'Fixture business'}
        self.state['investigations']['dossiers'][self.name]=[{'economic_profile':'transaction_specific','frame':frame}]
        row=dict(lead['row'],metadata_eligible=True,public_discovery=True)
        with patch.object(runtime,'decisive_source_request',return_value=self.request),patch.object(runtime,'catalog_with_discovered',return_value=[row]):
            old=ndp.retained_direct_task(self.state,self.task,self.catalog)
            narrow=ndp.retained_direct_task(self.state,self.task,self.catalog,constraint_context=True)
            self.assertEqual(old['query']['decision_target'],'dimension_unit_margin')
            self.assertEqual(narrow['scope_status'],ndp.CONSTRAINT_SCOPE)
            self.assertEqual(narrow['query']['decision_target'],'dimension_legality')
            self.assertEqual(narrow['request'],old['request'])
            self.assertEqual(narrow['frame'],old['frame'])
            self.assertEqual(narrow['task_id'],old['task_id'])
            self.assertEqual(narrow['lead_id'],old['lead_id'])
            self.assertIn('Do not infer actual authorization',narrow['query']['to_learn'])
            for authority in ('PROVIDER_TITLE_AS_RECORDED',None):
                lead['title_authority']=authority
                self.assertEqual(ndp.retained_direct_task(self.state,self.task,self.catalog,constraint_context=True)['query']['decision_target'],'dimension_unit_margin')
            lead['title_authority']='CHECKPOINT_DESCRIPTION_NOT_PROVIDER_TITLE'
            lead['title']='Permit authority and actual ticket prices'
            self.assertEqual(ndp.retained_direct_task(self.state,self.task,self.catalog,constraint_context=True)['query']['decision_target'],'dimension_unit_margin')

    def test_wrong_receipt_scope_and_source_rejected(self):
        for change in ('root','question','kind','receipt','provider','query','policy','title'):
            with self.subTest(change=change):
                self.setUp()
                if change=='root': self.task['root']='https://example.org/elsewhere'
                if change=='question': self.task['question']='What unrelated cost is relevant to this service?'
                if change=='kind': self.task['kind']='linked_deep'
                if change=='receipt': self.state['search_receipts'][self.receipt_key]['lead_ids']=[]
                if change=='provider': self.state['public_discovery_leads'][self.key]['provider']='unknown'
                if change=='query': self.state['public_discovery_leads'][self.key]['query']='different query'
                if change=='policy': self.state['public_discovery_leads'][self.key]['authority']='QUALIFIED'
                if change=='title':
                    self.state['public_discovery_leads'][self.key]['title']='Unrelated flowers'
                    self.state['public_discovery_leads'][self.key]['row']['url']='https://example.org/flowers'
                self.assertIsNone(self.run_task())


if __name__=='__main__':
    unittest.main()
