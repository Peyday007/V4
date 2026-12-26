"""Fixed joint-cohort regressions; all positive numbers are controlled, not observations."""
from decimal import Decimal as D
import unittest
import json, os
from pathlib import Path

from planning import CONTACT_COST_SCOPE, PARTIAL_REFUND_SCOPE, PAYOUT_SCOPE
import test_batch_cash
from test_structural import GOAL

SCOPE = "FIXED_REFUNDABLE_JOINT_BATCH_COHORT_NO_PROOF_RELEASE"


class FixedBatchPilotTest(unittest.TestCase):
    def terms(self):
        p=test_batch_cash.BatchCashTest().terms()
        p.update(capacity_per_day=3, acquisition_cost_per_contact=1,
                 acquisition_cost_scope=CONTACT_COST_SCOPE)
        p['batch_contract'].update(
            partial_refund_contract={'scope':PARTIAL_REFUND_SCOPE,'cancelled_paid_units_at_cutoff':1,
                                     'partial_refund_days':1,'refund_fee_per_unit':2},
            payout_contract={'scope':PAYOUT_SCOPE,'post_acceptance_payout_days':1})
        p['pilot_design_contract']={'scope':SCOPE,'sample_size':6,
            'contact_schedule':[{'day':0,'contacts':3},{'day':1,'contacts':3}],
            'observation_cutoff_day':7,'review_day':8,'max_committed_expense':288,
            'minimum_paid_delivered_cleared':4,'late_deposit_clearance_days':1,
            'late_payout_days':1,'late_refund_days':1}
        return p

    def goal(self,**updates):
        return dict(dict(GOAL,target=100,cap=300,preproof_cap=288,starting_cash=300,deadline_days=10),**updates)

    def audit(self,p=None,**updates):
        return test_batch_cash.BatchCashTest().audit(p or self.terms(),self.goal(**updates))

    def test_fixed_threshold_and_full_refund_are_chronological(self):
        a=self.audit();d=a['conditional_batch_pilot_audit']
        self.assertTrue(d['fits']);self.assertTrue(d['objective_path_fits'])
        self.assertEqual(D(d['all_outcome_own_cash_envelope']),288)
        t=d['scenarios']['threshold'];f=d['scenarios']['cutoff_failure']
        self.assertEqual((t['modelled_contacts'],t['paid_units'],t['fulfilled_units']),(6,5,4))
        self.assertEqual(D(t['total_spend']),263);self.assertEqual(D(t['net_cash']),137)
        self.assertEqual(D(f['refunds_paid']),400);self.assertEqual(D(f['net_cash']),-44)
        self.assertTrue(all(D(e['earned_cash'])==0 for e in t['events'] if e['day']<7))
        self.assertEqual(t['conditional_payout_day'],7)
        for r in d['scenarios'].values():
            self.assertEqual(r['modelled_contacts'],6)
            self.assertEqual(D(r['outstanding_refundable_cash']),0)
            self.assertEqual(D(r['earned_but_unpaid_cash']),0)
            self.assertEqual(D(r['refund_fee_reserve']),0)
            self.assertLessEqual(D(r['committed_spend']),288)
            self.assertTrue(all(D(e['available_cash_after_all_reserves'])>=0 for e in r['events']))
            self.assertTrue(all(D(e['raw_cleared_deposits'])==sum(D(e[k]) for k in ('refunds_paid','outstanding_refundable_cash','earned_cash','earned_but_unpaid_cash')) for e in r['events']))
        stages={s['id']:s for s in a['conditional_operating_plan']['stages']}
        self.assertEqual(stages['proof_review']['conditional_review_day'],8)
        self.assertEqual(stages['payout_clearance']['conditional_day'],7)
        self.assertFalse(a['execution_authorized'])
        self.assertFalse(a['commercially_supported'])

    def test_full_cohort_envelope_not_assumed_conversion(self):
        for kw in ({'preproof_cap':287},{'starting_cash':287},{'cap':287,'preproof_cap':287}):
            a=self.audit(**kw);d=a['conditional_batch_pilot_audit']
            self.assertFalse(d['fits'])
            self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')

    def test_cutoff_capacity_and_malformed_scope(self):
        for key,value in [('late_deposit_clearance_days',2),('late_payout_days',3),('late_refund_days',5)]:
            p=self.terms();p['pilot_design_contract'][key]=value
            self.assertFalse(self.audit(p)['conditional_batch_pilot_audit']['fits'])
        p=self.terms();p['capacity_per_day']=2
        self.assertFalse(self.audit(p)['conditional_batch_pilot_audit']['fits'])
        p=self.terms();p['pilot_design_contract']['contact_schedule'][0]['contacts']=2
        self.assertEqual(self.audit(p)['verdict'],'INVALID')
        p=self.terms();del p['batch_contract']['payout_contract']
        self.assertEqual(self.audit(p)['verdict'],'INVALID')

    def test_threshold_objective_not_full_conversion_comparator(self):
        a=self.audit(target=200);d=a['conditional_batch_pilot_audit']
        self.assertTrue(d['fits']);self.assertFalse(d['objective_path_fits'])
        self.assertTrue(d['scenarios']['all_conversion']['meets_target'])
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')

    def test_translation_rejects_self_rehashed_fixed_design_or_stage_tampering(self):
        import copy
        import plan_integration as integration
        from test_plan_integration import fixture, invoke
        from test_plan_review_response import synthetic_pass_shape
        from test_whole_plan_review_integrity import repack
        s,_,base=fixture();p=self.terms()
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(s,[p],self.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        valid=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(valid['valid_response']);self.assertFalse(valid['translation_verified'])
        for change in ('audit','timeline','omit','proposal'):
            bad=copy.deepcopy(req);a=bad['local_plan_audit']
            if change=='audit':a['conditional_batch_pilot_audit']['all_outcome_own_cash_envelope']='1'
            elif change=='timeline':
                next(s for s in a['conditional_operating_plan']['stages'] if s['id']=='proof_review')['conditional_review_day']=1
            elif change=='omit':a.pop('conditional_batch_pilot_audit')
            else:bad['proposed_local_inputs']['pilot_design_contract']['sample_size']=5
            bad['local_plan_audit_sha256']=integration.fingerprint(a);repack(bad)
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'],change)


    def test_peak_funding_applies_to_conservative_cohort_envelope(self):
        from test_objective_funding import funded, scoped
        from test_peak_funding_windows import windowed
        from test_plan_integration import fixture, invoke
        s,_,_=fixture()
        g=funded(self.goal(),prior_goal_spent=0,prior_goal_held_unpaid=0,
                 other_unavailable_cash_excluding_goal_held_unpaid=0)
        for weekly,expected in [(293,False),(294,True)]:
            a=invoke(s,[scoped(self.terms())],windowed(g,total=500,before=500,weekly=weekly))['proposals'][0]
            check=a['conditional_batch_pilot_audit']['peak_funding_checks']['rolling_seven_day_new_peak_ceiling']
            self.assertEqual(D(check['required']),294)
            self.assertEqual(check['fits'],expected)
            self.assertEqual(a['conditional_batch_pilot_audit']['fits'],expected)

    def test_below_predeclared_proof_even_if_supplier_minimum_met(self):
        p=self.terms();p['pilot_design_contract']['minimum_paid_delivered_cleared']=5
        design=self.audit(p)['conditional_batch_pilot_audit']
        self.assertTrue(design['fits'])
        self.assertEqual(design['scenarios']['below_proof_fulfills']['fulfilled_units'],4)
        self.assertEqual(design['contract']['minimum_paid_delivered_cleared'],5)
        self.assertIn('below threshold, no proof',design['proof_rule'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_real_unpriced_joint_dossier_still_cannot_enter_fixed_pilot(self):
        from test_plan_integration import invoke
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=json.loads(path.read_text())['investigations']['dossiers']['pooled_local_advertising'][0]
        inputs={i['name']:i for i in d['model']['inputs']}
        self.assertEqual(d['verdict'],'OPEN')
        self.assertIsNone(inputs['ad_slot_price']['low']);self.assertIsNone(inputs['printing_per_home']['low'])
        p=self.terms();p['price']=inputs['ad_slot_price']['low'];p['batch_contract']['shared_fulfillment_cost']=None
        out=invoke(path,[p],self.goal())
        self.assertEqual(out['proposals'][0]['verdict'],'MISSING_INPUTS')
        self.assertNotIn('conditional_batch_pilot_audit',out['proposals'][0])
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(out['execution_authorized'])
