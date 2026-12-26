"""Adversarial shape-only review requests. No actual review or qualification."""
import copy
import os
from pathlib import Path
import unittest
import plan_integration as integration
from test_plan_review_response import fit_case, translation_case, synthetic_pass_shape
from test_fit_admission_prerequisites import scoped_fit
from test_plan_integration import invoke

def repack(req):
    req['review_response_schema']=integration.plan_review_response_schema(req)
    req['fingerprint']=integration.fingerprint({k:v for k,v in req.items() if k!='fingerprint'})
    return req

class WholePlanReviewIntegrity(unittest.TestCase):
    def test_fit_rejects_rehashed_changed_duplicate_output(self):
        _,_,_,req=fit_case()
        for field in ('validation_experiment','required_thresholds','required_term_evidence'):
            with self.subTest(field=field):
                bad=copy.deepcopy(req);bad[field]={}
                repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
        valid=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(valid['valid_response']);self.assertFalse(valid['objective_fit_verified'])
    def test_fit_refuses_omitted_or_fake_optional_local_check(self):
        _,_,_,req=fit_case()
        for action in ('omit','na','receipt','manifest','candidate'):
            with self.subTest(action=action):
                bad=copy.deepcopy(req);local=bad['review_dossier']['local_term_evidence']
                if action=='omit':del local['cost_per_sale']
                elif action=='na':local['cost_per_sale']['proposed_value']=None
                elif action=='receipt':local['cost_per_sale']['verified_receipt']={'claimed':True}
                elif action=='manifest':bad['review_dossier']['source_term_manifest']['terms'].pop('price')
                elif action=='candidate':bad['candidate']='unrelated'
                repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
    def test_context_cannot_be_upgraded_to_verified_local_receipt(self):
        _,_,_,req=scoped_fit()
        for key,value in [('local_scope_verified',True),('source_sha256','a'*64),('source_id','unknown')]:
            with self.subTest(key=key):
                bad=copy.deepcopy(req)
                bad['review_dossier']['local_term_evidence']['price']['submitted_source_context'][0][key]=value
                repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
        bad=copy.deepcopy(req);bad['objective']=dict(bad['objective'],target=1)
        repack(bad)
        self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
        bad=copy.deepcopy(req);bad['objective']=dict(bad['objective'],target='not a number')
        repack(bad)
        self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
    def test_translation_cannot_erase_source_or_local_mappings(self):
        req=translation_case()
        for change in ('source','local','scope','manifest','audit','candidate'):
            with self.subTest(change=change):
                bad=copy.deepcopy(req)
                if change=='source':bad['source_terms'].pop('price')
                elif change=='local':bad['local_terms'].pop('cost_per_sale')
                elif change=='scope':bad['local_terms']['cost_per_sale']['status']='LOCAL_TERM_NOT_SUPPLIED'
                elif change=='manifest':bad['source_term_manifest']['terms'].pop('price')
                elif change=='audit':bad['local_plan_audit_sha256']='a'*64
                elif change=='candidate':bad['candidate']='unrelated'
                repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
        valid=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(valid['valid_response']);self.assertFalse(valid['translation_verified'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact real ledger required')
    def test_actual_ledger_still_no_candidate_or_plan(self):
        _,p,g,_=scoped_fit()
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p],g)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(r['execution_authorized'])
        self.assertNotIn('objective_fit_review_request',r['proposals'][0]['gb2_binding'])

if __name__=='__main__':unittest.main()
