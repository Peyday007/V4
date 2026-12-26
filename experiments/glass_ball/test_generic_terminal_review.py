"""Generic cash comparators must retain stop/reconcile for absent outcomes.
Actual prior GB1 proposal and immutable unqualified ledger; other branches
are controlled diagnostics, never market receipts or execution permissions.
"""
import os
from pathlib import Path
import unittest
from decimal import Decimal as D
import test_structural
from test_structural import OLD, GOAL
from test_plan_integration import invoke
import test_recurring_cash as recurring
import test_batch_cash as batch

def stages(a):
    return {s['id']:s for s in a['conditional_operating_plan']['stages']}

def assert_terminal(test, stage):
    test.assertEqual(stage['depends_on'],[])
    test.assertFalse(stage.get('depends_on_any'))
    test.assertIn('NO_SUCCESS_PREREQUISITE',stage['resolution_rule'])
    test.assertFalse(stage['established'])

class GenericTerminalReview(unittest.TestCase):
    def _actual_prior(self,result):
        a=result['proposals'][0];s=stages(a)
        self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertEqual(a['conditional_cash']['settled_sales'],0)
        self.assertEqual(D(a['conditional_cash']['net_cash']),-50)
        assert_terminal(self,s['proof_review'])
        assert_terminal(self,s['reconcile'])
        self.assertIn('NOT_RUN',s['proof_review']['required_resolutions_by_branch'])
        self.assertIn('CENSORED_OR_UNRECONCILED',s['reconcile']['required_resolutions_by_branch'])
        self.assertEqual(s['scale']['conditional_dependency_on_review_decision'],'SEPARATELY_RECONSTRUCTED_AND_AUTHORIZED')
        self.assertFalse(s['scale']['authorized_in_current_plan'])
        self.assertFalse(result['execution_authorized'])
        self.assertIsNone(result['gb2_integration']['selected_plan'])
    def test_actual_failed_prior_proposal_reconcile_without_clearance(self):
        self._actual_prior(test_structural.StructuralTest().invoke(GOAL,[OLD]))
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable unqualified ledger')
    def test_actual_failed_prior_on_real_ledger(self):
        # Exact recorded proposal including its historical reference ID.
        self._actual_prior(invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[OLD],GOAL))
    def test_generic_recurring_rejected_or_zero_cohort_reviews_without_clearance(self):
        a=recurring.audit(); s=stages(a);r=a['conditional_recurring_audit']
        self.assertEqual(D(r['delivery_rejection_initial_no_release']['net_cash']),-82)
        self.assertEqual(r['delivery_rejection_initial_no_release']['settled_service_units'],0)
        self.assertEqual(D(r['zero_conversion_no_release']['net_cash']),-22)
        for key in ('initial_proof_review','reconcile'):assert_terminal(self,s[key])
        self.assertIn('STOPPED_OR_BELOW_THRESHOLD',s['initial_proof_review']['required_resolutions_by_branch'])
        for i in (1,2):
            self.assertEqual(s[f'period_{i}_commit']['conditional_dependency_on_review_decision'],'SEPARATELY_RECONSTRUCTED_AND_AUTHORIZED')
            self.assertIn('NO_RESTART',s[f'period_{i}_commit']['prior_stop_rule'])
        self.assertFalse(a['execution_authorized'])
    def test_generic_batch_zero_or_cancel_unreconciled_refund_requires_dated_cutoff_and_review(self):
        h=batch.BatchCashTest();p=h.terms(minimum_paid_units=6,refund_days=5);p['market_sales']=4
        a=h.audit(p);s=stages(a);b=a['conditional_batch_audit']['no_proof_release']
        self.assertEqual(b['terminal_status'],'CANCELLED_MINIMUM_PAID_UNITS')
        self.assertEqual(D(b['outstanding_refundable_cash']),400)
        for key in ('batch_cutoff','proof_review','reconcile'):assert_terminal(self,s[key])
        self.assertEqual(s['batch_cutoff']['day'],3)
        self.assertIn('NOT_RUN',s['batch_cutoff']['required_resolutions_by_cutoff_branch'])
        self.assertIn('CANCEL_OR_HOLD',s['batch_cutoff']['allowed_cutoff_decisions'])
        self.assertIn('CENSORED_OR_UNRECONCILED',s['reconcile']['required_resolutions_by_branch'])
        self.assertEqual(s['accepted_delivery']['conditional_dependency_on_cutoff_decision'],'COMMIT_SEPARATELY_AUTHORIZED_BATCH')
        self.assertIn('CANCELLED_WITH_CLEARED_DEPOSITS',s['refund']['required_refund_triggers'])
        self.assertFalse(a['execution_authorized'])

if __name__=='__main__':unittest.main()
