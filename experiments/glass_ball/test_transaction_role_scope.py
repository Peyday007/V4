"""Scope/cash-clock regression on controlled role lines; actual aggregate negative.
No genuine sale, supplier quote, independent reviewer, or commercial approval.
"""
import unittest
from test_whole_plan_ready import complete_inputs
from test_whole_plan_recovery import case, projection, ACTUAL_AGGREGATE
from test_acquisition_cohort_bytes import fixture
from test_acquisition_role_clock import controlled, checked, role, diagnostic_only, bind_roles
from test_acquisition_role_cash import batch
from test_acquisition_event_lineage import encode

EXTRA_ROLES=(
    ('VENDOR_ADVANCE','OPERATOR_PRINCIPAL_DISBURSEMENT'),
    ('VENDOR_EXPENSE','OPERATOR_EXPENSE'),
    ('DIRECT_VENDOR_PAYMENT','OUTSIDE_OPERATOR_CASH'),
)

class TransactionRoleScope(unittest.TestCase):
    def test_unmodeled_money_leg_blocks_full_whole_objective_request(self):
        for kind,cls in EXTRA_ROLES:
            with self.subTest(role=kind):
                f,doc,_,original=complete_inputs()
                # Reuse the exact controlled occurrence/availability bytes,
                # add a separate $2,000 role, and bind every role line anew.
                raw=b'\n'.join(original.splitlines()[:-len(doc['transaction_events'])])+b'\n'
                doc['transaction_events'].append(role('extra-vendor',kind,'2026-12-02',
                    amount='2000',cash_class=cls,transaction_id='txn-0',
                    buyer_id='controlled-buyer-0',paid_id='paid-0'))
                src,raw=bind_roles(doc,raw)
                run,manifest=case(f,encode(doc),(src,raw),all_receipts=True)
                out=run(manifest,whole_request=True,whole_task=True)
                current=out['current_result'];b,q=projection(current)
                self.assertEqual(b['matched_count'],b['required_count'])
                tx=b['acquisition_cohort_arithmetic']['transaction_role_timing']
                self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
                self.assertIn('UNMODELED_TRANSACTION_ROLE:'+kind,tx['role_discrepancies'])
                self.assertEqual(tx['cash_reconciliation']['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
                self.assertIn('UNMODELED_TRANSACTION_ROLE:'+kind,[x['code'] for x in tx['cash_reconciliation']['issues']])
                self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
                self.assertIsNone(out['whole_review_request']);self.assertIsNone(out['whole_review_task'])
                self.assertIsNone(current['gb2_integration']['selected_plan'])
                self.assertFalse(out['execution_authorized'])

    def test_supplier_commitment_before_booking_not_applied_as_booking_funded(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        doc['transaction_events'][2].update(on='2026-12-02',recorded_on='2026-12-02')
        tx=checked(f,doc,raw)
        self.assertEqual(tx['lineage']['matched_count'],5)
        self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertIn('CHRONOLOGY:BOOKING>SUPPLIER_COMMITMENT',tx['role_discrepancies'])

    def test_batch_commitment_before_deposit_and_unmapped_vendor_leg(self):
        f=fixture(collection_days=5)
        doc,raw=batch(f)
        doc['transaction_events'][2].update(on='2026-12-03',recorded_on='2026-12-03')
        tx=diagnostic_only(doc,raw)
        self.assertIn('CHRONOLOGY:RESTRICTED_DEPOSIT>SUPPLIER_COMMITMENT',tx['role_discrepancies'])
        doc,raw=batch(f)
        doc['transaction_events'].append(role('foreign-expense','VENDOR_EXPENSE','2026-12-04',
                                  amount='2000',cash_class='OPERATOR_EXPENSE'))
        tx=diagnostic_only(doc,raw)
        self.assertIn('UNMODELED_TRANSACTION_ROLE:VENDOR_EXPENSE',tx['role_discrepancies'])
        self.assertEqual(tx['cash_reconciliation']['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        self.assertEqual(tx['cash_reconciliation']['batch_unit_dispositions'][0]['disposition'],'AMOUNT_OR_ORDER_UNRESOLVED')

    def test_recurring_extra_principal_and_prior_commitment_hold(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        doc['cohort_scope']['model_mode']='recurring_initial_cohort'
        doc['cohort_scope']['stage_timing_terms']['recurring_contract.periods']=[
            dict(id='initial',acceptance_lag_days=3)]
        for e in doc['transaction_events']:e['period_id']='initial'
        doc['transaction_events'][2].update(on='2026-12-02',recorded_on='2026-12-02')
        doc['transaction_events'].append(role('foreign-advance','VENDOR_ADVANCE','2026-12-04',
                                  amount='2000',cash_class='OPERATOR_PRINCIPAL_DISBURSEMENT',period_id='initial'))
        tx=diagnostic_only(doc,raw)
        self.assertIn('CHRONOLOGY:BOOKING>SUPPLIER_COMMITMENT',tx['role_discrepancies'])
        self.assertIn('UNMODELED_TRANSACTION_ROLE:VENDOR_ADVANCE',tx['role_discrepancies'])
        self.assertEqual(tx['cash_reconciliation']['status'],'HOLD_DECLARED_CASH_DISCREPANCY')

    def test_advance_before_booking_is_different_cash_clock(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        scope=doc['cohort_scope'];scope['model_mode']='payer_route_one_off'
        scope['stage_timing_terms'].update({'payer_route_contract.route':'COORDINATOR_ADVANCES_REIMBURSED',
            'payer_route_contract.reimbursement_lag_days':2,'payer_route_contract.vendor_amount_per_sale':'8.25'})
        doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE',amount='900')
        doc['transaction_events'] += [role('advance-0','VENDOR_ADVANCE','2026-12-03',amount='8.25',
                cash_class='OPERATOR_PRINCIPAL_DISBURSEMENT'),
            role('principal-0','PRINCIPAL_REIMBURSEMENT','2026-12-05',amount='8.25',cash_class='PRINCIPAL_RECOVERY')]
        ok=diagnostic_only(doc,raw)
        self.assertEqual(ok['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual(ok['cash_reconciliation']['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        doc['transaction_events'][-2].update(on='2026-12-02',recorded_on='2026-12-02')
        wrong=diagnostic_only(doc,raw)
        self.assertEqual(wrong['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertIn('CHRONOLOGY:BOOKING>VENDOR_ADVANCE',wrong['role_discrepancies'])
        self.assertFalse(wrong['execution_authorized'])

    def test_real_aggregate_still_not_transaction_evidence(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        tx=checked(f,doc,raw,wrong_raw=ACTUAL_AGGREGATE)
        self.assertEqual(tx['status'],'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED')
        self.assertFalse(tx['timing_verified'])
        self.assertFalse(tx['execution_authorized'])

if __name__=='__main__':unittest.main()
