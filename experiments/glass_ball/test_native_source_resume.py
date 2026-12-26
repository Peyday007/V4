"""Controlled metadata-only source transport; no network or commercial claims."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import gpu_session
import research_preflight as pre
import runtime
import native_source_resume as resume

class Resume(unittest.TestCase):
    def setUp(self):
        self.state={'cycles':[],'claims':{},'research_decisions':[],
                    'investigations':{'candidates':{},'dossiers':{},'decisions':[]}}
        self.catalog=[]
        self.task={'model':'last_mile_delivery_services','kind':'source_search','variant':'decisive',
                   'decision_id':'selected','question':'Exact independent courier question','facet':'service_unit_economics'}
        self.request={'model':self.task['model'],'facet':self.task['facet'],'question':self.task['question'],
                      'query':'direct price cost courier delivery','known':[],
                      'topic_groups':[['courier','delivery']],'filings':[]}
        self.lead={'url':'https://example.org/courier-delivery','title':'Courier delivery price','provider':'bing_rss'}
        self.receipt={'task_id':'selected','candidate':self.task['model'],'query':self.request['query'],
                      'request_fingerprint':pre.fingerprint(self.request),'lead_count':1,'leads':[self.lead],
                      'provider_errors':[],'authority':resume.PROTOCOL}
        self.bundle={'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':pre.fingerprint(self.state),
                     'native_catalog_fingerprint':pre.fingerprint(self.catalog),'native_source_search_receipts':[self.receipt]}
    def run_resume(self):
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),patch.object(runtime,'decisive_source_request',return_value=self.request):
            return resume.resume(self.state,self.bundle,self.catalog)
    def test_metadata_copy_retains_history_and_survives_prior_merge(self):
        before=copy.deepcopy(self.state)
        out=self.run_resume()
        self.assertEqual(self.state,before)
        self.assertEqual(out['claims'],before['claims'])
        self.assertEqual(out['cycles'],before['cycles'])
        self.assertEqual(len(out['public_discovery_leads']),1)
        self.assertEqual(len(out['native_source_receipt_history']),1)
        self.assertTrue(gpu_session.extends(out,before))
        self.assertFalse(gpu_session.extends(before,out))
        with tempfile.TemporaryDirectory() as d:
            runtime.persist_state(Path(d)/gpu_session.LEDGER.name,out)
            self.assertEqual(gpu_session.starting_ledger(before,d)[0],out)
        bad=copy.deepcopy(out);k=next(iter(bad['public_discovery_leads']))
        bad['public_discovery_leads'][k]['title']='rewritten'
        with self.assertRaises(ValueError):gpu_session.merge_ledgers(out,bad)
    def test_provider_failure_not_counted_as_absence(self):
        self.receipt.update(lead_count=0,leads=[],provider_errors=[{'provider':'bing_rss','error':'offline'}])
        out=self.run_resume()
        self.assertNotIn('search_receipts',out)
        self.assertEqual(len(out['native_source_receipt_history']),1)
    def test_stale_request_and_unrelated_lead_refused(self):
        self.receipt['request_fingerprint']='wrong'
        with self.assertRaises(ValueError):self.run_resume()
        self.receipt['request_fingerprint']=pre.fingerprint(self.request)
        self.lead.update(title='Unrelated stock price',url='https://example.org/stocks')
        with self.assertRaises(ValueError):self.run_resume()
    def test_unselected_duplicate_and_wrong_source_provider_refused(self):
        self.receipt['task_id']='other'
        with self.assertRaises(ValueError):self.run_resume()
        self.receipt['task_id']='selected';self.bundle['native_source_search_receipts'].append(self.receipt)
        with self.assertRaises(ValueError):self.run_resume()
        self.bundle['native_source_search_receipts'].pop()
        self.lead['provider']='sec_full_text'
        with self.assertRaises(ValueError):self.run_resume()
if __name__=='__main__':unittest.main()
