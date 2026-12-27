"""Controlled role-line fixtures; actual shared-mailing ledger remains negative."""
import json
import unittest
from test_whole_plan_ready import complete_inputs
from test_acquisition_role_clock import diagnostic_only, checked, controlled
from test_acquisition_role_cash import batch
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_event_lineage import encode
from test_acquisition_role_clock import role


def two_units():
    _,doc,_,raw=complete_inputs()
    doc['cohort_scope']['model_mode']='joint_batch'
    doc['cohort_scope']['stage_timing_terms'].update({
        'batch_contract.booking_cutoff_day':1,
        'batch_contract.fulfillment_days':1,
        'batch_contract.payout_contract.post_acceptance_payout_days':1,
        'batch_contract.refund_days':2,'customer_prepay':True})
    for event in doc['transaction_events']:
        if event['role']=='SALE_CLEARANCE':
            event.update(role='BATCH_PAYOUT',cash_class='UNRESTRICTED_BATCH_CASH')
    for i in range(2):
        doc['transaction_events'].append(role(f'dep-{i}','RESTRICTED_DEPOSIT','2026-12-02',
            amount='900',cash_class='RESTRICTED_CUSTOMER_FUNDS',buyer_id=f'controlled-buyer-{i}',
            transaction_id=f'txn-{i}',paid_id=f'paid-{i}'))
    # Rebind exact original typed lines, not the earlier one-off role bytes.
    raw=b'\n'.join(line for line in raw.splitlines()
        if json.loads(line)['protocol']!='gb1_acquisition_transaction_role_record_v1')+b'\n'
    return doc,raw


class JointBatchScopeIdentity(unittest.TestCase):
    def test_distinct_exact_units_do_not_establish_a_shared_batch(self):
        doc,raw=two_units()
        tx=diagnostic_only(doc,raw)
        self.assertEqual(tx['lineage']['matched_count'],12)
        self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertEqual(tx['cash_reconciliation']['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        gate=tx['batch_scope_reconciliation']
        self.assertEqual(gate['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertEqual(gate['declared_unit_count'],2)
        self.assertEqual(gate['declared_transaction_ids'],['txn-0','txn-1'])
        self.assertFalse(gate['shared_commitment_verified'])
        self.assertFalse(gate['funded_cutoff_verified'])
        self.assertFalse(gate['execution_authorized'])
        self.assertTrue(all(not c['discrepancy'] for c in tx['clock_checks']))
        self.assertEqual(len(tx['cash_reconciliation']['amount_checks']),4)
        self.assertTrue(all(not c['discrepancy'] for c in tx['cash_reconciliation']['amount_checks']))
        self.assertFalse(tx['cash_reconciliation']['actual_cash_verified'])

    def test_real_model_cutoff_is_not_proven_by_one_unit_either(self):
        f=fixture(collection_days=5);doc,raw=batch(f)
        doc['cohort_scope']['stage_timing_terms']['batch_contract.booking_cutoff_day']=3
        tx=diagnostic_only(doc,raw)
        self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertEqual(tx['batch_scope_reconciliation']['modeled_cutoff_day'],3)
        self.assertEqual(tx['batch_scope_reconciliation']['declared_unit_count'],1)
        self.assertFalse(tx['batch_scope_reconciliation']['funded_cutoff_verified'])

    def test_amount_and_temporal_errors_remain_visible_under_shared_scope_hold(self):
        doc,raw=two_units()
        doc['transaction_events'][-1]['amount']='450'
        doc['transaction_events'][-1].update(on='2026-12-04',recorded_on='2026-12-04')
        tx=diagnostic_only(doc,raw)
        self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertEqual(tx['cash_reconciliation']['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        self.assertEqual(tx['batch_scope_reconciliation']['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertTrue(any(x['discrepancy'] for x in tx['cash_reconciliation']['amount_checks']))

    def test_nested_unresolved_batch_gate_cannot_emit_whole_plan_challenge(self):
        from test_whole_plan_ready import full_run
        import plan_integration as p
        out,_,_=full_run()
        link=out['proposals'][0]['gb2_binding']
        route=link['plan_review_resolution']
        roles=route['receipt_byte_binding']['acquisition_cohort_arithmetic']['transaction_role_timing']
        # Deliberately inject the nested hold into a controlled ready route to
        # test the consumer, not to claim a protected batch positive.
        roles['batch_scope_reconciliation']=dict(status='HOLD_BATCH_SCOPE_UNRESOLVED')
        q=p.whole_plan_review_preparation(link['protected_plan_review_request'],
            out['gb2_integration']['plan_review_receipts'][0],route,out['gb2_integration']['receipt_recovery_set'])
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertIn(dict(path='acquisition.transaction_role_timing.batch_scope_reconciliation',
            status='HOLD_BATCH_SCOPE_UNRESOLVED'),q['deterministic_holds'])
        self.assertNotIn('HOLD_STAGE_CLOCK_MAPPING_UNPROVEN',
            [c['status'] for c in q['mandatory_independent_semantic_challenges']])
        self.assertFalse(q['execution_authorized'])

    def test_actual_aggregate_and_independent_one_off_not_broadened(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        self.assertEqual(checked(f,doc,raw,wrong_raw=ACTUAL_AGGREGATE)['status'],
                         'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED')
        tx=checked(f,doc,raw)
        self.assertEqual(tx['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertNotIn('batch_scope_reconciliation',tx)

if __name__=='__main__':unittest.main()
