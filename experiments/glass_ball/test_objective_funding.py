"""Explicit incremental funding basis. Controlled amounts are not actual cash."""
import copy
from decimal import Decimal as D
import os
from pathlib import Path
import unittest
from test_plan_integration import invoke, fixture
from test_scalar_delivery import proposal, goal
from test_structural import GOAL, OLD
import test_structural
import test_batch_cash
from test_recurring_cash import proposal as recurring, goal as recurring_goal
from test_objective_scope import scoped_case
import planning

SCOPE='NEW_DISJOINT_PLAN_REMAINING_TARGET_ORIGINAL_CUMULATIVE_SPEND_CAPS_NO_PRIOR_PROOF_RELEASE'
MARKET={'currency':'USD','geography':'Detroit, Michigan','as_of':'2026-12-24'}
def scoped(p):
    return dict(p,local_scope=MARKET.copy())
def funded(g=None,**basis):
    g=copy.deepcopy(g if g is not None else goal(cap=100,preproof_cap=75,starting_cash=100))
    g.update(id='controlled-goal',objective_scope=dict(MARKET,evidence_not_before='2026-12-01'))
    g['objective_funding_basis']={'scope':SCOPE,'goal_id':'controlled-goal','project_id':'controlled-project',
        'as_of':MARKET['as_of'],'currency':'USD','cash_basis':'GROSS_CURRENT_CASH_INCLUDES_RESERVES_AFTER_HISTORICAL_EXPENSES',
        'prior_goal_spent':20,'prior_goal_held_unpaid':30,'other_unavailable_cash_excluding_goal_held_unpaid':40}|basis
    return g
def run(p,g):
    return invoke(fixture()[0],[scoped(p)],g)

class FundingBasis(unittest.TestCase):
    def test_reserve_prior_expenses_against_budget_but_not_against_cash_or_new_net(self):
        g=funded();r=run(proposal(),g);a=r['proposals'][0];f=r['objective_contract']['funding_basis']
        self.assertEqual(D(f['original_spending_cap']),100)
        self.assertEqual(D(f['prior_goal_spent']),20)
        self.assertEqual(D(f['prior_goal_held_unpaid']),30)
        self.assertEqual(D(f['remaining_spending_cap']),50)
        self.assertEqual(D(f['remaining_preproof_cap']),25)
        self.assertEqual(D(f['deployable_starting_cash']),30)
        self.assertEqual(D(a['conditional_cash']['net_cash_after_pending_expense']),75)
        self.assertEqual(D(a['conditional_cash']['committed_spend']),25)
        self.assertTrue(a['conditional_cash']['meets_target'])
        self.assertFalse(f['verified']);self.assertFalse(a['execution_authorized'])
        self.assertEqual(a['objective_funding_basis'],f)
    def test_existing_reservation_and_restricted_cash_prevent_new_commitment(self):
        for g in [funded(goal(cap=100,preproof_cap=74,starting_cash=100)),
                  funded(other_unavailable_cash_excluding_goal_held_unpaid=60)]:
            a=run(proposal(),g)['proposals'][0]
            self.assertEqual(a['conditional_cash']['booked_sales'],0)
            self.assertFalse(a['conditional_cash']['meets_target'])
    def test_deployable_cash_from_existing_authority_not_subtracted_twice(self):
        gross=funded()
        net=funded(goal(cap=100,preproof_cap=75,starting_cash=30),
                   cash_basis='NET_DEPLOYABLE_CASH_AFTER_ALL_EXISTING_RESERVES')
        del net['objective_funding_basis']['other_unavailable_cash_excluding_goal_held_unpaid']
        a=run(proposal(),gross)['proposals'][0];b=run(proposal(),net)['proposals'][0]
        self.assertEqual(a['conditional_cash'],b['conditional_cash'])
        self.assertEqual(D(b['objective_funding_basis']['deployable_starting_cash']),30)
        net['objective_funding_basis']['other_unavailable_cash_excluding_goal_held_unpaid']=40
        invalid=run(proposal(),net)
        self.assertEqual(invalid['verdict'],'INVALID_OBJECTIVE_FUNDING_BASIS')
        self.assertFalse(invalid['proposals'])
    def test_prior_expenses_exhaust_preproof_without_assumed_release(self):
        g=funded(goal(cap=100,preproof_cap=40,starting_cash=100))
        a=run(proposal(),g)['proposals'][0]
        self.assertTrue(a['objective_funding_basis']['preproof_exhausted_by_existing_exposure'])
        self.assertEqual(D(a['objective_funding_basis']['remaining_preproof_cap']),0)
        self.assertEqual(a['conditional_cash']['booked_sales'],0)
        self.assertFalse(a['conditional_cash']['meets_target'])
        self.assertEqual(D(a['conditional_cash']['committed_spend']),0)
        self.assertFalse(a['execution_authorized'])

    def test_wrong_scope_incomplete_or_unfunded_basis_fails_closed(self):
        invalid=[]
        for key,value in [('currency','CAD'),('as_of','2026-12-23'),('goal_id','other'),('prior_goal_spent',True),
                          ('prior_goal_held_unpaid',90),('other_unavailable_cash_excluding_goal_held_unpaid',80),
                          ('scope','V5_CAPITAL_TIED_UP_CEILING'),('project_id','')]:
            invalid.append(funded(**{key:value}))
        for key in ('prior_goal_spent','cash_basis'):
            g=funded();del g['objective_funding_basis'][key];invalid.append(g)
        g=funded();del g['objective_scope'];invalid.append(g)
        g=funded();g['objective_funding_basis']['prior_proof_released']=True;invalid.append(g)
        for g in invalid:
            with self.subTest(basis=g.get('objective_funding_basis')):
                r=run(proposal(),g)
                self.assertEqual(r['verdict'],'INVALID_OBJECTIVE_FUNDING_BASIS')
                self.assertIsNone(r['objective_contract']['spending_cap'])
                self.assertFalse(r['proposals']);self.assertFalse(r['execution_authorized'])
    def test_batch_and_recurring_use_same_effective_budget(self):
        p=test_batch_cash.BatchCashTest().terms()
        g0=dict(GOAL,target=300,cap=300,preproof_cap=40,starting_cash=300,deadline_days=6)
        g=funded(g0,prior_goal_spent=0,prior_goal_held_unpaid=30,other_unavailable_cash_excluding_goal_held_unpaid=40)
        a=run(p,g)['proposals'][0]
        control=invoke(fixture()[0],[p],dict(g0,cap=270,preproof_cap=10,starting_cash=230))['proposals'][0]
        for k in ('no_proof_release','if_independent_proof_and_authorization_at_cutoff'):
            self.assertEqual(a['conditional_batch_audit'][k],control['conditional_batch_audit'][k])
        p=recurring();g0=recurring_goal()
        g=funded(g0,prior_goal_spent=20,prior_goal_held_unpaid=30,other_unavailable_cash_excluding_goal_held_unpaid=40)
        a=run(p,g)['proposals'][0]
        control=invoke(fixture()[0],[p],dict(g0,cap=250,preproof_cap=50,starting_cash=30))['proposals'][0]
        # Scope fields are transmitted in the audit; all cash scenarios identical.
        for k in ('no_proof_release','if_independent_proof_and_authorization_after_first_clearance','no_renewal_sensitivity','zero_conversion_no_release'):
            self.assertEqual(a['conditional_recurring_audit'][k],control['conditional_recurring_audit'][k])
    def test_legacy_real_failed_candidate_not_assumed_funded(self):
        r=test_structural.StructuralTest().invoke(GOAL,[OLD]);a=r['proposals'][0]
        self.assertEqual(a['conditional_cash']['net_cash'],'-50.00')
        self.assertEqual(a['conditional_cash']['settled_sales'],0)
        self.assertEqual(r['objective_contract']['funding_basis']['status'],'LEGACY_UNRECONCILED_CONDITIONAL_ONLY')
        self.assertFalse(a['execution_authorized'])
    def test_changed_funding_basis_binds_review_and_invalid_cannot_construct_source_arithmetic(self):
        s,p,g=scoped_case();g=funded(g,prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        a=invoke(s,[p],g)['proposals'][0]
        req=a['gb2_binding']['source_to_local_translation_request']
        g2=copy.deepcopy(g);g2['objective_funding_basis']['prior_goal_held_unpaid']=1
        b=invoke(s,[p],g2)['proposals'][0]
        self.assertNotEqual(req['fingerprint'],b['gb2_binding']['source_to_local_translation_request']['fingerprint'])
        g2['objective_funding_basis']['goal_id']='wrong'
        invalid=invoke(s,[p],g2)
        self.assertEqual(invalid['verdict'],'INVALID_OBJECTIVE_FUNDING_BASIS')
        self.assertIsNone(invalid['gb2_integration']['construction_worksheets'][0]['source_arithmetic_scenario'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact real ledger required')
    def test_actual_ledger_remains_unqualified_under_explicit_funding(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[scoped(proposal())],funded())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
