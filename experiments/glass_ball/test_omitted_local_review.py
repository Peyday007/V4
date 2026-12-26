"""Controlled review probes; actual unqualified market inputs replay separately."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import sys
import qualification
import plan_integration as p
from test_plan_review_response import fit_case, translation_case, shaped, synthetic_pass_shape, fake_receipt
from test_plan_integration import invoke


def supports(req, key):
    response=synthetic_pass_shape(req)
    response['checks'][key]['status']='SUPPORTED'
    return response

class OmittedLocalReview(unittest.TestCase):
    def test_omitted_optional_term_cannot_be_supported_in_either_request(self):
        for req in (fit_case()[3], translation_case()):
            schema=req['review_response_schema']['checks']
            missing=[k for k,v in schema.items() if v['item_kind']=='local_term' and v['allow_not_applicable']]
            self.assertTrue(missing)
            for key in missing:
                with self.subTest(protocol=req['protocol'],key=key):
                    out=p.validate_plan_review_response(req,supports(req,key))
                    self.assertFalse(out['valid_response'])
                    self.assertFalse(out['evidence_verified'])
                    self.assertFalse(out['execution_authorized'])
                    self.assertIn('not represented by the current plan',out['reason'])

    def test_unknown_contradiction_and_evidenced_nonapplicability_remain_distinct(self):
        for req in (fit_case()[3],translation_case()):
            missing='local:standing_cost_contract'
            self.assertTrue(p.validate_plan_review_response(req,shaped(req))['valid_response'])
            row=synthetic_pass_shape(req)
            self.assertEqual(row['checks'][missing]['status'],'NOT_APPLICABLE')
            out=p.validate_plan_review_response(req,row)
            self.assertTrue(out['valid_response'])
            self.assertFalse(out['independently_verified'])
            contradicted=shaped(req,'REJECT')
            contradicted['checks'][missing].update(status='CONTRADICTED',reason='Controlled newly discovered standing liability.',
                counterevidence=[fake_receipt('new-standing-obligation')],
                decisive_next_check='Amend the plan with the actual amount and rerun chronological cash.')
            out=p.validate_plan_review_response(req,contradicted)
            self.assertTrue(out['valid_response'])
            self.assertEqual(out['claimed_decision'],'REJECT')
            self.assertFalse(out['execution_authorized'])

    def test_explicit_zero_and_false_are_modeled_values_not_omissions(self):
        for req in (fit_case()[3],translation_case()):
            response=synthetic_pass_shape(req)
            for key in ('local:setup_cost','local:fee_rate','local:customer_prepay','local:inventory_required'):
                self.assertEqual(response['checks'][key]['status'],'SUPPORTED')
                self.assertFalse(req['review_response_schema']['checks'][key]['allow_not_applicable'])
            out=p.validate_plan_review_response(req,response)
            self.assertTrue(out['valid_response'])
            self.assertFalse(out['independently_verified'])

    def test_new_standing_obligation_requires_revised_request_and_arithmetic(self):
        state,proposal,g,old=fit_case()
        new_proposal=copy.deepcopy(proposal)
        from test_standing_cash import schedule
        new_proposal['standing_cost_contract']=schedule(('fixture-standing',0,20))
        baseline=invoke(state,[proposal],g)['proposals'][0]
        revised=invoke(state,[new_proposal],g)['proposals'][0]
        new=revised['gb2_binding']['source_to_local_translation_request']
        self.assertNotEqual(old['fingerprint'],new['fingerprint'])
        self.assertFalse(p.validate_plan_review_response(new,synthetic_pass_shape(old))['valid_response'])
        self.assertFalse(new['review_response_schema']['checks']['local:standing_cost_contract']['allow_not_applicable'])
        prev=baseline['conditional_execution_sequence']['no_proof_release']['cash']
        after=revised['conditional_execution_sequence']['no_proof_release']['cash']
        self.assertEqual((prev['net_cash'],after['net_cash']),('560','260'))
        self.assertTrue(prev['meets_target']);self.assertFalse(after['meets_target'])
        self.assertEqual(after['standing_cost_committed'],'20')
        self.assertEqual(after['settled_sales'],1)
        self.assertFalse(revised['execution_authorized'])

    def test_tampered_permission_descriptor_rejected_even_if_rehashed(self):
        for original in (fit_case()[3],translation_case()):
            req=copy.deepcopy(original)
            check=req['review_response_schema']['checks']['local:standing_cost_contract']
            check['allow_supported']=True
            req['fingerprint']=p.fingerprint({k:v for k,v in req.items() if k!='fingerprint'})
            response=supports(req,'local:standing_cost_contract')
            out=p.validate_plan_review_response(req,response)
            self.assertFalse(out['valid_response'])
            self.assertIn('schema does not match',out['reason'])

    def test_mock_authenticated_transport_does_not_route_omitted_local_pass(self):
        from test_candidate_review_bridge import verified
        from test_protected_plan_review_bridge import prepare,invoke as protected_invoke,identity,read
        for translation in (False,True):
            s,_,proposal,g,refs,target,response=prepare(translation)
            response['plan_review_response']=supports(target['current_request'],'local:standing_cost_contract')
            auth=SimpleNamespace()
            with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True),patch.dict(sys.modules,review_authority=auth):
                out=protected_invoke(s,proposal,g,refs,[target['fingerprint']+':43'])
            self.assertFalse(read(out)[0]['review_identity_authenticated'])
            self.assertFalse(read(out)[0]['execution_authorized'])
            self.assertNotIn('plan_review_resolution',out['proposals'][0]['gb2_binding'])
            self.assertIsNone(out['gb2_integration']['selected_plan'])

if __name__=='__main__':unittest.main()
