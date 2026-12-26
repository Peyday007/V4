"""Controlled joined liability reserve/stop policy. No observations or authority."""
import os, unittest
from decimal import Decimal as D
from pathlib import Path
from test_payer_adverse import q,o,adverse,fixed,ADVANCE,DIRECT,BORNE
from test_plan_integration import invoke

class JointPayerAdverse(unittest.TestCase):
    def test_reserve_full_max_per_contact_and_later_reconciliation(self):
        v=fixed(q(payer_adverse_contract=adverse(refund_due_days_after_late_fee_clearance=2)),o())
        self.assertTrue(v['fits'],v['failures']);j=v['joined_threshold_path'];self.assertTrue(j['scale_contact_schedule'])
        for r in j['scale_contact_schedule']:
            self.assertEqual(D(r['full_incremental_cost_reserved']),D('33.25')*r['contacts'])
            self.assertEqual(r['reconciliation_day'],r['adverse_fee_refund_due_day'])
            self.assertGreaterEqual(r['reconciliation_day'],r['vendor_principal_clearance_day'])
            self.assertGreaterEqual(r['reconciliation_day'],r['adverse_rejection_resolution_day'])
            self.assertFalse(r['if_adverse_observed']['new_commitments_authorized'])
            self.assertEqual(D(r['if_adverse_observed']['worst_gross_spend_and_reservation']),D(r['cumulative_expense_and_reservation']))
        first,second=j['scale_contact_schedule'][:2]
        self.assertEqual((first['contact_day'],first['reconciliation_day'],second['contact_day']),(8,14,9))
        self.assertEqual(D(second['if_adverse_observed']['remaining_gross_reserved']),D('225.75'))
        self.assertEqual(D(second['cumulative_vendor_principal_already_recovered']),66)  # only prior pilot
        self.assertEqual(v['first_post_review_full_liability_reconciliation_day'],14)
        self.assertEqual(D(j['pilot']['full_envelope_reserved_before_review']),D('332.50'))
        # Keep the prior 10-contact reserve proof for an objective that
        # actually needs 10 contacts at the exact declared floor.
        longer=fixed(q(payer_adverse_contract=adverse(refund_due_days_after_late_fee_clearance=2)),o(target=178))
        self.assertEqual(longer['joined_threshold_path']['scale_contacts'],10)
        self.assertEqual(D(longer['joined_threshold_path']['scale_contact_schedule'][1]['if_adverse_observed']['remaining_gross_reserved']),D('322.50'))
        self.assertEqual(j['adverse_stop_policy']['decision'],'STOP_NEW_COMMITMENTS_AND_RECONCILE_ALL_OUTSTANDING_LIABILITIES')
        self.assertFalse(j['adverse_stop_policy']['proof_released'])
        self.assertFalse(j['execution_authorized'])
    def test_scale_cap_and_last_adverse_deadline_gate(self):
        # Pilot fits exactly, but follow-on full risk reservation is impossible
        # even if the modeled accepted pilot has cleared receipts.
        v=fixed(q(),o(cap='332.50',starting_cash='332.50'))
        # This fixture can fit one or more contacts under a 332.50 cap;
        # every scale row remains within cap, not an assumed maximal cohort.
        j=v['joined_threshold_path'];self.assertIsNotNone(j)
        for r in j['scale_contact_schedule']:
            self.assertLessEqual(D(r['cumulative_expense_and_reservation']),D('332.50'))
        v=fixed(q(payer_adverse_contract=adverse(refund_due_days_after_late_fee_clearance=2)),o(deadline_days=13))
        self.assertFalse(v['fits'])
        self.assertIn('TARGET_UNREACHED_AT_DECLARED_FLOOR_IN_JOINED_POLICY',v['failures'])
        self.assertFalse(v['joined_threshold_path']['execution_authorized'])
    def test_refund_not_earned_target_and_reject_stop(self):
        v=fixed(q(),o(target=165,target_kind='collected_cash'))
        j=v['joined_threshold_path'];self.assertIsNotNone(j)
        self.assertEqual(D(j['target_metric']),D(j['cleared_receipts']))
        self.assertGreater(D(j['cleared_vendor_principal']),0)
        for a in ('all_rejected','all_fee_refunded'):
            self.assertFalse(v['adverse_liability_audit'][a]['meets_accepted_retained_fee_proof'])
            self.assertEqual(D(v['adverse_liability_audit'][a]['retained_own_fee']),0)
        self.assertFalse(j['adverse_stop_policy']['scale_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_ledger_not_promoted(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[q()],o())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
