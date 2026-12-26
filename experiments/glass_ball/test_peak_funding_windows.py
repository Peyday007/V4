"""Controlled V5-compatible one-new-allocation peak cap diagnostics; no real spend."""
import copy
from decimal import Decimal as D
import os
from pathlib import Path
import unittest
from test_peak_funding import peaked
from test_objective_funding import run, scoped
from test_scalar_delivery import proposal
from test_plan_integration import invoke
from test_fit_admission_prerequisites import scoped_fit
from test_structural import GOAL, OLD
import test_structural
import plan_integration as integration

def windowed(g=None, total=100, existing=10, before=100, weekly=100, **changes):
    g=peaked(g,ceiling=total,existing=existing)
    terms=g['peak_funding_contract']
    terms.update(before_proof_peak_funding_ceiling=before,
                 rolling_seven_day_new_peak_ceiling=weekly,
                 allocation_snapshot_at='2026-12-24T12:00:00-05:00',
                 existing_inflight_allocations=[
                     {'opportunity_id':'controlled-old','peak_funding':4,'first_action_at':'2026-12-17T12:00:00-05:00'},
                     {'opportunity_id':'controlled-recent','peak_funding':6,'first_action_at':'2026-12-17T12:00:00.001-05:00'}])
    terms.update(changes);return g

class PeakFundingWindows(unittest.TestCase):
    def test_distinct_beforeproof_peak_cap(self):
        p=proposal()
        r=run(p,windowed(before=29))['proposals'][0]
        a=r['conditional_peak_funding_audit']['base']
        self.assertEqual(D(a['combined_peak_funding']),30)
        self.assertEqual(D(r['conditional_cash']['committed_spend']),25)
        self.assertTrue(a['total_peak']['fits'])
        self.assertFalse(a['before_proof_peak']['fits'])
        self.assertFalse(a['fits'])
        self.assertEqual(r['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertFalse(r['conditional_execution_sequence']['target_reachable_under_assumed_terms_without_release'])
        self.assertFalse(r['execution_authorized'])
        good=run(p,windowed(before=30))['proposals'][0]
        self.assertTrue(good['conditional_peak_funding_audit']['base']['fits'])
        self.assertEqual(r['conditional_cash'],good['conditional_cash'])
    def test_rolling_exact_boundary_not_calendar_week_or_expense(self):
        a=run(proposal(),windowed(weekly=25))['proposals'][0]['conditional_peak_funding_audit']
        self.assertEqual(D(a['contract']['existing_recent_inflight_peak_funding']),6)
        self.assertEqual(D(a['base']['rolling_new_peak']['existing_plus_new_allocation']),26)
        self.assertFalse(a['base']['rolling_new_peak']['fits'])
        self.assertTrue(a['base']['before_proof_peak']['fits'])
        self.assertTrue(run(proposal(),windowed(weekly=26))['proposals'][0]['conditional_peak_funding_audit']['base']['fits'])
    def test_total_optional_and_no_prior_proof_release(self):
        a=run(proposal(),windowed(total=None,before=30,weekly=None,
                                 allocation_snapshot_at=None,existing_inflight_allocations=None))['proposals'][0]
        peak=a['conditional_peak_funding_audit']['base']
        self.assertIsNone(peak['total_peak']['ceiling'])
        self.assertTrue(peak['before_proof_peak']['fits'])
        self.assertTrue(peak['fits'])
        self.assertFalse(a['execution_authorized'])
        g=windowed(total=None,before=None,weekly=None,allocation_snapshot_at=None,existing_inflight_allocations=None)
        self.assertEqual(run(proposal(),g)['verdict'],'INVALID_OBJECTIVE_PEAK_FUNDING')
    def test_missing_duplicate_future_and_scope_receipts_refused(self):
        g=windowed()
        base=g['peak_funding_contract']
        invalid=[]
        for key,value in [('allocation_snapshot_at',None),('allocation_snapshot_at','2026-12-24T12:00:00'),
                          ('allocation_snapshot_at','2026-12-23T12:00:00-05:00'),
                          ('allocation_snapshot_at','2026-12-24T12:00:00+00:60'),
                          ('existing_inflight_allocations',None),('before_proof_peak_funding_ceiling',True),
                          ('rolling_seven_day_new_peak_ceiling',-1),('existing_inflight_peak_funding',11)]:
            invalid.append(windowed(**{key:value}))
        for alter in ('duplicate','future','missing','wrong_total'):
            b=copy.deepcopy(base['existing_inflight_allocations'])
            if alter=='duplicate':b[1]['opportunity_id']=b[0]['opportunity_id']
            if alter=='future':b[1]['first_action_at']='2026-12-24T12:00:00.001-05:00'
            if alter=='missing':b[1]['first_action_at']=None
            if alter=='wrong_total':b[1]['peak_funding']=7
            invalid.append(windowed(existing_inflight_allocations=b))
        for v in invalid:
            with self.subTest(terms=v['peak_funding_contract']):
                r=run(proposal(),v)
                self.assertEqual(r['verdict'],'INVALID_OBJECTIVE_PEAK_FUNDING')
                self.assertFalse(r['proposals'])
    def test_snapshot_timezone_exact_instant(self):
        g=windowed(weekly=26)
        g['peak_funding_contract']['existing_inflight_allocations'][0]['first_action_at']='2026-12-17T17:00:00Z'
        a=run(proposal(),g)['proposals'][0]['conditional_peak_funding_audit']
        self.assertEqual(D(a['contract']['existing_recent_inflight_peak_funding']),6)
        self.assertTrue(a['base']['fits'])
    def test_allocation_cap_applies_to_adverse_and_other_cash_paths(self):
        from test_acquisition_cash import terms
        from test_objective_funding import funded
        from test_scalar_delivery import goal
        from test_batch_cash import BatchCashTest
        from test_recurring_cash import proposal as recurring, goal as recurring_goal
        p=terms(2,reply_rate=.5,close_rate=.5,setup_cost=0,setup_days=0,sales_days=0,
                collection_days=1,contacts_per_day=4,capacity_per_day=1,market_sales=10)
        g=funded(goal(target=70,deadline_days=8,cap=200,preproof_cap=200,starting_cash=200),
                 prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=run(p,windowed(g,total=500,before=500,weekly=36))['proposals'][0]
        audit=a['conditional_peak_funding_audit']
        self.assertTrue(audit['base']['fits'])
        self.assertFalse(audit['no_release_at_zero_conversion']['rolling_new_peak']['fits'])
        self.assertEqual(a['conditional_execution_sequence']['proof_gate']['validation_experiment']['status'],
                         'REVISE_MODELED_PILOT_PATH_FOR_PEAK_FUNDING')
        # Batch only: a refundable customer deposit cannot reduce the
        # required peak allocation or evade the before-proof limit.
        g=funded(dict(GOAL,target=300,cap=500,preproof_cap=500,starting_cash=500,deadline_days=6),
                 prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=run(BatchCashTest().terms(),windowed(g,total=500,before=279,weekly=500))['proposals'][0]
        self.assertFalse(a['conditional_peak_funding_audit']['no_proof_release']['before_proof_peak']['fits'])
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
        g=funded(recurring_goal(),prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=run(recurring(),windowed(g,total=500,before=500,weekly=6))['proposals'][0]
        self.assertFalse(a['conditional_peak_funding_audit']['no_proof_release']['rolling_new_peak']['fits'])
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')

    def test_validated_fit_binds_all_caps_and_receipt_window(self):
        s,p,g,_=scoped_fit()
        g1=windowed(g,total=5000,before=5000,weekly=5000)
        a=invoke(s,[p],g1)['proposals'][0]
        from test_plan_review_response import synthetic_pass_shape
        req=a['gb2_binding']['objective_fit_review_request']
        self.assertTrue(integration.validate_plan_review_response(req,synthetic_pass_shape(req))['valid_response'])
        self.assertFalse(req['fit_admission_prerequisites']['can_admit'])
        g2=windowed(g,total=5000,before=5000,weekly=4999)
        b=invoke(s,[p],g2)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertNotEqual(req['fingerprint'],b['fingerprint'])
        forged=copy.deepcopy(req);audit=forged['review_dossier']['objective_plan_audit']
        audit['conditional_peak_funding_audit']['base']['rolling_new_peak']['existing_plus_new_allocation']='0'
        forged['conditional_audit_sha256']=integration.fingerprint(audit)
        forged['fingerprint']=integration.fingerprint({k:v for k,v in forged.items() if k!='fingerprint'})
        self.assertFalse(integration.validate_plan_review_response(forged,synthetic_pass_shape(forged))['valid_response'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact real ledger required')
    def test_actual_ledger_and_historical_failure_remain_negative(self):
        actual=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[scoped(proposal())],windowed())
        self.assertEqual(actual['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(actual['gb2_integration']['selected_plan'])
        self.assertFalse(actual['execution_authorized'])
        old=test_structural.StructuralTest().invoke(GOAL,[OLD])['proposals'][0]
        self.assertEqual(D(old['conditional_cash']['net_cash']),-50)
        self.assertFalse(old['execution_authorized'])

if __name__=='__main__':unittest.main()
