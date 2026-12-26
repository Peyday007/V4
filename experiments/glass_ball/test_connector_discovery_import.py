"""Synthetic metadata tests; no external search, fetch or model."""
import copy
import hashlib
import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import connector_discovery_import as cdi
import runtime


class ConnectorImportTest(unittest.TestCase):
    def setUp(self):
        self.model='last_mile_delivery_services';self.facet='service_unit_economics'
        self.question='What price does an independent courier delivery operator collect, and what are direct costs?'
        self.query='courier delivery price direct costs'
        self.url='https://example.org/courier-delivery/rates'
        self.task={'decision_id':'fixture-task','model':self.model,'facet':self.facet,'question':self.question,'kind':'source_search','variant':'decisive'}
        self.request={'model':self.model,'facet':self.facet,'question':self.question,'query':self.query,
                      'known':[],'topic_groups':[['courier','delivery']]}
        self.search_key=runtime.decisive_search_key(self.model,self.question)
        self.state={'cycles':[],'claims':{},'research_decisions':[],'public_discovery_leads':{},
                    'search_receipts':{self.search_key:{'model':self.model,'facet':self.facet,'variant':'decisive',
                      'question':self.question,'attempts':1,'decision_index':0,'query':self.query,'lead_ids':[],
                      'provider_errors':[{'provider':'bing_rss','error':'offline'}],'authority':cdi.AUTHORITY}}}
        self.catalog={'sources':[]}
        self.entry={'task_id':'fixture-task','model':self.model,'facet':self.facet,'question':self.question,
                    'native_query':self.query,'connector_command':'search','connector_query':'courier delivery price rate',
                    'connector_ref':'turn1search0','url':self.url,'title':'Courier delivery rates',
                    'title_authority':'PROVIDER_TITLE_AS_RECORDED'}

    def run_import(self,entries=None,mutate=None):
        data=json.dumps(self.state).encode();catalog=json.dumps(self.catalog).encode()
        self.envelope={'protocol':cdi.PROTOCOL,'ledger_sha256':hashlib.sha256(data).hexdigest(),
                       'catalog_sha256':hashlib.sha256(catalog).hexdigest(),'checkpoint_url':'https://github.com/Peyday007/V4/issues/2#issuecomment-123',
                       'entries':entries or [self.entry]}
        if mutate:mutate(self.envelope)
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),patch.object(runtime,'decisive_source_request',return_value=self.request):
            return cdi.import_targeted_connector_leads(data,catalog,self.envelope)

    def test_valid_source_metadata_copy_and_native_attempt_preservation(self):
        before=copy.deepcopy(self.state)
        out,receipt=self.run_import()
        self.assertEqual(self.state,before)
        self.assertEqual(out['claims'],before['claims']);self.assertEqual(out['cycles'],before['cycles'])
        self.assertEqual(len(receipt['new_lead_ids']),1)
        lead=out['public_discovery_leads'][receipt['new_lead_ids'][0]]
        self.assertEqual(lead['provider'],'public_connector')
        self.assertTrue(cdi.connector_lead_valid(out,lead,self.request['topic_groups']))
        native=out['search_receipts'][self.search_key]
        self.assertEqual(native['attempts'],1)
        self.assertEqual(native['provider_errors'],before['search_receipts'][self.search_key]['provider_errors'])
        current=out['native_source_receipt_history'][lead['connector_receipt_id']]
        self.assertEqual(current['previous_search_receipt'],before['search_receipts'][self.search_key])
        self.assertEqual((out,receipt),self.run_import()) # exact-input deterministic
        altered=copy.deepcopy(out);altered['native_source_receipt_history'][lead['connector_receipt_id']]['entries'][0]['title']='changed'
        self.assertFalse(cdi.connector_lead_valid(altered,lead,self.request['topic_groups']))

    def test_known_fragment_dedup_and_pdf_hold(self):
        self.state['claims']['old']={'url':self.url}
        known=dict(self.entry,url=self.url+'#x')
        pdf=dict(self.entry,url='https://example.org/courier-delivery/rates.pdf#page=2',connector_ref='turn1search1')
        out,r=self.run_import([known,pdf])
        self.assertEqual(r['new_lead_ids'],[])
        self.assertEqual([x['disposition'] for x in r['dispositions']],['ALREADY_KNOWN_URL','UNSUPPORTED_PDF_FORMAT_HOLD'])
        self.assertEqual(out['search_receipts'],self.state['search_receipts'])

    def test_unbound_scope_url_and_raw_inputs_refused(self):
        for change in ('task','question','private','affiliate','other_query','ledger','catalog'):
            with self.subTest(change=change):
                self.setUp()
                if change=='task':self.entry['task_id']='different-task'
                if change=='question':self.entry['question']='different question?'
                if change=='private':self.entry['url']='https://127.0.0.1/courier-delivery/rates'
                if change=='affiliate':self.entry['url']='https://example.org/courier-delivery/affiliate'
                if change=='other_query':self.entry['connector_query']='flowers and bouquets'
                mutate=(lambda e:e.update(ledger_sha256='0'*64)) if change=='ledger' else (lambda e:e.update(catalog_sha256='0'*64)) if change=='catalog' else None
                with self.assertRaises(ValueError):self.run_import(mutate=mutate)


if __name__=='__main__':
    unittest.main()
