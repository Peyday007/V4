"""Conditional operating assembly; plans never infer delivery from collections."""
import os
from pathlib import Path
import unittest
import test_batch_cash
import test_structural
import test_objective_fit_packet
from test_plan_integration import fixture, invoke
from test_structural import GOAL


class OperatingPlan(unittest.TestCase):
    def test_scalar_assembly_retains_dependencies_and_unmodeled_delivery(self):
        s,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        a=invoke(s,[p],g)['proposals'][0]
        plan=a['conditional_operating_plan']
        self.assertEqual(plan['objective'],g)
        steps={x['id']:x for x in plan['stages']}
        self.assertEqual(steps['acquisition']['assumed_booking_window_days'],[0,30])
        self.assertEqual(steps['clearance']['actual_receipts_verified'],False)
        self.assertIsNone(steps['fulfillment']['actual_delivery_deadline'])
        self.assertFalse(steps['fulfillment']['established'])
        self.assertEqual(steps['supplier_commitment']['depends_on'],['bookings'])
        self.assertEqual(steps['fulfillment']['depends_on'],['supplier_commitment'])
        self.assertEqual(steps['proof_review']['go_requires'],['matched_paid_fulfilled_cohort','exact_obligation_and_cash_receipts','authenticated_independent_review','explicit_owner_authorization'])
        self.assertFalse(plan['execution_authorized'])
        self.assertFalse(plan['commercially_supported'])
        self.assertEqual(a['gb2_binding']['objective_fit_review_request']['review_dossier']['objective_plan_audit']['conditional_operating_plan'],plan)

    def test_actual_prior_failed_plan_has_no_unearned_schedule_or_go(self):
        a=test_structural.StructuralTest().invoke(GOAL,[test_structural.OLD])['proposals'][0]
        p=a['conditional_operating_plan']
        self.assertEqual(p['status'],'CONDITIONAL_PATH_BLOCKED')
        self.assertEqual(p['modeled_outcome']['settled_sales'],0)
        self.assertIsNone(p['modeled_outcome']['first_target_day'])
        self.assertEqual(p['next_action'],'REVISE_TERMS_OR_STOP; NO UNAUTHORIZED COMMITMENT')
        self.assertFalse(p['execution_authorized'])

    def test_batch_conditional_cutoff_not_scale_permission(self):
        a=test_batch_cash.BatchCashTest().audit()
        p=a['conditional_operating_plan'];stages={x['id']:x for x in p['stages']}
        self.assertEqual(stages['batch_cutoff']['day'],3)
        self.assertEqual(stages['batch_cutoff']['required_minimum_paid_units'],4)
        self.assertEqual(stages['batch_cutoff']['conditional_dependency_if_above_preproof'],'cutoff_approval')
        self.assertEqual(stages['reconcile']['depends_on_any'],[])
        self.assertIn('NO_SUCCESS_PREREQUISITE',stages['reconcile']['resolution_rule'])
        self.assertEqual(stages['accepted_delivery']['conditional_day'],5)
        self.assertEqual(stages['refund']['conditional_cancellation_refund_day'],4)
        self.assertEqual(p['modeled_outcome']['no_proof_release']['terminal_status'],'CANCELLED_PREPROOF_COMMITMENT')
        self.assertEqual(p['status'],'HYPOTHETICAL_CUTOFF_APPROVAL_NEEDED')
        self.assertFalse(p['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Actual immutable ledger required')
    def test_real_ledger_can_compare_hypotheses_but_cannot_choose_plan(self):
        _,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p,dict(p,price=None)],g)
        self.assertEqual(r['conditional_approach_comparison']['authority'],'CONDITIONAL HYPOTHESES ONLY; NO COMMERCIAL RANKING')
        self.assertEqual(len(r['conditional_approach_comparison']['audited_approaches']),1)
        self.assertEqual(r['conditional_approach_comparison']['not_auditable'][0]['verdict'],'MISSING_INPUTS')
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertIsNone(r['conditional_approach_comparison']['selected_approach'])
        self.assertFalse(r['execution_authorized'])
