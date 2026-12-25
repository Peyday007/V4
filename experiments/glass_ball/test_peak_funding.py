"""Controlled peak-funding scenarios; actual historical and ledger negative controls."""
import copy
from decimal import Decimal as D
import os
from pathlib import Path
import unittest
from test_objective_funding import funded, run, scoped
from test_scalar_delivery import proposal, goal
from test_plan_integration import invoke, fixture
from test_objective_scope import scoped_case
from test_structural import GOAL, OLD
import test_structural
import test_batch_cash
from test_recurring_cash import proposal as recurring, goal as recurring_goal
import planning

SCOPE='NEW_PLAN_PEAK_UNRESTRICTED_FUNDING_PLUS_EXISTING_INFLIGHT_PEAK_NO_ASSUMED_RELEASE'

def peaked(g=None, ceiling=30, existing=10, **changes):
    g=copy.deepcopy(funded() if g is None else g)
    g['peak_funding_contract']={
        'scope':SCOPE,'goal_id':'controlled-goal','project_id':'controlled-project',
        'currency':'USD','as_of':'2026-12-24','total_peak_funding_ceiling':ceiling,
        'existing_inflight_peak_funding':existing}|changes
    return g


class PeakFunding(unittest.TestCase):
    def test_peak_is_not_cumulative_spending_or_double_subtracted_cash(self):
        p=proposal(contacts_per_day=4,reply_rate=.5,close_rate=.5)
        a=run(p,peaked())['proposals'][0]
        peak=a['conditional_peak_funding_audit']
        self.assertEqual(D(a['conditional_cash']['committed_spend']),25)
        self.assertEqual(D(peak['base']['new_plan_peak_funding']),20)
        self.assertEqual(D(peak['base']['combined_peak_funding']),30)
        self.assertTrue(peak['base']['fits'])
        self.assertEqual(a['verdict'],'CONDITIONAL_ARITHMETIC_PASS')
        self.assertFalse(a['execution_authorized'])
        b=run(p,peaked(ceiling=29))['proposals'][0]
        self.assertEqual(a['conditional_cash'],b['conditional_cash'])
        self.assertFalse(b['conditional_peak_funding_audit']['base']['fits'])
        self.assertEqual(b['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertEqual(b['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
        self.assertFalse(b['conditional_execution_sequence']['target_reachable_under_assumed_terms_without_release'])
        self.assertFalse(b['conditional_execution_sequence']['proof_gate']['validation_experiment']['conditional_bounds']['peak_funding_fits']['no_proof_release'])
        self.assertIn('peak_funding',b['plan_defensibility']['required_receipts'])
        self.assertEqual(D(peak['late_clearance_no_release']['new_plan_peak_funding']),20)

    def test_sequential_sales_can_recycle_capital_without_recycling_cumulative_cap(self):
        p=proposal(collection_days=1,market_sales=2,contacts_per_day=1)
        p['delivery_contract'].update(acceptance_lag_days=0,post_acceptance_clearance_days=1)
        g=funded(goal(target=150,deadline_days=3,cap=100,preproof_cap=100,starting_cash=100))
        a=run(p,peaked(g))['proposals'][0]
        self.assertEqual(D(a['conditional_cash']['committed_spend']),50)
        self.assertEqual(D(a['conditional_peak_funding_audit']['base']['new_plan_peak_funding']),20)
        self.assertTrue(a['conditional_peak_funding_audit']['base']['fits'])
        self.assertTrue(a['conditional_cash']['meets_target'])

    def test_invalid_scope_no_implicit_legacy_conversion(self):
        variants=[peaked(**{k:v}) for k,v in [('goal_id','x'),('project_id','x'),('currency','CAD'),
            ('as_of','2026-12-23'),('scope','CUMULATIVE_EXPENSE'),('existing_inflight_peak_funding',True)]]
        variants += [peaked(ceiling=5),peaked(existing=-1)]
        g=peaked();del g['objective_funding_basis'];variants.append(g)
        for g in variants:
            with self.subTest(g=g):
                r=run(proposal(),g)
                self.assertEqual(r['verdict'],'INVALID_OBJECTIVE_PEAK_FUNDING')
                self.assertFalse(r['proposals']);self.assertFalse(r['execution_authorized'])
        self.assertEqual(planning.map_mechanisms(peaked(),[],{},lambda *a:False)['verdict'],
                         'PEAK_FUNDING_REQUIRES_STRUCTURAL_AUDIT')

    def test_batch_escrow_and_fees_and_recurring_obligations(self):
        p=test_batch_cash.BatchCashTest().terms()
        g=funded(dict(GOAL,target=300,cap=500,preproof_cap=500,starting_cash=500,deadline_days=6),
                 prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=run(p,peaked(g,ceiling=500,existing=0))['proposals'][0]
        audit=a['conditional_batch_audit']['no_proof_release']
        peak=a['conditional_peak_funding_audit']['no_proof_release']
        self.assertEqual(D(peak['new_plan_peak_funding']),270) # 10 setup + 30 deposit fees + 230 joint commitment
        self.assertEqual(D(a['conditional_peak_funding_audit']['zero_conversion_no_release']['new_plan_peak_funding']),10)
        self.assertEqual(D(peak['new_plan_peak_funding']),max(D(500)-D(e['available_cash_after_all_reserves'])+
            max(D(0),D(e['unpaid_committed_expense'])-D(e['standing_cost_outstanding'])) for e in audit['events']))
        self.assertTrue(peak['fits'])
        b=run(p,peaked(g,ceiling=0,existing=0))['proposals'][0]
        self.assertEqual(b['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
        g=funded(recurring_goal(),prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=run(recurring(),peaked(g,ceiling=300,existing=0))['proposals'][0]
        peak=a['conditional_peak_funding_audit']
        self.assertEqual(D(peak['no_proof_release']['new_plan_peak_funding']),
                         D(a['conditional_recurring_audit']['no_proof_release']['peak_working_cash']))
        self.assertIn('zero_conversion_no_release',peak)
        b=run(recurring(),peaked(g,ceiling=0,existing=0))['proposals'][0]
        self.assertEqual(b['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')

    def test_refund_fee_reserve_and_earned_unpaid_do_not_finance_batch(self):
        from test_partial_refund_cash import SCOPE as REFUND_SCOPE
        p=test_batch_cash.BatchCashTest().terms()
        p['batch_contract']['partial_refund_contract']={'scope':REFUND_SCOPE,
            'cancelled_paid_units_at_cutoff':2,'partial_refund_days':3,'refund_fee_per_unit':2}
        p['batch_contract']['payout_contract']={'scope':'CONFIRMED_CASH_BACKED_ESCROW_RELEASE_AFTER_ACCEPTANCE',
            'post_acceptance_payout_days':2}
        g=funded(dict(GOAL,target=130,cap=400,preproof_cap=400,starting_cash=400,deadline_days=6),
                 prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=run(p,peaked(g,ceiling=271,existing=0))['proposals'][0]
        self.assertEqual(D(a['conditional_peak_funding_audit']['no_proof_release']['new_plan_peak_funding']),272)
        self.assertFalse(a['conditional_peak_funding_audit']['no_proof_release']['fits'])
        cash=a['conditional_batch_audit']['no_proof_release']
        self.assertEqual(D(cash['earned_but_unpaid_cash']),400)
        self.assertEqual(D(cash['collected_cash']),0)
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')

    def test_no_conversion_attempt_cost_peak_requires_pilot_revision(self):
        from test_acquisition_cash import terms
        p=terms(2,reply_rate=.5,close_rate=.5,setup_cost=0,setup_days=0,sales_days=0,
                collection_days=1,contacts_per_day=4,capacity_per_day=1,market_sales=10)
        g=funded(goal(target=70,deadline_days=8,cap=200,preproof_cap=200,starting_cash=200),
                 prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=run(p,peaked(g,ceiling=30,existing=0))['proposals'][0]
        audit=a['conditional_peak_funding_audit']
        self.assertTrue(audit['base']['fits'])
        self.assertFalse(audit['no_release_at_zero_conversion']['fits'])
        self.assertEqual(D(audit['no_release_at_zero_conversion']['new_plan_peak_funding']),64)
        experiment=a['conditional_execution_sequence']['proof_gate']['validation_experiment']
        self.assertEqual(experiment['status'],'REVISE_MODELED_PILOT_PATH_FOR_PEAK_FUNDING')
        self.assertFalse(experiment['execution_authorized'])

    def test_new_contract_bound_into_review_and_historical_control(self):
        s,p,g=scoped_case()
        g=funded(g,prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=invoke(s,[p],peaked(g,ceiling=10000,existing=0))['proposals'][0]
        b=invoke(s,[p],peaked(g,ceiling=10000,existing=1))['proposals'][0]
        q='source_to_local_translation_request'
        self.assertNotEqual(a['gb2_binding'][q]['fingerprint'],b['gb2_binding'][q]['fingerprint'])
        invalid=invoke(s,[p],peaked(g,project_id='wrong'))
        self.assertIsNone(invalid['gb2_integration']['construction_worksheets'][0]['source_arithmetic_scenario'])
        a=test_structural.StructuralTest().invoke(GOAL,[OLD])['proposals'][0]
        self.assertEqual(D(a['conditional_cash']['net_cash']),-50)
        self.assertNotIn('conditional_peak_funding_audit',a)

    def test_fit_request_rejects_excess_peak_and_forged_audit(self):
        from test_fit_admission_prerequisites import scoped_fit
        from test_plan_review_response import synthetic_pass_shape
        import plan_integration as integration
        s,p,g,_=scoped_fit()
        good=invoke(s,[p],peaked(g,ceiling=1240,existing=0))['proposals'][0]
        req=good['gb2_binding']['objective_fit_review_request']
        self.assertIn('peak_funding',req['required_proofs'])
        self.assertEqual(req['fit_admission_prerequisites']['missing_declared_inputs'],['BOUNDED_FIXED_PILOT_DESIGN'])
        self.assertFalse(req['fit_admission_prerequisites']['can_admit'])
        self.assertTrue(integration.validate_plan_review_response(req,synthetic_pass_shape(req))['valid_response'])
        bad=invoke(s,[p],peaked(g,ceiling=1240,existing=1))['proposals'][0]
        self.assertNotIn('objective_fit_review_request',bad['gb2_binding'])
        forged=copy.deepcopy(req)
        audit=forged['review_dossier']['objective_plan_audit']
        audit['conditional_peak_funding_audit']['base']['new_plan_peak_funding']='0'
        forged['conditional_audit_sha256']=integration.fingerprint(audit)
        forged['fingerprint']=integration.fingerprint({k:v for k,v in forged.items() if k!='fingerprint'})
        self.assertFalse(integration.validate_plan_review_response(forged,synthetic_pass_shape(forged))['valid_response'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact real ledger required')
    def test_actual_ledger_remains_unqualified(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[scoped(proposal())],peaked())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])

if __name__=='__main__':unittest.main()
