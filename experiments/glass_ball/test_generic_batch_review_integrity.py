"""Controlled review consistency; not independent receipt authentication."""
import copy, unittest
import test_fixed_batch_pilot as batch
from test_plan_integration import fixture, invoke
from test_plan_review_response import synthetic_pass_shape
from test_whole_plan_review_integrity import repack
import plan_integration as integration

class GenericBatchReviewIntegrity(unittest.TestCase):
    def test_generic_joint_cash_and_stage_recompute(self):
        h=batch.FixedBatchPilotTest();state,_,base=fixture();p=h.terms();p.pop('pilot_design_contract')
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[p],h.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertNotIn('translation:fixed_pilot',req['review_response_schema']['checks'])
        valid=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(valid['valid_response']);self.assertFalse(valid['translation_verified'])
        for change in ('cash','event','stage','proposal','batch_terms','overlap','missing_pilot','unsupported','fake_defensible','fake_scope'):
            with self.subTest(change=change):
                bad=copy.deepcopy(req);a=bad['local_plan_audit'];b=a['conditional_batch_audit']
                if change=='cash':
                    b['no_proof_release']['committed_spend']='0'
                elif change=='event':
                    b['if_independent_proof_and_authorization_at_cutoff']['events'][0]['available_unrestricted_cash']='999999'
                elif change=='stage':
                    next(s for s in a['conditional_operating_plan']['stages'] if s['id']=='payout_clearance')['conditional_day']=0
                elif change=='proposal':
                    bad['proposed_local_inputs']['batch_contract']['shared_fulfillment_cost']=1
                elif change=='batch_terms':
                    b['supplied_batch_terms']['shared_fulfillment_cost']='1'
                    bad['local_terms']['batch_contract.shared_fulfillment_cost']['proposed_value']='1'
                elif change=='overlap':
                    bad['proposed_local_inputs']['recurring_contract']={}
                elif change=='missing_pilot':
                    bad['proposed_local_inputs']['pilot_design_contract']=h.terms()['pilot_design_contract']
                elif change=='unsupported':
                    bad['proposed_local_inputs']['extra_batch_fee']=200
                elif change=='fake_defensible':
                    a['plan_defensibility']['independent_review']='VERIFIED'
                else:
                    a['scope_contract']['status']='ASSERTED_SCOPE_MATCH_NOT_VERIFIED'
                bad['local_plan_audit_sha256']=integration.fingerprint(a);repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
