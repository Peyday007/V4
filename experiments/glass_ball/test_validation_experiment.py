"""Validation contract and real prior bad-proposal controls; no live execution."""
import os
from pathlib import Path
import unittest

import test_plan_cash_sequence
from test_plan_integration import fixture, invoke
import test_objective_fit_packet
import test_structural
from test_structural import GOAL, OLD


class ValidationExperiment(unittest.TestCase):
    def pilot(self, proposal, goal):
        state,_,_=fixture()
        p=invoke(state,[proposal],goal)['proposals'][0]
        return p['conditional_execution_sequence']['proof_gate']['validation_experiment']

    def test_preproof_pilot_is_bounded_and_distinct_from_observed_cohort(self):
        p,g=test_plan_cash_sequence.CashSequence().plan(True)
        v=self.pilot(p,g)
        self.assertEqual(v['status'],'DESIGN_REQUIRED_NOT_AUTHORIZED')
        self.assertEqual(v['conditional_bounds']['no_release_at_assumed_conversion']['settled_sales'],2)
        self.assertEqual(v['conditional_bounds']['no_release_at_full_conversion']['settled_sales'],2)
        self.assertEqual(v['conditional_bounds']['maximum_modelled_eligible_contacts'],80)
        self.assertEqual(v['conditional_bounds']['required_conversion_fraction'],{'numerator':4,'denominator':80})
        self.assertEqual(v['conditional_bounds']['preproof_commitment_cap'],'60')
        self.assertEqual(v['conditional_bounds']['latest_booking_day'],10)
        self.assertIsNone(v['predeclared_design']['sample_size'])
        self.assertIsNone(v['predeclared_design']['statistical_acceptance_rule'])
        self.assertFalse(v['proof_released'])
        self.assertFalse(v['execution_authorized'])
        self.assertIn('unique eligible buyer identities',v['required_observations']['eligible_contacts'])
        self.assertIn('refund',v['required_observations']['obligations'])

    def test_actual_prior_bad_gb1_proposal_has_no_preproof_settlement_path(self):
        p=test_structural.StructuralTest().invoke(GOAL,[OLD])['proposals'][0]
        v=p['conditional_execution_sequence']['proof_gate']['validation_experiment']
        self.assertEqual(v['status'],'NO_SETTLEMENT_IN_CONDITIONAL_FULL_CONVERSION_PATH')
        self.assertEqual(v['conditional_bounds']['no_release_at_full_conversion']['settled_sales'],0)
        self.assertFalse(v['execution_authorized'])

    def test_no_based_on_assumed_zero_conversion_not_absolute_impossibility(self):
        p,g=test_plan_cash_sequence.CashSequence().plan(False)
        v=self.pilot(dict(p,reply_rate=0),g)
        self.assertEqual(v['conditional_bounds']['no_release_at_assumed_conversion']['settled_sales'],0)
        self.assertGreater(v['conditional_bounds']['no_release_at_full_conversion']['settled_sales'],0)
        self.assertEqual(v['status'],'DESIGN_REQUIRED_NOT_AUTHORIZED')

    def test_exact_fit_request_carries_validation_experiment_gate(self):
        state,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        result=invoke(state,[p],g)['proposals'][0]
        self.assertEqual(result['gb2_binding']['objective_fit_review_request']['validation_experiment'],
                         result['conditional_execution_sequence']['proof_gate']['validation_experiment'])
        self.assertFalse(result['gb2_binding']['objective_fit_review_request']['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Explicit live artifact required')
    def test_actual_unqualified_ledger_has_no_fit_request_even_with_hypothetical_proposal(self):
        _,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p],g)
        self.assertFalse(r['execution_authorized'])
        self.assertNotIn('objective_fit_review_request',r['proposals'][0]['gb2_binding'])
        self.assertEqual(r['gb2_integration']['construction_worksheets'],[])
