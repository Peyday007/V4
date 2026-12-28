"""Controlled exact original: voluntary cutoff cancellation, then rejected retained members."""
import unittest
from copy import deepcopy
import json
from test_joint_batch_rejection_original import rejection_case, gate, assess_v7, HOLD
from test_joint_batch_refund_exposure import change_refund_day, omit_refund, amount
from test_acquisition_role_clock import role
from test_acquisition_event_lineage import encode

def mixed_case():
    doc, raw = rejection_case()
    terms = doc['cohort_scope']['stage_timing_terms']
    terms['batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff'] = 1
    record = doc['joint_batch']
    record.update(unit_transaction_ids=['txn-0', 'txn-1', 'txn-2'],
        requested_cancelled_transaction_ids=['txn-0'], refund_fee_total='15', recorded_on='2026-12-05')
    e = next(e for e in doc['transaction_events'] if e['event_id'] == 'reject-0')
    e.update(event_id='cancel-0',role='UNIT_CANCELLATION_AT_CUTOFF',on='2026-12-02',recorded_on='2026-12-02')
    doc['transaction_events'] = [e for e in doc['transaction_events'] if e['event_id'] != 'commit-0']
    raw = change_refund_day(doc, raw, 0, '2026-12-03')
    raw = change_refund_day(doc, raw, 1, '2026-12-05')
    # Exact disjoint third buyer and role/occurrence identities.
    row = doc['prospects'][2]
    for k in ('paid','refund'):
        row[k] = deepcopy(doc['prospects'][1][k])
        row[k]['id'] = row[k]['id'][:-1] + '2'
    newroles = []
    for e in doc['transaction_events']:
        if e['transaction_id'] != 'txn-1': continue
        newroles.append(dict(e,event_id=e['event_id'][:-1]+'2',buyer_id='controlled-buyer-2',
            transaction_id='txn-2',cohort_paid_event_id='paid-2'))
    doc['transaction_events'].extend(newroles)
    lines = [json.loads(line) for line in raw.splitlines()]
    for r in list(lines):
        if r.get('buyer_id') == 'controlled-buyer-1' and r['protocol'] == 'gb1_acquisition_occurrence_record_v1' and r['stage'] in ('paid','refund'):
            lines.append(dict(r,buyer_id='controlled-buyer-2',event_id=r['event_id'][:-1]+'2'))
    receipt=doc['occurrence_receipts'][0]['receipt']
    doc['occurrence_receipts']=[dict(event_id=x['event_id'],receipt=receipt,line_locator=f'lines:{i}-{i}')
        for i,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_occurrence_record_v1']
    doc['availability_receipts']=[dict(buyer_id=x['buyer_id'],receipt=receipt,line_locator=f'lines:{i}-{i}')
        for i,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_availability_record_v1']
    return doc,b'\n'.join(encode(x) for x in lines)+b'\n'


class MixedRejectionOriginal(unittest.TestCase):
    def test_exact_three_unit_two_clock_refund_comparison(self):
        d,raw=mixed_case()
        value=assess_v7(d,raw,full=True,separate_batch=True)
        g=value['transaction_role_timing']['batch_scope_reconciliation']
        self.assertEqual(g['status'],HOLD)
        self.assertTrue(g['declared_comparison_complete'])
        self.assertEqual(g['funded_unit_count'],3)
        self.assertEqual(g['refunded_unit_count'],3)
        self.assertEqual(g['retained_unit_count'],0)
        self.assertEqual(g['declared_committed_at_cutoff_unit_count'],2)
        self.assertEqual(g['declared_amounts'],dict(restricted_gross='2700',refunded_gross='2700',payout_gross='0',
            shared_supplier_liability='100',additional_refund_fee_liability='15'))
        self.assertEqual({r['id'] for r in g['required_original_receipts']},
            {'controlled-batch-export','controlled-joined-batch-original','controlled-separate-batch-original'})
        self.assertEqual({u['transaction_id']:(u['cancellation_role'],u['refund_anchor_on'],u['due_on'])
            for u in g['declared_refund_exposure']['units']},{
            'txn-0':('UNIT_CANCELLATION_AT_CUTOFF','2026-12-02','2026-12-03'),
            'txn-1':('BATCH_DELIVERY_REJECTION','2026-12-03','2026-12-05'),
            'txn-2':('BATCH_DELIVERY_REJECTION','2026-12-03','2026-12-05')})
        self.assertFalse(g['actual_cash_verified'])
        self.assertFalse(g['liability_extinguished'])
        self.assertFalse(g['execution_authorized'])
        self.assertFalse(value['execution_authorized'])

    def test_partial_missing_overrefund_and_distinct_due_days(self):
        d,raw=mixed_case()
        raw=omit_refund(d,raw,0)
        amount(d,1,'1000');amount(d,2,'300')
        d['observed_through']='2026-12-05'
        for k in ('objective_scope','declared_local_scope'):
            d['cohort_scope'][k]['as_of']='2026-12-05'
        g=gate(d,raw);e=g['declared_refund_exposure']
        self.assertEqual(g['status'],'HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY')
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'1500')
        self.assertEqual(e['past_due_unreconciled_modeled_refund_gross'],'900')
        self.assertEqual(e['declared_excess_refund_gross'],'100')
        self.assertEqual(e['declared_shared_supplier_liability'],'100')
        self.assertEqual(e['modeled_additional_refund_fee_exposure'],'15')
        self.assertFalse(g['execution_authorized'])

    def test_late_cutoff_refund_not_hidden_by_later_rejection_clock(self):
        d,raw=mixed_case()
        raw=change_refund_day(d,raw,0,'2026-12-04') # after cutoff due, before rejection due
        g=gate(d,raw);self.assertIn('REFUND_OUTSIDE_CUTOFF_BOUND:txn-0',g['issues'])
        e=g['declared_refund_exposure']
        self.assertEqual(e['declared_late_refund_gross'],'900')
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'0')
        self.assertEqual(g['refunded_unit_count'],3)
        self.assertFalse(g['declared_comparison_complete'])

    def test_refund_before_rejection_is_not_valid_even_if_after_cutoff(self):
        d,raw=mixed_case();raw=change_refund_day(d,raw,1,'2026-12-02')
        g=gate(d,raw)
        self.assertIn('REFUND_OUTSIDE_REJECTION_BOUND:txn-1',g['issues'])
        self.assertNotIn('declared_refund_exposure',g)

    def test_below_minimum_after_voluntary_cancellation_stays_held(self):
        d,raw=mixed_case();d['cohort_scope']['stage_timing_terms']['batch_contract.minimum_paid_units']=3
        g=gate(d,raw)
        self.assertIn('REJECTED_BATCH_FUNDED_UNITS_OUTSIDE_MODELED_BOUNDS',g['issues'])
        self.assertNotIn('declared_refund_exposure',g)
        self.assertFalse(g['execution_authorized'])

    def test_wrong_requested_roster_count_commitment_or_rejection_never_admits_exposure(self):
        cases=(
            ('roster',lambda d:d['joint_batch'].update(requested_cancelled_transaction_ids=['txn-1']),'CANCELLATION_ROSTER_ROLE_MISMATCH:txn-0'),
            ('count',lambda d:d['cohort_scope']['stage_timing_terms'].update({'batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff':0}),'REQUESTED_CANCELLATION_COUNT_DIFFERS_FROM_MODEL'),
            ('cancelled commitment',lambda d:d['transaction_events'].append(role('extra-commit-0','SUPPLIER_COMMITMENT','2026-12-02',buyer_id='controlled-buyer-0',transaction_id='txn-0',paid_id='paid-0')),'CANCELLED_MEMBER_HAS_COMMITMENT_ACCEPTANCE_OR_PAYOUT:txn-0'),
            ('missing rejection commitment',lambda d:d.update(transaction_events=[e for e in d['transaction_events'] if e['event_id']!='commit-1']),'MEMBER_COMMITMENT_DATE_DIFFERS_FROM_SHARED_COMMITMENT:txn-1'),
            ('wrong rejection day',lambda d:next(e for e in d['transaction_events'] if e['event_id']=='reject-2').update(on='2026-12-04',recorded_on='2026-12-04'),'REJECTION_NOT_AT_DECLARED_BATCH_REJECTION:txn-2'),
            ('late recording',lambda d:next(e for e in d['transaction_events'] if e['event_id']=='cancel-0').update(recorded_on='2026-12-06'),'BATCH_ORIGINAL_PREDATES_CUTOFF_ROLE_RECORD:txn-0'),
        )
        for label,mutate,code in cases:
            with self.subTest(label=label):
                d,raw=mixed_case();mutate(d);g=gate(d,raw)
                self.assertIn(code,g['issues'])
                self.assertNotIn('declared_refund_exposure',g)
                self.assertFalse(g['execution_authorized'])

    def test_fee_mismatch_is_held_with_conditional_member_exposure_only(self):
        d,raw=mixed_case();d['joint_batch']['refund_fee_total']='10'
        g=gate(d,raw)
        self.assertIn('REFUND_FEE_LIABILITY_DIFFERS_FROM_MODEL',g['issues'])
        self.assertEqual(g['declared_refund_exposure']['modeled_additional_refund_fee_exposure'],'15')
        self.assertNotIn('declared_amounts',g)
        self.assertFalse(g['execution_authorized'])

    def test_wrong_original_and_old_protocol_do_not_establish_scope(self):
        d,raw=mixed_case()
        for kwargs in (dict(bad_source=True),dict(mutate_original=lambda r:r.update(requested_cancelled_transaction_ids=['txn-1']))):
            g=gate(d,raw,**kwargs)
            self.assertTrue(g['status'].startswith('HOLD_'))
            self.assertNotIn('declared_refund_exposure',g)
        d['protocol']='gb1_acquisition_observation_export_v6'
        self.assertTrue(gate(d,raw)['status'].startswith('HOLD_'))

    def test_complete_mixed_original_still_blocks_whole_plan(self):
        import plan_integration as p
        from test_whole_plan_ready import full_run
        d,raw=mixed_case()
        g=assess_v7(d,raw,full=True)['transaction_role_timing']['batch_scope_reconciliation']
        self.assertTrue(g['declared_comparison_complete'])
        out,_,_=full_run();link=out['proposals'][0]['gb2_binding'];route=link['plan_review_resolution']
        route['receipt_byte_binding']['acquisition_cohort_arithmetic']['transaction_role_timing']['batch_scope_reconciliation']=g
        q=p.whole_plan_review_preparation(link['protected_plan_review_request'],
            out['gb2_integration']['plan_review_receipts'][0],route,out['gb2_integration']['receipt_recovery_set'])
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertIn(dict(path='acquisition.transaction_role_timing.batch_scope_reconciliation',status=HOLD),q['deterministic_holds'])
        self.assertFalse(q['whole_plan_review_verified']);self.assertFalse(q['execution_authorized'])

if __name__=='__main__':unittest.main()
