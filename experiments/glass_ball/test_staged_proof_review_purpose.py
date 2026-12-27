"""Controlled staged objective routing, with an actual historical aggregate negative."""
import unittest
import sys
from types import SimpleNamespace
import plan_integration as integration
from unittest.mock import patch
from test_whole_plan_recovery import complete_fixture,case,projection
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke
import qualification

def staged_fixture(target):
    state,proposal,goal,refs,_,key=complete_fixture()
    goal=dict(goal,target=target)
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        result=invoke(state,proposal,goal,refs)
    row=result['proposals'][0]
    request=row['gb2_binding'].get('protected_plan_review_request')
    if request:
        key=next(k for k,v in request['current_request']['review_response_schema']['checks'].items() if v.get('cohort_term_names'))
    return (state,proposal,goal,refs,request,key),result

class StagedProofReviewPurpose(unittest.TestCase):
    def test_stage_gate_precedes_final_fit_dispatch(self):
        for amount,net in [(561,'840'),(800,'840'),(1000,'1120')]:
            with self.subTest(amount=amount):
                f,o=staged_fixture(amount)
                a=o['proposals'][0];p=a['conditional_operating_plan'];t=f[4]
                self.assertEqual(a['verdict'],'CONDITIONAL_ARITHMETIC_PASS')
                self.assertEqual(p['status'],'HYPOTHETICAL_PROOF_RELEASE_REQUIRED')
                self.assertEqual(p['modeled_outcome']['net_cash'],net)
                self.assertFalse(p['modeled_outcome']['no_proof_release_meets_target'])
                self.assertEqual(t['missing_declared_inputs'],[])
                self.assertEqual(t['review_purpose'],'DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED')
                self.assertFalse(t['declared_inputs_complete_for_final_fit_check'])
                self.assertEqual(o['gb2_integration']['next_action_code'],'REVIEW_BOUNDED_PILOT_BEFORE_RECONSTRUCTION')
                w=o['gb2_integration']['construction_worksheets'][0]
                self.assertEqual(w['status'],'AUTHENTICATED_CANDIDATE_STAGED_PILOT_REVIEW_INPUT_ONLY')
                self.assertIsNone(w['proposal_template'])
                self.assertIsNone(o['gb2_integration']['selected_plan'])
                self.assertFalse(o['execution_authorized'])
    def test_no_release_path_and_impossible_target_keep_distinct_routes(self):
        f,o=staged_fixture(560)
        self.assertEqual(f[4]['review_purpose'],'WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY')
        self.assertEqual(o['gb2_integration']['next_action_code'],'AUTHENTICATE_CURRENT_LOCAL_REVIEW')
        f,o=staged_fixture(1200)
        self.assertIsNone(f[4])
        self.assertEqual(o['proposals'][0]['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
    def test_previous_final_fit_address_is_stale_before_review_read(self):
        f,_=staged_fixture(561)
        state,proposal,goal,refs,target,_=f
        old=dict(target,review_purpose='WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY',
                 declared_inputs_complete_for_final_fit_check=True)
        prior=integration.fingerprint({k:v for k,v in old.items() if k!='fingerprint'})
        self.assertNotEqual(prior,target['fingerprint'])
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True), \
             patch.dict(sys.modules,review_authority=SimpleNamespace(authenticated_response=lambda *a,**k: self.fail('stale address must not contact reviewer'))):
            out=invoke(state,proposal,goal,refs,[prior+':43'])
        self.assertEqual(out['gb2_integration']['plan_review_receipts'][0]['status'],
                         'PROTECTED_PLAN_REQUEST_NOT_CURRENT_OR_CANDIDATE_NOT_QUALIFIED')
        self.assertFalse(out['execution_authorized'])
    def test_claimed_pass_and_actual_aggregate_cannot_remove_stage_hold(self):
        f,_=staged_fixture(561)
        run,manifest=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        out=run(manifest,whole_request=True,whole_task=True)
        current=out['current_result'];link=current['proposals'][0]['gb2_binding']
        route=link['plan_review_resolution'];binding,prep=projection(current)
        self.assertEqual(binding['acquisition_cohort_arithmetic']['status'],'HOLD_NO_MATCHED_TYPED_COHORT')
        self.assertEqual(route['status'],'HOLD_STAGED_PROOF_AND_RECONSTRUCTION')
        self.assertEqual(prep['status'],'HOLD_POST_PROOF_RECONSTRUCTION_REQUIRED')
        self.assertIsNone(out['whole_review_request']);self.assertIsNone(out['whole_review_task'])
        self.assertFalse(out['execution_authorized'])

if __name__=='__main__': unittest.main()
