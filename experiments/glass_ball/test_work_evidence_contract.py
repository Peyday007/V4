"""Controlled candidate and source admission; actual ledger negatives not market proof."""
import copy
import json
import os
from pathlib import Path
import unittest
from brain_handoff import prepare
from plan_integration import fingerprint
import test_local_term_refs as local_refs
CID=local_refs.CID
from test_plan_integration import invoke
from test_work_deadline_proof import goal
import test_dated_work_exposure as d
import test_work_at_risk_fit_bridge as bridge
from planning import STRUCTURAL_INPUTS


def case():
    s,packet,p,_=local_refs.LocalTermRefs().case()
    p={k:v for k,v in p.items() if k not in STRUCTURAL_INPUTS}
    p.update(preproof_work_contract=d.TERMS,
             dated_work_contract={'scope':d.SCOPE,'events':d.two_orders(),
                'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14})
    p['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt']=p['gb2_binding']['local_term_refs'].pop('price')
    return s,packet,p,goal()


def held(s,p,g):
    r=invoke(s,[p],g);item=r['proposals'][0];link=item['gb2_binding']
    assert not r['execution_authorized'] and r['gb2_integration']['selected_plan'] is None
    assert not any(k in link for k in ('objective_fit_review_request','source_to_local_translation_request','protected_plan_review_request'))
    c=link['work_at_risk_hold']['work_evidence_contract']
    assert not c['evidence_verified'] and not c['execution_authorized']
    assert c['fingerprint']==fingerprint({k:v for k,v in c.items() if k!='fingerprint'})
    return c


class WorkEvidenceContract(unittest.TestCase):
    def test_exact_work_terms_and_source_context_no_scalar_equivalence(self):
        s,packet,p,g=case();c=held(s,p,g);t='preproof_work_contract.draft_cost_per_attempt'
        self.assertEqual(c['local_modeled_terms'][t],15)
        self.assertEqual(c['candidate_packet_fingerprint'],packet['fingerprint'])
        self.assertEqual(c['reference_status'],'RETAINED_CONTEXT_ONLY')
        self.assertEqual(c['local_evidence_links'][t][0]['source_id'],CID)
        self.assertFalse(c['local_evidence_links'][t][0]['local_scope_verified'])
        self.assertEqual(c['source_term_manifest']['terms']['price']['local_allocation_and_payment_timing'],'NOT_ESTABLISHED')
        self.assertNotIn('price',c['local_modeled_terms'])
        self.assertEqual(c['retained_source_context'][CID]['admission_manifest']['sha256'],
                         p['gb2_binding']['local_term_refs'][t][0]['source_sha256'])
        self.assertFalse(c['independent_lineage_verified'])

    def test_bad_stale_conflicting_or_unmodeled_reference_fails_closed(self):
        s,_,p,g=case();t='preproof_work_contract.draft_cost_per_attempt'
        for mutation in ('stale','buyer','unit','uncited','unmodeled','malformed','date'):
            q=copy.deepcopy(p);refs=q['gb2_binding']['local_term_refs'];ref=refs[t][0]
            if mutation=='stale':ref['source_sha256']='0'*64
            elif mutation=='buyer':ref['scope']['buyer']='Other'
            elif mutation=='unit':ref['scope']['transaction_unit']='per month'
            elif mutation=='uncited':q['evidence_ids']=[]
            elif mutation=='unmodeled':q['setup_cost']=0;refs['setup_cost']=refs.pop(t)
            elif mutation=='malformed':refs[t]='wrong'
            else:ref['scope']['as_of']='not-a-date'
            with self.subTest(mutation=mutation):
                c=held(s,q,g)
                self.assertEqual(c['reference_status'],'INVALID_LOCAL_TERM_REFERENCES')
                self.assertTrue(c['local_reference_errors'])
                self.assertFalse(c['evidence_verified'])

    def test_objective_event_terms_and_source_revision_change_address(self):
        s,_,p,g=case();a=held(s,p,g)
        q=copy.deepcopy(p);q['dated_work_contract']['events'][2]['owner_minutes']=1
        for b in (held(s,p,dict(g,target=2501)),held(s,q,g)):
            self.assertNotEqual(a['fingerprint'],b['fingerprint'])
            self.assertNotEqual(a['objective_proposal_fingerprint'],b['objective_proposal_fingerprint'])
        q=copy.deepcopy(p);q['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt'][0]['scope']['as_of']='2026-12-23'
        self.assertNotEqual(a['fingerprint'],held(s,q,g)['fingerprint'])
        ss=copy.deepcopy(s);ss['other_retained_context']='different ledger bytes'
        b=held(ss,p,g)
        self.assertNotEqual(a['ledger_sha256'],b['ledger_sha256'])
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])

    def test_controlled_authenticated_packet_still_no_fit(self):
        b=bridge.WorkAtRiskFitBridge();s,packet,p,g,refs,target=b.setup_case()
        r,item,link,_=b.run_case(s,p,g,refs,target)
        c=link['work_at_risk_hold']['work_evidence_contract']
        self.assertTrue(link['candidate_qualification_authenticated'])
        self.assertEqual(c['reference_status'],'NO_REFERENCES_SUBMITTED')
        self.assertFalse(c['evidence_verified'])
        self.assertFalse(c['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_gateway_source_context_not_local_cost_or_order_proof(self):
        actual=json.loads(Path(os.environ['GOAL2_REAL_LEDGER']).read_text())
        s,_,p,g=case();c=actual['claims'][CID]
        s['claims']={CID:c};s['cycles']=[next(x for x in actual['cycles'] if x.get('id')==c['cycle'])]
        _,m=prepare(s,CID)
        p['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt'][0]['source_sha256']=m['sha256']
        c=held(s,p,g)
        self.assertEqual(c['reference_status'],'RETAINED_CONTEXT_ONLY')
        self.assertFalse(c['evidence_verified'])


if __name__=='__main__':unittest.main()
