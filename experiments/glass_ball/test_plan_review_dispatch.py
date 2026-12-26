"""No-cost declared-input filter before final fit reviewer dispatch."""
import copy
import sys
from pathlib import Path
import os
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import qualification
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import prepare,invoke,identity
from test_fit_admission_prerequisites import scoped_fit
from test_fixed_pilot_design import design
from test_plan_review_response import synthetic_pass_shape


class PlanReviewDispatch(unittest.TestCase):
    def test_diagnostic_fit_is_not_whole_plan_review_ready_even_after_candidate_pass(self):
        s,packet,p,g,refs,target,response=prepare()
        self.assertEqual(target['review_purpose'],'DIAGNOSTIC_INCOMPLETE_FIT_DECLARATIONS')
        self.assertEqual(set(target['missing_declared_inputs']),{'MATCHED_OBJECTIVE_LOCAL_SCOPE','RECONCILED_OPENING_FUNDING','BOUNDED_FIXED_PILOT_DESIGN'})
        self.assertFalse(target['declared_inputs_complete_for_final_fit_check'])
        auth=SimpleNamespace()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True),patch.dict(sys.modules,review_authority=auth):
            out=invoke(s,p,g,refs,[target['fingerprint']+':43'])
        r=out['proposals'][0]['gb2_binding']['plan_review_resolution']
        self.assertEqual(r['status'],'HOLD_MISSING_DECLARED_PLAN_INPUTS')
        self.assertEqual(r['missing_declared_inputs'],target['missing_declared_inputs'])
        self.assertFalse(r['execution_authorized'])

    def test_complete_declarations_still_do_not_establish_evidence_or_final_approval(self):
        from planning import DELIVERY_SCOPE,CONTACT_COST_SCOPE
        s,p,g,_=scoped_fit()
        p.update(collection_days=1,delivery_contract={'scope':DELIVERY_SCOPE,'acceptance_lag_days':0,
            'post_acceptance_clearance_days':1,'late_clearance_sensitivity_days':1},
            acquisition_cost_scope=CONTACT_COST_SCOPE,acquisition_cost_per_contact=0,
            pilot_design_contract=design(sample_size=2,contact_schedule=[{'day':0,'contacts':2}],
                observation_cutoff_day=2,review_day=3,max_committed_expense=1240,
                minimum_paid_delivered_cleared=2,conversion_floor='0.2',design_alternative_rate='0.95'))
        packet=qualification.review_packets(s)[0]
        refs=[packet['fingerprint']+':42']
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            out=invoke(s,p,g,refs)
        target=out['proposals'][0]['gb2_binding']['protected_plan_review_request']
        self.assertEqual(target['review_purpose'],'WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY')
        self.assertTrue(target['declared_inputs_complete_for_final_fit_check'])
        self.assertEqual(target['missing_declared_inputs'],[])
        request=target['current_request']
        key='proof:failed_order_costs_and_obligations'
        self.assertFalse(request['review_response_schema']['checks'][key]['allow_not_applicable'])
        candidate_response=synthetic_pass_shape(request)
        del candidate_response['checks'][key]
        import plan_integration
        self.assertFalse(plan_integration.validate_plan_review_response(request,candidate_response)['valid_response'])
        response={'protocol':'gb1_protected_plan_review_response_v1','protected_request_fingerprint':target['fingerprint'],
                  'plan_review_response':synthetic_pass_shape(target['current_request'])}
        auth=SimpleNamespace()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True),patch.dict(sys.modules,review_authority=auth):
            out=invoke(s,p,g,refs,[target['fingerprint']+':43'])
        self.assertEqual(out['proposals'][0]['gb2_binding']['plan_review_resolution']['status'],'HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF')
        self.assertFalse(out['execution_authorized'])

    def test_translation_never_is_final_fit_dispatch(self):
        _,_,_,_,_,target,_=prepare(True)
        self.assertEqual(target['review_purpose'],'SOURCE_TO_LOCAL_TRANSLATION_REVIEW_ONLY')
        self.assertFalse(target['declared_inputs_complete_for_final_fit_check'])
        self.assertIsNone(target['missing_declared_inputs'])
