"""Controlled date-bin tail regressions; actual aggregate is a negative control."""
import unittest
from test_acquisition_cohort_bytes import fixture,export,audit,event,recover,ACTUAL_AGGREGATE
from acquisition_cohort import audit_export

class StageTiming(unittest.TestCase):
    def test_real_aggregate_never_creates_paid_or_clearance_dates(self):
        x=recover(fixture(),ACTUAL_AGGREGATE)
        self.assertEqual(x['status'],'HOLD_NO_MATCHED_TYPED_COHORT')
        self.assertNotIn('stage_timing',x)
    def test_same_rate_but_observed_late_clearance(self):
        for fit in (False,True):
            f=fixture(fit,collection_days=5);doc=export(f[4],f[5])
            doc['prospects'][0]['cleared']=event('clear-0','2026-12-12')
            x=audit(f,doc);s=x['stage_timing']
            self.assertEqual(x['status'],'POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY')
            self.assertEqual(s['status'],'HOLD_DECLARED_STAGE_TIMING_DISCREPANCY')
            self.assertEqual(s['paid_to_cleared']['late_observed'],1)
            self.assertEqual(s['paid_to_cleared']['max_observed_days'],8)
            self.assertFalse(s['timing_verified'])
            self.assertFalse(x['execution_authorized'])
    def test_overdue_unrecorded_distinguished_from_asof_censored(self):
        f=fixture(collection_days=5);doc=export(f[4],f[5])
        row=doc['prospects'][0];row.update(accepted=None,cleared=None)
        s=audit(f,doc)['stage_timing']
        self.assertEqual(s['paid_to_cleared']['unrecorded_past_bound'],1)
        self.assertEqual(s['paid_to_accepted']['unrecorded'],1)
        self.assertIsNone(s['paid_to_accepted']['unrecorded_past_bound'])
        self.assertEqual(s['status'],'HOLD_UNRESOLVED_STAGE_TAILS')
        doc['first_contact_on']=doc['last_contact_on']='2026-12-17'
        for i,r in enumerate(doc['prospects']):
            r['contact']=event('new-contact-'+str(i),'2026-12-17')
            if r['reply']:r['reply']=event('new-reply-'+str(i),'2026-12-18')
        row['paid']=event('new-paid','2026-12-19')
        s=audit(f,doc)['stage_timing']
        self.assertEqual(s['paid_to_cleared']['unrecorded_past_bound'],0)
        self.assertEqual(s['paid_to_cleared']['unrecorded_at_or_before_bound'],1)
    def test_refund_does_not_manufacture_acceptance_clearance_or_cancellation(self):
        f=fixture(collection_days=5);doc=export(f[4],f[5])
        row=doc['prospects'][0];row.update(accepted=None,cleared=None,refund=event('refund-0','2026-12-09'))
        s=audit(f,doc)['stage_timing']
        self.assertEqual(s['status'],'HOLD_DECLARED_REFUND_RECONCILIATION')
        self.assertEqual(s['paid_to_refund']['observed_count'],1)
        self.assertEqual(s['paid_to_cleared']['unrecorded_with_refund'],1)
        self.assertEqual(s['paid_to_cleared']['unrecorded_past_bound'],0)
        self.assertEqual(s['paid_to_accepted']['observed_count'],0)
    def test_unmapped_batch_cash_role_never_uses_deposit_clock_as_payout(self):
        f=fixture(collection_days=5);doc=export(f[4],f[5]);scope=doc['cohort_scope']
        scope['model_mode']='joint_batch'
        doc['prospects'][0]['cleared']=event('clear-0','2026-12-20')
        s=audit_export(doc,scope)['stage_timing']
        self.assertIsNone(s['paid_to_cleared']['bound_days'])
        self.assertIsNone(s['paid_to_cleared']['late_observed'])
        self.assertEqual(s['status'],'HOLD_STAGE_CLOCK_MAPPING_UNPROVEN')
    def test_simple_timely_pair_not_proof_of_booking_to_clearance_or_fulfillment(self):
        f=fixture(collection_days=5);doc=export(f[4],f[5]);s=audit(f,doc)['stage_timing']
        self.assertEqual(s['paid_to_cleared']['max_observed_days'],2)
        self.assertEqual(s['paid_to_cleared']['late_observed'],0)
        self.assertEqual(s['status'],'HOLD_STAGE_CLOCK_MAPPING_UNPROVEN')
        self.assertFalse(s['timing_verified'])
    def test_prepay_order_preserved_and_not_assumed_acceptance(self):
        f=fixture(collection_days=5);doc=export(f[4],f[5])
        doc['prospects'][0]['cleared']=event('clear-0','2026-12-04')
        s=audit(f,doc)['stage_timing']
        self.assertEqual(s['accepted_to_cleared']['before_anchor'],1)
        self.assertEqual(s['paid_to_accepted']['observed_count'],1)
        self.assertNotEqual(s['status'],'HOLD_DECLARED_STAGE_TIMING_DISCREPANCY')
    def test_independent_nonprepaid_delivery_uses_acceptance_clock_not_paid_clock(self):
        contract={
            'scope':'CASH_BACKED_SUPPLIER_COMMITMENT_THEN_ACCEPTED_SERVICE_THEN_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO',
            'acceptance_lag_days':3,'post_acceptance_clearance_days':2,'late_clearance_sensitivity_days':1}
        for fit in (False,True):
            f=fixture(fit,collection_days=5,delivery_contract=contract);doc=export(f[4],f[5])
            self.assertEqual(doc['cohort_scope']['stage_timing_terms']['delivery_contract'],contract)
            doc['prospects'][0]['cleared']=event('clear-0','2026-12-08')
            s=audit(f,doc)['stage_timing']
            self.assertIsNone(s['paid_to_cleared']['bound_days'])
            self.assertEqual(s['accepted_to_cleared']['bound_days'],2)
            self.assertEqual(s['accepted_to_cleared']['late_observed'],1)
            self.assertEqual(s['status'],'HOLD_DECLARED_STAGE_TIMING_DISCREPANCY')
            doc['prospects'][0]['cleared']=event('clear-0','2026-12-04')
            s=audit(f,doc)['stage_timing']
            self.assertEqual(s['accepted_to_cleared']['before_anchor'],1)
            self.assertEqual(s['status'],'HOLD_DECLARED_STAGE_TIMING_DISCREPANCY')
            doc['cohort_scope']['stage_timing_terms']['delivery_contract']['post_acceptance_clearance_days']=3
            self.assertEqual(audit(f,doc)['status'],'HOLD_INVALID_MATCHED_COHORT')
    def test_other_cash_roles_do_not_reuse_same_clock(self):
        f=fixture(collection_days=5);doc=export(f[4],f[5])
        for mode in ('recurring_initial_cohort','payer_route_one_off'):
            scope=doc['cohort_scope'];scope['model_mode']=mode
            doc['prospects'][0]['cleared']=event('clear-0','2026-12-22')
            s=audit_export(doc,scope)['stage_timing']
            self.assertIsNone(s['paid_to_cleared']['bound_days'])
            self.assertIsNone(s['accepted_to_cleared']['bound_days'])
            self.assertEqual(s['status'],'HOLD_STAGE_CLOCK_MAPPING_UNPROVEN')
    def test_modeled_timing_terms_are_bound_to_exact_current_scope(self):
        f=fixture(collection_days=5);scope=export(f[4],f[5])['cohort_scope']
        self.assertIn('customer_prepay',scope['stage_timing_terms'])
        self.assertEqual(scope['collection_days'],5)

if __name__=='__main__':unittest.main()
