"""Translation review request is never fit, genuine reviewer response or execution."""
import os, unittest, copy, json
from brain_handoff import prepare
import test_local_term_refs
from pathlib import Path
import test_batch_cash, test_objective_fit_packet
from test_plan_integration import fixture, invoke
from test_structural import GOAL
from plan_integration import fingerprint

class TranslationRequest(unittest.TestCase):
    def test_distinct_paid_contact_translation_dossier_binds_exact_terms_and_objective(self):
        s,packet,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        p.update(acquisition_cost_per_contact=1,
                 acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
        a=invoke(s,[p],g)['proposals'][0]
        b=a['gb2_binding']; request=b['source_to_local_translation_request']
        self.assertEqual(request['candidate_packet'],packet)
        self.assertEqual(request['local_plan_audit'],{k:v for k,v in a.items() if k!='gb2_binding'})
        self.assertEqual(request['local_terms']['acquisition_cost_per_contact']['proposed_value'],'1')
        self.assertEqual(request['local_terms']['acquisition_cost_per_contact']['status'],'TRANSLATION_REQUIRED')
        self.assertIsNone(request['source_terms']['price']['verified_local_equivalence'])
        self.assertEqual(request['fingerprint'],fingerprint({k:v for k,v in request.items() if k!='fingerprint'}))
        self.assertFalse(request['independently_verified'])
        self.assertFalse(request['execution_authorized'])
        self.assertNotIn('objective_fit_review_request',b)
        changed=invoke(s,[p],dict(g,target=g['target']+1))['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertNotEqual(changed['fingerprint'],request['fingerprint'])
    def test_batch_translation_dossier_retains_complete_events_and_nested_terms(self):
        s,packet,p=fixture()
        p.update(batch_contract=test_batch_cash.BatchCashTest().terms()['batch_contract'], customer_prepay=True)
        g=dict(GOAL,cap=3000,starting_cash=3000,preproof_cap=1000,deadline_days=60)
        a=invoke(s,[p],g)['proposals'][0]
        b=a['gb2_binding']; r=b['source_to_local_translation_request']
        self.assertEqual(b['status'],'BATCH_TRANSLATION_REQUIRED')
        self.assertEqual(r['local_terms']['batch_contract.shared_fulfillment_cost']['proposed_value'],'200')
        self.assertEqual(r['local_plan_audit']['conditional_batch_audit'],a['conditional_batch_audit'])
        self.assertEqual(r['candidate_packet'],packet)
        self.assertFalse(r['execution_authorized'])
        self.assertNotIn('objective_fit_review_request',b)
        p['gb2_binding']['translation_response']={'decision':'PASS','fingerprint':r['fingerprint']}
        a=invoke(s,[p],g)['proposals'][0]
        self.assertEqual(a['gb2_binding']['status'],'INVALID_BINDING')
    def test_batch_cost_source_reference_not_dropped_by_batch_binding(self):
        state,_,p,g=test_local_term_refs.LocalTermRefs().case()
        p.update(batch_contract=test_batch_cash.BatchCashTest().terms()['batch_contract'],customer_prepay=True)
        refs=p['gb2_binding']['local_term_refs']
        refs['batch_contract.shared_fulfillment_cost']=refs.pop('price')
        refs['batch_contract.shared_fulfillment_cost'][0]['scope']['transaction_unit']='whole shared batch'
        a=invoke(state,[p],g)['proposals'][0]
        r=a['gb2_binding']['source_to_local_translation_request']
        term=r['local_terms']['batch_contract.shared_fulfillment_cost']
        self.assertEqual(term['proposed_value'],'200')
        self.assertEqual(term['submitted_source_context'][0]['unit_relation'],'DISTINCT_COST_PAYMENT_UNIT_REQUIRES_TRANSLATION')
        self.assertFalse(term['submitted_source_context'][0]['local_scope_verified'])
        self.assertIsNone(term['verified_source_mapping'])
        self.assertNotIn('objective_fit_review_request',a['gb2_binding'])

    def test_translation_preserves_distinct_cost_unit_without_accepting_wrong_price_unit(self):
        state,_,p,g=test_local_term_refs.LocalTermRefs().case()
        p.update(acquisition_cost_per_contact=38,acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
        refs=p['gb2_binding']['local_term_refs']
        refs['acquisition_cost_per_contact']=refs.pop('price')
        refs['acquisition_cost_per_contact'][0]['scope']['transaction_unit']='one eligible contact'
        b=invoke(state,[p],g)['proposals'][0]['gb2_binding']
        r=b['source_to_local_translation_request']
        link=r['local_terms']['acquisition_cost_per_contact']['submitted_source_context'][0]
        self.assertEqual(link['unit_relation'],'DISTINCT_COST_PAYMENT_UNIT_REQUIRES_TRANSLATION')
        self.assertFalse(link['local_scope_verified'])
        self.assertIsNone(r['local_terms']['acquisition_cost_per_contact']['verified_source_mapping'])
        bad=copy.deepcopy(p)
        refs=bad['gb2_binding']['local_term_refs'];refs['price']=refs.pop('acquisition_cost_per_contact')
        rejected=invoke(state,[bad],g)['proposals'][0]['gb2_binding']
        self.assertEqual(rejected['status'],'LOCAL_TERM_REFERENCE_INVALID')
        self.assertNotIn('source_to_local_translation_request',rejected)
        bad=copy.deepcopy(p);bad['gb2_binding']['local_term_refs']['acquisition_cost_per_contact'][0]['source_sha256']='stale'
        rejected=invoke(state,[bad],g)['proposals'][0]['gb2_binding']
        self.assertEqual(rejected['status'],'LOCAL_TERM_REFERENCE_INVALID')

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_gateway_source_context_not_paid_contact_proof(self):
        actual=json.loads(Path(os.environ['GOAL2_REAL_LEDGER']).read_text())
        state,_,p,g=test_local_term_refs.LocalTermRefs().case()
        cid=test_local_term_refs.CID;c=actual['claims'][cid]
        state['claims']={cid:c};state['cycles']=[next(x for x in actual['cycles'] if x.get('id')==c['cycle'])]
        body,m=prepare(state,cid)
        p.update(acquisition_cost_per_contact=38,acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
        refs=p['gb2_binding']['local_term_refs'];refs['acquisition_cost_per_contact']=refs.pop('price')
        refs['acquisition_cost_per_contact'][0].update(source_sha256=m['sha256'])
        refs['acquisition_cost_per_contact'][0]['scope']['transaction_unit']='one eligible contact'
        b=invoke(state,[p],g)['proposals'][0]['gb2_binding']
        r=b['source_to_local_translation_request']
        link=r['local_terms']['acquisition_cost_per_contact']['submitted_source_context'][0]
        self.assertEqual(r['retained_source_context'][cid]['excerpt'],body)
        self.assertFalse(link['literal_numeric_match'])
        self.assertFalse(link['local_scope_verified'])
        self.assertFalse(r['translation_verified'])
        self.assertNotIn('objective_fit_review_request',b)

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_unqualified_ledger_cannot_issue_translation_request(self):
        s,_,p,_=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        p['acquisition_cost_per_contact']=1
        p['acquisition_cost_scope']='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS'
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p])
        a=r['proposals'][0]
        self.assertEqual(a['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        self.assertNotIn('source_to_local_translation_request',a['gb2_binding'])
        self.assertIsNone(r['gb2_integration']['selected_plan'])
