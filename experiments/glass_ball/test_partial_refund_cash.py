"""Explicit hypothetical partial refund scenarios on actual batch arithmetic."""
import json, os, unittest
from decimal import Decimal as D
from pathlib import Path
import test_batch_cash
from test_structural import GOAL
from test_plan_integration import invoke
from plan_integration import source_term_manifest

SCOPE='FULL_GROSS_REFUND_ON_CANCELLED_UNITS_NO_POST_DELIVERY_CLAIMS_IN_SCENARIO'

class PartialRefundCash(unittest.TestCase):
    def audit(self, count=2, lag=1, fee=2, minimum=4, target=130, preproof=100):
        t=test_batch_cash.BatchCashTest()
        p=t.terms(minimum_paid_units=minimum)
        p['batch_contract']['partial_refund_contract']={
            'scope':SCOPE,'cancelled_paid_units_at_cutoff':count,
            'partial_refund_days':lag,'refund_fee_per_unit':fee}
        g=dict(GOAL,target=target,cap=400,preproof_cap=preproof,starting_cash=400,deadline_days=6)
        return t.audit(p,g)
    def test_partial_refund_before_delivery_changes_threshold_cost_and_earnings(self):
        a=self.audit()
        q=a['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(q['terminal_status'],'COMPLETED')
        self.assertEqual(q['paid_units'],6)
        self.assertEqual(q['fulfilled_units'],4)
        self.assertEqual(D(q['refunds_paid']),200)
        self.assertEqual(D(q['collected_cash']),400)
        self.assertEqual(D(q['total_spend']),264)
        self.assertEqual(D(q['net_cash']),136)
        self.assertEqual(D(q['refund_fee_reserve']),0)
        self.assertTrue(q['meets_target'])
        for e in q['events']:
            self.assertEqual(D(e['raw_cleared_deposits']),D(e['earned_cash'])+D(e['refunds_paid'])+D(e['outstanding_refundable_cash']))
            self.assertLessEqual(D(e['committed_spend'])+D(e['refund_fee_reserve']),D(400))
            self.assertGreaterEqual(D(e['available_cash_after_all_reserves']),0)
        self.assertFalse(a['execution_authorized'])
    def test_refunds_reduce_minimum_and_cancellation_refunds_all_once(self):
        q=self.audit(minimum=5)['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(q['terminal_status'],'CANCELLED_MINIMUM_PAID_UNITS')
        self.assertEqual(q['fulfilled_units'],0)
        self.assertEqual(D(q['refunds_paid']),600)
        self.assertEqual(D(q['refund_fee_spend']),12)
        self.assertEqual(D(q['net_cash']),-52)
    def test_late_partial_refund_stays_segregated_fee_reserved_no_false_target(self):
        q=self.audit(lag=5,target=138)['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(D(q['collected_cash']),400)
        self.assertEqual(D(q['outstanding_refundable_cash']),200)
        self.assertEqual(D(q['refund_fee_reserve']),4)
        self.assertEqual(D(q['net_cash']),140)
        self.assertEqual(D(q['net_cash_after_pending_refund_fees']),136)
        self.assertFalse(q['meets_target'])
    def test_refund_fee_cash_risk_reserved_before_accepting_orders(self):
        q=self.audit(preproof=40)['conditional_batch_audit']['no_proof_release']
        self.assertEqual(q['paid_units'],4)
        self.assertEqual(D(q['net_cash']),-38)
        self.assertTrue(all(D(e['committed_spend'])+D(e['refund_fee_reserve'])<=40 for e in q['events']))
        self.assertTrue(all(D(e['available_cash_after_all_reserves'])>=0 for e in q['events']))
    def test_excess_cancellations_or_unsupported_terms_do_not_invent_refunds(self):
        q=self.audit(count=6,preproof=40)['conditional_batch_audit']['no_proof_release']
        self.assertEqual(q['terminal_status'],'CANCELLED_REFUND_COUNT_EXCEEDS_PAID_UNITS')
        self.assertEqual(q['refunded_units'],4)
        self.assertEqual(D(q['refunds_paid']),400)
        t=test_batch_cash.BatchCashTest()
        p=t.terms()
        p['batch_contract']['partial_refund_contract']={
            'scope':SCOPE,'cancelled_paid_units_at_cutoff':1,
            'partial_refund_days':1,'refund_fee_per_unit':2,
            'post_delivery_chargeback_rate':.1}
        a=t.audit(p)
        self.assertEqual(a['verdict'],'INVALID')
        self.assertNotIn('conditional_batch_audit',a)
    def test_accepted_delivery_is_not_a_processor_payout(self):
        t=test_batch_cash.BatchCashTest()
        p=t.terms()
        p['batch_contract']['payout_contract']={
            'scope':'CONFIRMED_CASH_BACKED_ESCROW_RELEASE_AFTER_ACCEPTANCE',
            'post_acceptance_payout_days':2}
        g=dict(GOAL,target=300,cap=400,preproof_cap=100,starting_cash=400,deadline_days=6)
        a=t.audit(p,g)
        q=a['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(q['terminal_status'],'COMPLETED_AWAITING_PAYOUT')
        self.assertEqual(q['fulfilled_units'],6)
        self.assertEqual(D(q['earned_but_unpaid_cash']),600)
        self.assertEqual(D(q['collected_cash']),0)
        self.assertIsNone(q['first_target_day'])
        self.assertFalse(q['meets_target'])
        self.assertFalse(a['execution_authorized'])
        g['deadline_days']=7
        a=t.audit(p,g)
        q=a['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(q['terminal_status'],'COMPLETED')
        self.assertEqual(D(q['earned_but_unpaid_cash']),0)
        self.assertEqual(D(q['collected_cash']),600)
        self.assertEqual(q['first_target_day'],7)
        self.assertTrue(q['meets_target'])
        self.assertEqual([e['day'] for e in q['events'] if e['action']=='PAYOUT_CLEARED'],[7])

    def test_partial_refund_and_payout_events_remain_distinct_in_chronological_order(self):
        t=test_batch_cash.BatchCashTest()
        p=t.terms()
        p['batch_contract']['partial_refund_contract']={
            'scope':SCOPE,'cancelled_paid_units_at_cutoff':2,'partial_refund_days':3,'refund_fee_per_unit':2}
        p['batch_contract']['payout_contract']={
            'scope':'CONFIRMED_CASH_BACKED_ESCROW_RELEASE_AFTER_ACCEPTANCE',
            'post_acceptance_payout_days':2}
        g=dict(GOAL,target=130,cap=400,preproof_cap=100,starting_cash=400,deadline_days=7)
        a=t.audit(p,g)
        q=a['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual([(e['day'],e['action']) for e in q['events'] if e['action'] in ('ACCEPTED_JOINT_DELIVERY','PARTIAL_REFUND','PAYOUT_CLEARED')],
                         [(5,'ACCEPTED_JOINT_DELIVERY'),(6,'PARTIAL_REFUND'),(7,'PAYOUT_CLEARED')])
        self.assertEqual(D(q['net_cash']),136)
        self.assertTrue(q['meets_target'])
        for e in q['events']:
            self.assertEqual(D(e['raw_cleared_deposits']),D(e['earned_cash'])+D(e['earned_but_unpaid_cash'])+D(e['refunds_paid'])+D(e['outstanding_refundable_cash']))

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_ticket_unknown_refund_payout_and_attendance_not_promoted(self):
        p=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=json.loads(p.read_text())['investigations']['dossiers']['prepaid_event_access'][-1]
        m=source_term_manifest(d['model'],d['result'],d['findings'])
        self.assertIn('refund_rate * ticket_price',m['original_formulas']['direct_costs'])
        self.assertIn('shelter_full_day_cost / expected_attendance',m['original_formulas']['direct_costs'])
        for k in ('refund_rate','expected_attendance','payout_lag_days'):
            self.assertEqual(m['terms'][k]['source_state'],'UNRESOLVED_OR_UNCOMPUTED')
        self.assertIsNone(invoke(p)['gb2_integration']['selected_plan'])
