"""Controlled joined fixed-cohort peak-cap regressions; no actual funding."""
import copy
import unittest
from decimal import Decimal as D
from test_fixed_pilot_design import p,g
from test_objective_funding import funded,run
from test_peak_funding_windows import windowed
import plan_integration as integration
import planning

def case(*,before=270,total=20000,weekly=20000,deadline=90,target=2000):
    goal=windowed(funded(g(target=target,deadline_days=deadline,cap=20000,starting_cash=10000),
        prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0),
        total=total,before=before,weekly=weekly)
    raw=p(close_rate=.5,contacts_per_day=10,capacity_per_day=10,market_sales=500)
    return raw,goal

def extract(raw,goal):
    a=run(raw,goal)['proposals'][0]
    d=a['conditional_execution_sequence']['proof_gate']['validation_experiment']['fixed_design_audit']
    return a,d,d['joined_threshold_path']

class JoinedPeakFunding(unittest.TestCase):
    def test_full_joined_allocation_honors_beforeproof_ceiling(self):
        raw,goal=case()
        a,d,j=extract(raw,goal)
        self.assertTrue(d['fits'],d['failures'])
        self.assertTrue(j['fits'],j['failures'])
        self.assertTrue(a['conditional_peak_funding_audit']['base']['before_proof_peak']['fits'])
        self.assertLessEqual(D(j['peak_full_reservation_exposure']),260)
        self.assertGreaterEqual(D(j['target_metric']),2000)
        self.assertTrue(j['peak_funding_check']['fits'])
        self.assertEqual(D(j['peak_funding_check']['before_proof_peak']['existing_plus_new_allocation']),270)
        stress=j['all_contact_unit_cost_sensitivity']
        self.assertEqual(D(stress['peak_full_reservation_exposure']),302)
        self.assertFalse(stress['peak_funding_check']['before_proof_peak']['fits'])
        self.assertEqual(stress['decision'],'HOLD_RECONCILE_FAILED_COSTS_OR_REVISE')
        self.assertTrue(integration.matching_pilot_design(goal,a))
        self.assertFalse(j['execution_authorized'])
        self.assertFalse(a['execution_authorized'])

    def test_tight_deadline_cannot_bypass_cap_through_generic_pass(self):
        raw,goal=case(deadline=23)
        a,d,j=extract(raw,goal)
        self.assertTrue(a['conditional_cash']['meets_target'])
        self.assertFalse(d['fits'])
        self.assertLessEqual(D(j['peak_full_reservation_exposure']),260)
        self.assertFalse(j['execution_authorized'])
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
        self.assertFalse(integration.matching_pilot_design(goal,a))

    def test_all_ceiling_types_and_recomputed_review(self):
        for kwargs in ({'before':270},{'before':None,'total':270},{'before':None,'weekly':266}):
            raw,goal=case(**kwargs)
            a,d,j=extract(raw,goal)
            self.assertTrue(d['fits'],d['failures'])
            self.assertEqual(D(j['peak_full_reservation_exposure']),260)
            self.assertTrue(j['peak_funding_check']['fits'])
            self.assertTrue(integration.matching_pilot_design(goal,a))
            bad=copy.deepcopy(a)
            audit=bad['conditional_execution_sequence']['proof_gate']['validation_experiment']['fixed_design_audit']
            audit['joined_threshold_path']['peak_funding_check']['before_proof_peak']['fits']=False
            self.assertFalse(integration.matching_pilot_design(goal,bad))
        raw,goal=case(before=269)
        a,d,j=extract(raw,goal)
        self.assertIsNone(j)
        self.assertIn('PILOT_BEFORE_PROOF_PEAK_FUNDING_CEILING',d['failures'])
        self.assertFalse(d['fits'])
