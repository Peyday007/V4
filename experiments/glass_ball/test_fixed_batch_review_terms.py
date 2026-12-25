"""Controlled review request shape, never candidate or market evidence."""
import copy, unittest
import test_fixed_batch_pilot as batch
from test_plan_integration import fixture, invoke
from test_plan_review_response import synthetic_pass_shape
from test_whole_plan_review_integrity import repack
import plan_integration as integration

class FixedBatchReviewTerms(unittest.TestCase):
    def test_exact_fixed_pilot_terms_and_mandatory_proof(self):
        t=batch.FixedBatchPilotTest();state,_,base=fixture();p=t.terms()
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[p],t.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertEqual(req['local_terms']['pilot_design_contract']['proposed_value'],
                         req['local_plan_audit']['conditional_batch_pilot_audit']['contract'])
        spec=req['review_response_schema']['checks']
        self.assertIn('translation:fixed_pilot',spec)
        self.assertFalse(spec['translation:fixed_pilot']['allow_not_applicable'])
        self.assertFalse(spec['local:pilot_design_contract']['allow_not_applicable'])
        self.assertTrue(integration.validate_plan_review_response(req,synthetic_pass_shape(req))['valid_response'])
        for change in ('omit_local','omit_proof','changed_proof'):
            bad=copy.deepcopy(req)
            if change=='omit_local':bad['local_terms'].pop('pilot_design_contract')
            elif change=='omit_proof':bad['required_independent_checks'].pop('fixed_pilot')
            else:bad['required_independent_checks']['fixed_pilot']='Deposit is proof.'
            repack(bad)
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'],change)
        p.pop('pilot_design_contract')
        generic=invoke(state,[p],t.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertNotIn('translation:fixed_pilot',generic['review_response_schema']['checks'])
