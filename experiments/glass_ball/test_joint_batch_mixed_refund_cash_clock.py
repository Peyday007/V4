"""Controlled cash simulation, never actual paid refunds; compare distinct contractual clocks."""
import unittest
from decimal import Decimal as D
import test_fixed_batch_pilot as fixed_batch

class JointBatchMixedRefundCashClock(unittest.TestCase):
    def scenario(self,partial_days,deadline,refund_days=1):
        h=fixed_batch.FixedBatchPilotTest()
        p=h.terms();p.pop('pilot_design_contract')
        p['batch_contract']['partial_refund_contract']['partial_refund_days']=partial_days
        p['batch_contract']['refund_days']=refund_days
        return h.audit(p,cap=500,preproof_cap=500,starting_cash=500,deadline_days=deadline)['conditional_batch_audit']['delivery_rejection_no_proof_release']

    def events(self,r):
        return [(e['day'],e['action'],e['refunded_units']) for e in r['events']
                if e['action'] in ('PARTIAL_REFUND','FULL_REFUND')]

    def reconcile(self,r):
        self.assertFalse(r['execution_authorized'])
        self.assertEqual(D(r['collected_cash']),0)
        self.assertEqual([e['day'] for e in r['events']],sorted(e['day'] for e in r['events']))
        for e in r['events']:
            self.assertEqual(D(e['raw_cleared_deposits']),D(e['refunds_paid'])+D(e['outstanding_refundable_cash']))
            self.assertGreaterEqual(D(e['available_cash_after_all_reserves']),0)
        self.assertEqual(sum(e['action']=='COMMIT_BATCH' for e in r['events']),1)

    def test_rejection_due_before_cutoff_member_due_and_horizon_censors_only_that_member(self):
        r=self.scenario(5,6)
        self.assertEqual(r['paid_units'],6)
        self.assertEqual(self.events(r),[(6,'FULL_REFUND',5)])
        self.assertEqual(r['terminal_status'],'REJECTED_DELIVERY_REFUND_OUTSTANDING')
        self.assertEqual(D(r['outstanding_refundable_cash']),100)
        self.assertEqual(D(r['refund_fee_reserve']),2)
        self.assertEqual(D(r['refund_fee_spend']),10)
        self.reconcile(r)
        r=self.scenario(5,8)
        self.assertEqual(self.events(r),[(6,'FULL_REFUND',5),(8,'PARTIAL_REFUND',6)])
        self.assertEqual(r['terminal_status'],'REJECTED_DELIVERY_REFUNDED')
        self.assertEqual(D(r['refund_fee_reserve']),0)
        self.assertEqual(D(r['refund_fee_spend']),12)
        self.reconcile(r)

    def test_partial_before_rejection_or_same_day_separate_refunds(self):
        for partial,expected in [(1,[(4,'PARTIAL_REFUND',1),(6,'FULL_REFUND',6)]),
                                 (3,[(6,'PARTIAL_REFUND',1),(6,'FULL_REFUND',6)])]:
            with self.subTest(partial=partial):
                r=self.scenario(partial,8)
                self.assertEqual(self.events(r),expected)
                self.assertEqual(D(r['refund_fee_spend']),12)
                self.reconcile(r)

    def test_partial_paid_while_rejection_refund_is_censored(self):
        r=self.scenario(3,6,refund_days=3)
        self.assertEqual(self.events(r),[(6,'PARTIAL_REFUND',1)])
        self.assertEqual(D(r['outstanding_refundable_cash']),500)
        self.assertEqual(D(r['refund_fee_reserve']),10)
        self.assertEqual(r['terminal_status'],'REJECTED_DELIVERY_REFUND_OUTSTANDING')
        self.reconcile(r)

    def test_fixed_pilot_includes_declared_mixed_rejection_under_delayed_dates(self):
        h=fixed_batch.FixedBatchPilotTest();p=h.terms()
        p['batch_contract']['partial_refund_contract']['partial_refund_days']=4
        p['pilot_design_contract'].update(observation_cutoff_day=8,review_day=9)
        a=h.audit(p)['conditional_batch_pilot_audit']
        self.assertTrue(a['fits'])
        full=a['scenarios']['delivery_rejection_after_commitment']
        r=a['scenarios']['mixed_cutoff_cancellation_and_delivery_rejection']
        self.assertEqual(self.events(full),[(7,'FULL_REFUND',6)])
        self.assertEqual(self.events(r),[(7,'FULL_REFUND',5),(8,'PARTIAL_REFUND',6)])
        self.assertEqual((r['paid_units'],r['refunded_units'],r['fulfilled_units']),(6,6,0))
        self.assertEqual(D(r['refund_fee_spend']),12)
        self.reconcile(r)
        # Still a hypothetical fixed pilot, not an execution grant.
        self.assertFalse(a['execution_authorized'])

if __name__=='__main__':unittest.main()
