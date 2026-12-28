"""Controlled exact-line batch chronology, not verified commercial records."""
import json
import unittest
from test_joint_batch_original import scoped, assess
from test_batch_deposit_delivery_clock import move
from test_acquisition_event_lineage import encode
from test_joint_batch_scope_identity import two_units
from test_acquisition_role_clock import diagnostic_only


def record_later(doc, raw, event, recorded):
    for e in doc['transaction_events']:
        if e['event_id'] == event:
            e['recorded_on'] = recorded
    for buyer in doc['prospects']:
        for stage in ('contact', 'reply', 'paid', 'accepted', 'cleared', 'refund'):
            e = buyer[stage]
            if e and e['id'] == event:
                e['recorded_on'] = recorded
    lines = [json.loads(line) for line in raw.splitlines()]
    for row in lines:
        if row.get('event_id') == event:
            row['recorded_on'] = recorded
    return b'\n'.join(encode(row) for row in lines) + b'\n'


class JointBatchFundingChronology(unittest.TestCase):
    def test_deposit_before_paid_order_does_not_fund_cutoff(self):
        doc, raw = scoped()
        doc['first_contact_on'] = '2026-12-01'
        doc['cohort_scope']['values']['sales_days'] = 1
        raw = move(doc, raw, {event: '2026-12-01' for event in
            ('contact-0', 'reply-0', 'book-0', 'dep-0')})
        tx = assess(doc, raw)
        gate = tx['batch_scope_reconciliation']
        self.assertEqual(gate['funded_unit_count'], 1)
        self.assertIn('MEMBER_FUNDING_OUTSIDE_ORDERED_CUTOFF_WINDOW:txn-0', gate['issues'])
        self.assertEqual(gate['status'], 'HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY')
        self.assertEqual(tx['status'], 'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertFalse(tx['execution_authorized'])

    def test_legacy_role_clock_reports_same_order_conflict(self):
        doc, raw = two_units()
        doc['first_contact_on'] = '2026-12-01'
        doc['cohort_scope']['values']['sales_days'] = 1
        raw = move(doc, raw, {event: '2026-12-01' for event in
            ('contact-0', 'reply-0', 'book-0', 'dep-0')})
        tx = diagnostic_only(doc, raw)
        self.assertIn('CHRONOLOGY:PAID_ORDER>RESTRICTED_DEPOSIT', tx['role_discrepancies'])
        self.assertEqual(tx['status'], 'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertFalse(tx['execution_authorized'])

    def test_late_record_prevents_review_route_original_admission(self):
        doc, raw = scoped()
        doc['joint_batch']['recorded_on'] = '2026-12-02'
        raw = record_later(doc, raw, 'accept-0', '2026-12-03')
        value = assess(doc, raw, full=True, separate_batch=True)
        tx = value['transaction_role_timing']
        self.assertEqual(tx['status'], 'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertNotIn('required_original_receipts', tx)
        self.assertFalse(value['execution_authorized'])

    def test_original_must_follow_records_it_asserts(self):
        for event in ('book-0', 'paid-0', 'dep-0', 'commit-0', 'accept-0'):
            with self.subTest(event=event):
                doc, raw = scoped()
                doc['joint_batch']['recorded_on'] = '2026-12-02'
                raw = record_later(doc, raw, event, '2026-12-03')
                tx = assess(doc, raw)
                gate = tx['batch_scope_reconciliation']
                self.assertEqual(gate['status'], 'HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY')
                self.assertIn('BATCH_ORIGINAL_PREDATES_CUTOFF_ROLE_RECORD:txn-0', gate['issues'])
                self.assertEqual(tx['status'], 'HOLD_BATCH_SCOPE_UNRESOLVED')
                self.assertFalse(tx['execution_authorized'])

    def test_accepted_original_may_precede_later_payout_record(self):
        doc, raw = scoped()
        doc['joint_batch']['recorded_on'] = '2026-12-02'
        tx = assess(doc, raw)
        self.assertEqual(tx['batch_scope_reconciliation']['status'], 'DECLARED_BATCH_SCOPE_COMPARISON_ONLY')
        self.assertEqual(tx['batch_scope_reconciliation']['funded_unit_count'], 2)
        self.assertFalse(tx['cash_reconciliation']['actual_cash_verified'])
        self.assertFalse(tx['execution_authorized'])


if __name__ == '__main__':
    unittest.main()
