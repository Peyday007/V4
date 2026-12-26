"""Gross-unit cash and escrow comparisons on exact recovered role lines.
All individual events are controlled; the original campaign aggregate is real.
"""
import unittest
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_role_clock import controlled, checked, diagnostic_only, role

def cash(result):return result['cash_reconciliation']

def batch(f):
    doc,raw=controlled(f);scope=doc['cohort_scope']
    scope['model_mode']='joint_batch'
    scope['stage_timing_terms'].update({'batch_contract.payout_contract.post_acceptance_payout_days':1,
                                       'batch_contract.refund_days':2,'customer_prepay':True})
    doc['transaction_events'][-1].update(role='BATCH_PAYOUT',cash_class='UNRESTRICTED_BATCH_CASH',amount='900')
    doc['transaction_events'].append(role('dep-0','RESTRICTED_DEPOSIT','2026-12-04',amount='900',
                                          cash_class='RESTRICTED_CUSTOMER_FUNDS'))
    return doc,raw

class RoleCash(unittest.TestCase):
    def test_both_current_routes_detect_low_collection_despite_exact_clock_and_line(self):
        for fit in (False,True):
            f=fixture(fit,collection_days=5);doc,raw=controlled(f)
            old=checked(f,doc,raw)
            self.assertEqual(old['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
            r=cash(old);self.assertEqual(r['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
            self.assertEqual(r['amount_checks'][0]['expected_gross'],'900')
            self.assertEqual(r['amount_checks'][0]['declared_gross'],'100')
            self.assertFalse(r['execution_authorized']);self.assertFalse(r['actual_cash_verified'])
            doc['transaction_events'][-1]['amount']='900'
            r=cash(checked(f,doc,raw))
            self.assertEqual(r['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
            self.assertFalse(r['actual_cash_verified'])
    def test_unmatched_original_amount_cannot_run_cash_diagnostic(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        for kwargs in (dict(wrong_raw=ACTUAL_AGGREGATE),dict(mutate=lambda rows:rows[-1].update(amount='900'))):
            r=cash(checked(f,doc,raw,**kwargs))
            self.assertEqual(r['status'],'HOLD_ROLE_RECEIPTS_OR_SCOPE_UNRESOLVED')
            self.assertFalse(r['amount_checks'])
    def test_batch_deposit_is_not_earned_twice_and_missing_or_partial_deposit_held(self):
        f=fixture(collection_days=5);doc,raw=batch(f)
        r=cash(diagnostic_only(doc,raw))
        self.assertEqual(r['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertEqual([x['role'] for x in r['amount_checks']],['RESTRICTED_DEPOSIT','BATCH_PAYOUT'])
        self.assertEqual(r['batch_unit_dispositions'][0]['disposition'],'PAYOUT_RELEASE_OF_SAME_DECLARED_DEPOSIT_ONLY')
        self.assertFalse(r['actual_cash_verified'])
        doc['transaction_events'][-1]['amount']='400'
        r=cash(diagnostic_only(doc,raw));self.assertEqual(r['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        self.assertTrue(any(x['code']=='BATCH_PAYOUT_AMOUNT_DIFFERS_FROM_DEPOSIT' for x in r['issues']))
        self.assertEqual(r['batch_unit_dispositions'][0]['disposition'],'AMOUNT_OR_ORDER_UNRESOLVED')
        doc['transaction_events'].pop()
        r=cash(diagnostic_only(doc,raw));self.assertEqual(r['status'],'HOLD_CASH_ROLE_INCOMPLETE')
    def test_payout_and_cancel_same_unit_never_both_green(self):
        f=fixture(collection_days=5);doc,raw=batch(f)
        doc['transaction_events'].append(role('cancel-0','FULL_BATCH_CANCELLATION','2026-12-07'))
        r=cash(diagnostic_only(doc,raw))
        self.assertEqual(r['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        self.assertTrue(any(x['code']=='BATCH_PAYOUT_AND_CANCELLATION_OR_REFUND' for x in r['issues']))
    def test_route_fee_and_principal_separate_exact_declared_legs(self):
        f=fixture(collection_days=5);doc,raw=controlled(f);sc=doc['cohort_scope'];sc['model_mode']='payer_route_one_off'
        sc['stage_timing_terms'].update({'payer_route_contract.route':'COORDINATOR_ADVANCES_REIMBURSED',
            'payer_route_contract.reimbursement_lag_days':2,'payer_route_contract.vendor_amount_per_sale':'8.25'})
        doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE',amount='900')
        doc['transaction_events'] += [role('advance-0','VENDOR_ADVANCE','2026-12-03',amount='8.25',cash_class='OPERATOR_PRINCIPAL_DISBURSEMENT'),
            role('principal-0','PRINCIPAL_REIMBURSEMENT','2026-12-05',amount='8.25',cash_class='PRINCIPAL_RECOVERY')]
        r=cash(diagnostic_only(doc,raw));self.assertEqual(r['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertEqual([x['role'] for x in r['amount_checks']],['FEE_CLEARANCE','VENDOR_ADVANCE','PRINCIPAL_REIMBURSEMENT'])
        doc['transaction_events'][-3]['amount']='908.25'
        r=cash(diagnostic_only(doc,raw));self.assertEqual(r['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        doc['transaction_events'][-3]['amount']='900';doc['transaction_events'][-1]['amount']='8'
        r=cash(diagnostic_only(doc,raw));self.assertEqual(r['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
    def test_multiple_partial_legs_are_held_not_summed(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        doc['transaction_events'][-1]['amount']='400'
        doc['transaction_events'].append(role('clear-other','SALE_CLEARANCE','2026-12-07',amount='500',cash_class='UNRESTRICTED_SALE_CASH'))
        r=cash(checked(f,doc,raw));self.assertEqual(r['status'],'HOLD_ROLE_RECEIPTS_OR_SCOPE_UNRESOLVED')
        self.assertFalse(r['amount_checks'])

    def test_full_gross_cancelled_batch_refund_and_shortfall(self):
        import json
        from test_acquisition_event_lineage import encode
        f=fixture(collection_days=5);doc,raw=batch(f)
        doc['prospects'][0].update(accepted=None,cleared=None,refund=dict(id='refund-0',on='2026-12-07',recorded_on='2026-12-07'))
        doc['occurrence_receipts']=[r for r in doc['occurrence_receipts'] if r['event_id'] not in ('accept-0','clear-0')]
        orig=next(json.loads(line) for line in raw.splitlines() if json.loads(line).get('event_id')=='paid-0')
        new=dict(orig,stage='refund',event_id='refund-0',on='2026-12-07',recorded_on='2026-12-07')
        raw+=encode(new)+b'\n'
        doc['occurrence_receipts'].append(dict(event_id='refund-0',receipt=doc['occurrence_receipts'][0]['receipt'],
                                               line_locator=f'lines:{len(raw.splitlines())}-{len(raw.splitlines())}'))
        doc['transaction_events']=[r for r in doc['transaction_events'] if r['event_id'] not in ('accept-0','clear-0','commit-0')]
        doc['transaction_events'] += [role('cancel-0','FULL_BATCH_CANCELLATION','2026-12-05'),
                                      role('refund-0','REFUND','2026-12-07',amount='900',cash_class='CUSTOMER_REFUND')]
        r=cash(diagnostic_only(doc,raw))
        self.assertEqual(r['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertEqual(r['batch_unit_dispositions'][0]['disposition'],'REFUND_OF_SAME_DECLARED_DEPOSIT_ONLY')
        doc['transaction_events'][-1]['amount']='800'
        r=cash(diagnostic_only(doc,raw))
        self.assertEqual(r['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        self.assertTrue(any(x['code']=='BATCH_REFUND_AMOUNT_DIFFERS_FROM_DEPOSIT' for x in r['issues']))
        doc['transaction_events'][-1]['amount']='900';doc['transaction_events'][-2].update(role='UNIT_CANCELLATION_AT_CUTOFF')
        self.assertEqual(cash(diagnostic_only(doc,raw))['status'],'HOLD_CASH_ROLE_INCOMPLETE')
        doc['cohort_scope']['stage_timing_terms']['batch_contract.partial_refund_contract.partial_refund_days']=2
        r=cash(diagnostic_only(doc,raw))
        self.assertEqual(r['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')

    def test_direct_vendor_and_borne_cost_never_treated_as_same_cash_role(self):
        for route,kind,cls in [('BUYER_PAYS_VENDOR_DIRECT','DIRECT_VENDOR_PAYMENT','OUTSIDE_OPERATOR_CASH'),
                               ('COORDINATOR_BEAR_UNREIMBURSED','VENDOR_EXPENSE','OPERATOR_EXPENSE')]:
            f=fixture(collection_days=5);doc,raw=controlled(f);sc=doc['cohort_scope'];sc['model_mode']='payer_route_one_off'
            sc['stage_timing_terms'].update({'payer_route_contract.route':route,'payer_route_contract.vendor_amount_per_sale':'8.25'})
            doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE',amount='900')
            self.assertEqual(cash(diagnostic_only(doc,raw))['status'],'HOLD_CASH_ROLE_INCOMPLETE')
            doc['transaction_events'].append(role('vendor-0',kind,'2026-12-04',amount='8.25',cash_class=cls))
            r=cash(diagnostic_only(doc,raw));self.assertEqual(r['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
            self.assertEqual(r['amount_checks'][-1]['cash_class'],cls)
            doc['transaction_events'][-1].update(role=('VENDOR_EXPENSE' if kind=='DIRECT_VENDOR_PAYMENT' else 'DIRECT_VENDOR_PAYMENT'),
                                                 cash_class=('OPERATOR_EXPENSE' if kind=='DIRECT_VENDOR_PAYMENT' else 'OUTSIDE_OPERATOR_CASH'))
            self.assertEqual(cash(diagnostic_only(doc,raw))['status'],'HOLD_DECLARED_CASH_DISCREPANCY')

    def test_recurring_amount_matches_period_not_entire_subscription(self):
        f=fixture(collection_days=5);doc,raw=controlled(f);sc=doc['cohort_scope'];sc['model_mode']='recurring_initial_cohort'
        sc['stage_timing_terms']['recurring_contract.periods']=[dict(id='initial',acceptance_lag_days=1),dict(id='renew1',acceptance_lag_days=2)]
        for e in doc['transaction_events']:e['period_id']='initial'
        doc['transaction_events'][-1]['amount']='900'
        r=cash(diagnostic_only(doc,raw));self.assertEqual(r['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertEqual(r['amount_checks'][0]['period_id'],'initial')
        doc['transaction_events'][-1]['amount']='1800'
        self.assertEqual(cash(diagnostic_only(doc,raw))['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
