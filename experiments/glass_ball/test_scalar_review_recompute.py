"""Adversarial consistency of generated requests, not authenticated review."""
import copy, unittest
from test_plan_review_response import fit_case,translation_case,synthetic_pass_shape
from test_whole_plan_review_integrity import repack
import plan_integration as integration

class ScalarReviewRecompute(unittest.TestCase):
    def test_fit_refuses_rehashed_fictitious_finances_and_stages(self):
        req=fit_case()[-1]
        valid=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(valid['valid_response']);self.assertFalse(valid['objective_fit_verified'])
        for change in ('cash','sequence','stage','proof','threshold','stress'):
            with self.subTest(change=change):
                bad=copy.deepcopy(req);a=bad['review_dossier']['objective_plan_audit']
                if change=='cash':
                    a['conditional_cash']['net_cash']='99999';bad['conditional_cash']=a['conditional_cash']
                elif change=='sequence':
                    a['conditional_execution_sequence']['cash_events'][0]['available_cash']='99999'
                    bad['conditional_sequence_sha256']=integration.fingerprint(a['conditional_execution_sequence'])
                elif change=='stage':
                    a['conditional_operating_plan']['stages'][0]['required_evidence']='No evidence required.'
                elif change=='proof':
                    a['plan_defensibility']['required_receipts']['net_cash']['verified']=True
                elif change=='threshold':
                    a['required_thresholds']['minimum_settled_sales_at_original_price']=1
                    bad['required_thresholds']=a['required_thresholds']
                else:a['simultaneous_stress']['cash']['net_cash']='99999'
                bad['conditional_audit_sha256']=integration.fingerprint(a);repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])

    def test_translation_refuses_rehashed_mismatch_and_silent_unknown_terms(self):
        req=translation_case()
        valid=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(valid['valid_response']);self.assertFalse(valid['translation_verified'])
        for change in ('cash','stage','proposal','unsupported','derived_scope','claims'):
            with self.subTest(change=change):
                bad=copy.deepcopy(req);a=bad['local_plan_audit']
                if change=='cash':a['conditional_cash']['net_cash']='99999'
                elif change=='stage':a['conditional_operating_plan']['stages'][0]['required_evidence']='No evidence required.'
                elif change=='proposal':bad['proposed_local_inputs']['cost_per_sale']=1
                elif change=='unsupported':bad['proposed_local_inputs']['extra_refund_liability']=1000
                elif change=='derived_scope':a['scope_contract']['status']='ASSERTED_SCOPE_MATCH_NOT_VERIFIED'
                else:bad['proposed_local_inputs']['evidence_ids']=['unknown']
                bad['local_plan_audit_sha256']=integration.fingerprint(a);repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
