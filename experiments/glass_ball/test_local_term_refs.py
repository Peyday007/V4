"""Exact retained source context is not independently verified local price."""
import copy
import json
import os
from pathlib import Path
import unittest

from brain_handoff import prepare
import test_objective_fit_packet
from test_plan_integration import invoke

CID='source-9b263e02f46ae6a3'

class LocalTermRefs(unittest.TestCase):
    def case(self):
        state,packet,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        # Explicit synthetic admission fixture for always-on tests.
        quote='The unrelated generic guide describes a 900 dollar threshold for a different transaction.'
        c={'id':CID,'url':'https://example.invalid/guide','quote':quote,'statement':quote,
           'retrieved_at':'2026-12-22T01:00:00Z','intelligence_status':'money_knowledge',
           'statement_authority':'exact_source_quote_only','semantic_review':{'supported':True,'relevant':True},
           'evidence_span':{'start':0,'end':len(quote)},'cycle':'test-source'}
        state['claims'][CID]=c
        state['cycles'].append({'id':'test-source','money_knowledge_ids':[CID],'source_url':c['url'],'research_question':'fixture unrelated terms'})
        _,m=prepare(state,CID)
        p.update(evidence_ids=[CID])
        p['gb2_binding']['local_term_refs']={'price':[
            {'source_id':CID,'source_sha256':m['sha256'],'scope':{
                'buyer':'shipper','transaction_unit':'one completed shipment','currency':'USD',
                'geography':'Detroit, Michigan','as_of':'2026-12-22'}}]}
        return state,packet,p,g

    def test_exact_context_term_reference_is_reviewable_but_not_verified(self):
        state,_,p,g=self.case()
        a=invoke(state,[p],g)['proposals'][0]
        link=a['gb2_binding']
        request=link['objective_fit_review_request']
        d=request['review_dossier']
        body,manifest=prepare(state,CID)
        self.assertEqual(d['retained_source_context'][CID],{'excerpt':body,'admission_manifest':manifest})
        row=d['local_term_evidence']['price']
        self.assertEqual(row['status'],'LOCAL_PROOF_REQUIRED')
        self.assertIsNone(row['verified_receipt'])
        self.assertEqual(row['submitted_source_context'][0]['source_id'],CID)
        self.assertTrue(row['submitted_source_context'][0]['literal_numeric_match'])
        self.assertFalse(row['submitted_source_context'][0]['local_scope_verified'])
        self.assertFalse(link['economic_input_verified'])
        self.assertFalse(a['execution_authorized'])

    def test_wrong_scope_stale_source_and_unadmitted_ref_fail_closed(self):
        state,_,p,g=self.case()
        for field,value in [('buyer','homeowner'),('transaction_unit','monthly retainer'),
                            ('currency','usd'),('as_of','invalid-date'),('geography','')]:
            bad=copy.deepcopy(p)
            bad['gb2_binding']['local_term_refs']['price'][0]['scope'][field]=value
            out=invoke(state,[bad],g)['proposals'][0]['gb2_binding']
            self.assertEqual(out['status'],'LOCAL_TERM_REFERENCE_INVALID',field)
            self.assertNotIn('objective_fit_review_request',out)
        for mutation in ('sha','unadmitted','unknown_term','not_cited','mixed_geography'):
            bad=copy.deepcopy(p); s=copy.deepcopy(state)
            refs=bad['gb2_binding']['local_term_refs']
            if mutation=='sha':refs['price'][0]['source_sha256']='old'
            elif mutation=='unadmitted':s['claims'][CID]['semantic_review']['supported']=False
            elif mutation=='unknown_term':refs['unknown_cost']=refs.pop('price')
            elif mutation=='not_cited':bad['evidence_ids']=[]
            else:
                refs['fee_rate']=copy.deepcopy(refs['price'])
                refs['fee_rate'][0]['scope']['geography']='Tokyo, Japan'
            out=invoke(s,[bad],g)['proposals'][0]['gb2_binding']
            self.assertEqual(out['status'],'LOCAL_TERM_REFERENCE_INVALID',mutation)
            self.assertNotIn('objective_fit_review_request',out)

    def test_reference_content_and_scope_revision_change_digest(self):
        state,_,p,g=self.case()
        original=invoke(state,[p],g)['proposals'][0]['gb2_binding']
        p2=copy.deepcopy(p);p2['gb2_binding']['local_term_refs']['price'][0]['scope']['as_of']='2026-12-23'
        revised=invoke(state,[p2],g)['proposals'][0]['gb2_binding']
        self.assertNotEqual(original['objective_proposal_fingerprint'],revised['objective_proposal_fingerprint'])
        self.assertNotEqual(original['objective_fit_review_request']['fingerprint'],revised['objective_fit_review_request']['fingerprint'])
        s=copy.deepcopy(state);c=s['claims'][CID];c['quote']+=' Revised.';c['statement']=c['quote'];c['evidence_span']['end']=len(c['quote'])
        self.assertEqual(invoke(s,[p],g)['proposals'][0]['gb2_binding']['status'],'LOCAL_TERM_REFERENCE_INVALID')

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Actual ledger required')
    def test_actual_gateway_quote_not_price_proof(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        actual=json.loads(path.read_text())
        # Preserve actual source and exact original admission; the candidate
        # below is explicitly only the controlled fixture, not actual GB2.
        state,_,p,g=self.case()
        c=actual['claims'][CID]
        cycle=next(x for x in actual['cycles'] if x.get('id')==c['cycle'])
        state['claims']={CID:c};state['cycles']=[cycle]
        body,m=prepare(state,CID)
        p['gb2_binding']['local_term_refs']['price'][0]['source_sha256']=m['sha256']
        a=invoke(state,[p],g)['proposals'][0]
        req=a['gb2_binding']['objective_fit_review_request']
        row=req['review_dossier']['local_term_evidence']['price']
        self.assertFalse(row['submitted_source_context'][0]['literal_numeric_match'])
        self.assertFalse(row['submitted_source_context'][0]['local_scope_verified'])
        self.assertEqual(req['review_dossier']['retained_source_context'][CID]['excerpt'],body)
        self.assertIsNone(row['verified_receipt'])
        self.assertFalse(a['execution_authorized'])
        r=invoke(path,[p],g)
        self.assertEqual(r['proposals'][0]['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        self.assertIsNone(r['gb2_integration']['selected_plan'])
