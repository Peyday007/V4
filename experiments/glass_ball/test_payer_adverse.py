"""Controlled payer liability exposure, not actual rejection/refund receipts."""
import copy, os, unittest
from decimal import Decimal as D
from pathlib import Path
from test_payer_fixed_pilot import p,g,audit,fixed,ADVANCE,DIRECT,BORNE
from test_payer_receipt_binding import case,held
from test_payer_owner_time import objective,labor
from test_fixed_pilot_design import design
from test_plan_integration import invoke
SCOPE="FIXED_NONPREPAID_PAYER_FULL_REJECTION_OR_FULL_POSTCLEARANCE_FEE_REFUND"

def adverse(**kw):
    return dict(dict(scope=SCOPE,max_additional_rejection_cost_per_booked_unit=3,
        rejection_resolution_days_after_acceptance_due=1,
        max_additional_refund_cost_per_refunded_unit=2,
        refund_due_days_after_late_fee_clearance=1),**kw)
def q(route=ADVANCE,**kw):
    r=p(route,pilot_design_contract=design(max_committed_expense='332.50',observation_cutoff_day=7,review_day=7),
        payer_adverse_contract=adverse());r.update(kw);return r
def o(**kw):return g(preproof_cap='332.50')|kw

class PayerAdverse(unittest.TestCase):
    def test_rejected_and_refunded_distinct_dates_and_principal(self):
        a=fixed(q(),o());v=a['adverse_liability_audit']
        # Cost 2 + vendor advance 8.25 + remedy 3; no fee earned.
        self.assertEqual(D(v['all_rejected']['gross_outflow']),D('142.50'))
        self.assertEqual(D(v['all_rejected']['net_cash']),D('-142.50'))
        self.assertEqual(D(v['all_rejected']['principal_outstanding']),D('82.50'))
        # 10 attempted + 10 * (2 + 8.25 + full fee refund 20 + added fee 2).
        self.assertEqual(D(v['all_fee_refunded']['gross_outflow']),D('332.50'))
        self.assertEqual(D(v['all_fee_refunded']['gross_own_fee_collected']),200)
        self.assertEqual(D(v['all_fee_refunded']['own_fee_refunded']),200)
        self.assertEqual(D(v['all_fee_refunded']['net_cash']),D('-132.50'))
        self.assertEqual(D(v['all_fee_refunded']['retained_own_fee']),0)
        self.assertEqual(D(a['maximum_all_outcome_commitment']),D('332.50'))
        self.assertEqual(v['cohort_rows'][-1]['rejection_resolution_day'],3)
        self.assertEqual(v['cohort_rows'][-1]['refund_due_day'],6)
        self.assertTrue(v['pilot_exposure_fits']);self.assertTrue(a['fits'])
        self.assertIsNotNone(a['joined_threshold_path'])
        self.assertFalse(a['joined_threshold_path']['adverse_stop_policy']['scale_authorized'])
        self.assertFalse(v['execution_authorized']);self.assertFalse(v['scale_authorized'])
    def test_gross_not_netted_and_cutoff_failures(self):
        for gg,pp,reason in (
            (o(starting_cash='332.49'),q(),'ALL_CONVERSION_CASH_BACKING_WITHOUT_RECEIPTS'),
            (o(preproof_cap='332.49'),q(),'ALL_CONVERSION_COMMITMENT_CAP'),
            (o(),q(payer_adverse_contract=adverse(refund_due_days_after_late_fee_clearance=3)),
             'CUTOFF_CENSORS_ADVERSE_REMEDY_OR_REFUND'),
            (o(),q(payer_adverse_contract=adverse(rejection_resolution_days_after_acceptance_due=7)),
             'CUTOFF_CENSORS_ADVERSE_REMEDY_OR_REFUND')):
            with self.subTest(reason=reason):
                a=fixed(pp,gg);self.assertIn(reason,a['failures']);self.assertFalse(a['adverse_liability_audit']['pilot_exposure_fits'])
    def test_nonadvance_principal_not_invented_and_vendor_direct_outside(self):
        direct=fixed(q(DIRECT),o())['adverse_liability_audit']
        borne=fixed(q(BORNE),o())['adverse_liability_audit']
        self.assertEqual(D(direct['all_rejected']['gross_outflow']),60)
        self.assertEqual(D(borne['all_rejected']['gross_outflow']),D('142.50'))
        self.assertEqual(D(direct['all_fee_refunded']['gross_outflow']),250)
        self.assertEqual(D(borne['all_fee_refunded']['principal_outstanding']),0)
    def test_unknown_and_mixed_contracts_fail_closed(self):
        for pp in (q(payer_adverse_contract={}),q(payer_adverse_contract=adverse(max_additional_rejection_cost_per_booked_unit=None)),
                   q(payer_adverse_contract=adverse(max_additional_refund_cost_per_refunded_unit=-1)),
                   q(customer_prepay=True),q(owner_labor_contract=labor())):
            self.assertEqual(audit(pp,o())['verdict'],'INVALID')
        pp=q();pp.pop('pilot_design_contract')
        self.assertEqual(audit(pp,o())['verdict'],'INVALID')
        pp=q();pp.pop('payer_route_contract')
        self.assertEqual(audit(pp,o())['verdict'],'INVALID')
        a=fixed(q(payer_adverse_contract=adverse(max_additional_rejection_cost_per_booked_unit=0,max_additional_refund_cost_per_refunded_unit=0)),o())
        self.assertEqual(D(a['adverse_liability_audit']['all_rejected']['gross_outflow']),D('112.50'))
        self.assertFalse(a['adverse_liability_audit']['observations_verified'])
        self.assertEqual(audit(q(owner_labor_contract=labor()),objective())['verdict'],'INVALID')
    def test_liability_terms_bind_held_source_scope_no_dispatch(self):
        s,r,goal=case();r.update(payer_adverse_contract=adverse(),pilot_design_contract=q()['pilot_design_contract'])
        goal.update(preproof_cap='332.50')
        a=held(s,r,goal);r=copy.deepcopy(r);r['payer_adverse_contract']['max_additional_refund_cost_per_refunded_unit']=3
        b=held(s,r,goal)
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])
        self.assertNotEqual(a['cash_allocation_contract']['complex_local']['events']['price']['event_scope']['timing_terms_sha256'],
                            b['cash_allocation_contract']['complex_local']['events']['price']['event_scope']['timing_terms_sha256'])
        self.assertIn('adverse_obligation_scope',a['cash_allocation_contract']['complex_local']['unresolved_events'])
        self.assertFalse(a['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_ledger_never_promoted(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[q()],o())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
