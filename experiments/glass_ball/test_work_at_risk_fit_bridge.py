"""Controlled identity gates, real archived scenario terms, no actual market proof."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import qualification
from plan_integration import fingerprint
from test_candidate_review_bridge import verified
from test_dated_work_exposure import G, TERMS, SCOPE, two_orders
from test_protected_plan_review_bridge import prepare, invoke, read


class WorkAtRiskFitBridge(unittest.TestCase):
    def setup_case(self):
        state,packet,p,_,refs,target,_=prepare()
        # Controlled routing challenge, NOT an assertion that the archive's
        # historical E-2 costs or payer unit apply to the freight packet.
        # Preserve exact label/packet link without carrying the unrelated
        # scalar fixture's economics into this separate work scenario.
        from planning import STRUCTURAL_INPUTS
        p={k:v for k,v in p.items() if k not in STRUCTURAL_INPUTS}
        p.update(preproof_work_contract=TERMS, dated_work_contract={
            'scope':SCOPE,'events':two_orders(),'minimum_paid_amount_per_order':1250,
            'capture_proof_deadline_day':14})
        return state,packet,p,dict(G,target=2500),refs,target

    def run_case(self,state,proposal,goal,refs,target,decision='PASS'):
        def reply(packet,comment_id,issue_number=2):
            return dict(verified(packet,comment_id,issue_number),decision=decision,independently_verified=decision=='PASS')
        authority=SimpleNamespace()
        with patch.object(qualification,'verify_independent_review',side_effect=reply,create=True) as gate, \
             patch.object(authority,'authenticated_response',side_effect=AssertionError('No fit read for work diagnostic'),create=True) as getter, \
             patch.dict(sys.modules,review_authority=authority):
            r=invoke(state,proposal,goal,refs,[target['fingerprint']+':43'])
            getter.assert_not_called()
        item=r['proposals'][0];link=item['gb2_binding']
        for key in ('objective_fit_review_request','source_to_local_translation_request','protected_plan_review_request','objective_proposal_fingerprint'):
            self.assertNotIn(key,link)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
        self.assertFalse(link['objective_fit_verified'])
        self.assertFalse(link['economic_input_verified'])
        self.assertFalse(read(r)[0]['review_identity_authenticated'])
        return r,item,link,gate

    def test_positive_cash_scenario_not_fit_even_after_controlled_candidate_pass(self):
        s,packet,p,g,refs,target=self.setup_case()
        r,item,link,gate=self.run_case(s,p,g,refs,target)
        gate.assert_called_once_with(packet,42,issue_number=2)
        self.assertTrue(item['conditional_dated_work_audit']['conditional_objective_check']['target_met_on_declared_path'])
        self.assertTrue(link['candidate_qualification_authenticated'])
        self.assertEqual(link['status'],'LOCAL_WORK_AT_RISK_DIAGNOSTIC_ONLY')
        hold=link['work_at_risk_hold']
        self.assertEqual(hold['status'],'HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL')
        self.assertEqual(hold['dated_audit_sha256'],fingerprint(item['conditional_dated_work_audit']))
        self.assertIn('owner_time_fits',hold['unresolved_limit_checks'])
        self.assertIn('actual matched local terms',hold['missing_whole_plan_proofs'])
        self.assertEqual(link['plan_review_resolution'],hold)
        self.assertIn('no plan review',r['gb2_integration']['next_action'].lower())

    def test_known_local_cap_breach_and_candidate_rejection_are_distinct(self):
        s,packet,p,g,refs,target=self.setup_case()
        # This is the original $299 controlled historical reserve and a
        # $1 tighter hypothetical preproof cap, not actual customer activity.
        g['preproof_cap']=298
        r,item,link,_=self.run_case(s,p,g,refs,target)
        self.assertTrue(item['conditional_dated_work_audit']['conditional_objective_check']['target_met_on_declared_path'])
        hold=link['work_at_risk_hold']
        self.assertEqual(hold['status'],'HOLD_LOCAL_WORK_AT_RISK_LIMIT_OR_CONTRACT_BREACH')
        self.assertIn('before_cleared_threshold_cap_fits',hold['failed_limit_checks'])
        self.assertTrue(link['candidate_qualification_authenticated'])
        _,_,link,_=self.run_case(s,p,g,refs,target,decision='REJECT')
        self.assertEqual(link['work_at_risk_hold']['status'],hold['status'])
        self.assertEqual(link['plan_review_resolution']['status'],'HOLD_CANDIDATE_REJECTED')
        self.assertFalse(link.get('candidate_qualification_authenticated',False))

    def test_missing_basis_no_invented_numbers_or_target_and_wrong_scope_not_bound(self):
        s,packet,p,g,refs,target=self.setup_case()
        p['preproof_work_contract']=dict(TERMS,maximum_attempted_intakes=None,revision_scope='UNLIMITED',revision_round_limit=None)
        _,item,link,_=self.run_case(s,p,g,refs,target)
        hold=link['work_at_risk_hold']
        self.assertIn('maximum_attempted_intakes',hold['missing_dated_basis'])
        self.assertIn('FINITE_REVISION_OBLIGATION',hold['unresolved_envelope_inputs'])
        self.assertIsNone(hold['conditional_objective_check'])
        _,_,wrong,_=self.run_case(s,dict(p,buyer='unrelated payer'),g,refs,target)
        self.assertEqual(wrong['status'],'SCOPE_MISMATCH')
        self.assertNotIn('work_at_risk_hold',wrong)
        self.assertFalse(wrong.get('candidate_qualification_authenticated',False))

    def test_missed_goal_and_pending_candidate_remain_separate(self):
        s,packet,p,g,refs,target=self.setup_case()
        r,item,link,_=self.run_case(s,p,dict(g,target=2501),refs,target)
        self.assertEqual(link['work_at_risk_hold']['status'],'HOLD_LOCAL_WORK_AT_RISK_DECLARED_PATH_MISSES_GOAL')
        self.assertTrue(link['candidate_qualification_authenticated'])
        _,_,link,gate=self.run_case(s,p,g,[],target)
        gate.assert_not_called()
        self.assertIn('work_at_risk_hold',link)
        self.assertNotIn('plan_review_resolution',link)
        self.assertFalse(link.get('candidate_qualification_authenticated',False))

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact actual paid ledger required')
    def test_actual_unqualified_ledger_blocks_stale_candidate_and_fit_reads(self):
        _,_,p,g,refs,target=self.setup_case()
        r,item,link,gate=self.run_case(Path(os.environ['GOAL2_REAL_LEDGER']),p,g,refs,target)
        gate.assert_not_called()
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertEqual(link['status'],'PACKET_NOT_CURRENT')
        self.assertNotIn('work_at_risk_hold',link)
        self.assertEqual(item['verdict'],'PREPROOF_WORK_DIAGNOSTIC_ONLY')
