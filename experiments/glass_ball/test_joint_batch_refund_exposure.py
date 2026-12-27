"""Controlled receipt-shaped cancellation exposures; no observed real refunds."""
import json
import unittest
from test_joint_batch_refund_original import refund_case,assess_v6
from test_acquisition_event_lineage import encode

def omit_refund(doc,raw,i):
    eid=doc['prospects'][i]['refund']['id']
    doc['prospects'][i]['refund']=None
    doc['transaction_events']=[e for e in doc['transaction_events'] if e['event_id']!=eid]
    lines=[x for x in map(json.loads,raw.splitlines()) if x.get('event_id')!=eid]
    receipt=doc['occurrence_receipts'][0]['receipt']
    doc['occurrence_receipts']=[dict(event_id=x['event_id'],receipt=receipt,line_locator=f'lines:{j}-{j}')
        for j,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_occurrence_record_v1']
    doc['availability_receipts']=[dict(buyer_id=x['buyer_id'],receipt=receipt,line_locator=f'lines:{j}-{j}')
        for j,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_availability_record_v1']
    return b'\n'.join(encode(x) for x in lines)+b'\n'

def change_refund_day(doc,raw,i,x):
    e=doc['prospects'][i]['refund'];e.update(on=x,recorded_on=x);eid=e['id']
    next(e for e in doc['transaction_events'] if e['event_id']==eid).update(on=x,recorded_on=x)
    lines=list(map(json.loads,raw.splitlines()))
    next(r for r in lines if r.get('event_id')==eid).update(on=x,recorded_on=x)
    doc['joint_batch']['recorded_on']=max(x,doc['joint_batch']['recorded_on'])
    return b'\n'.join(encode(r) for r in lines)+b'\n'

def amount(doc,i,x):
    next(e for e in doc['transaction_events'] if e['event_id']==f'refund-{i}')['amount']=x

def scope_result(d,raw,**kw):
    value=assess_v6(d,raw,**kw)
    return value.get('batch_scope_reconciliation',value)

class RefundExposure(unittest.TestCase):
    def test_one_missing_one_partial_preserves_per_unit_residual_and_fee(self):
        d,raw=refund_case(True);raw=omit_refund(d,raw,1);amount(d,0,'300')
        g=assess_v6(d,raw,full=True,separate_batch=True)['transaction_role_timing']['batch_scope_reconciliation']
        self.assertEqual(g['status'],'HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY')
        self.assertFalse(g['declared_comparison_complete'])
        self.assertEqual(g['refunded_unit_count'],0)
        self.assertEqual(g['recorded_refund_role_count'],1)
        e=g['declared_refund_exposure']
        self.assertEqual(e['modeled_full_refund_gross'],'1800')
        self.assertEqual(e['declared_refund_role_gross'],'300')
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'1500')
        self.assertEqual(e['past_due_unreconciled_modeled_refund_gross'],'1500')
        self.assertEqual(e['modeled_additional_refund_fee_exposure'],'10')
        self.assertFalse(e['actual_cash_verified']);self.assertFalse(e['liability_extinguished'])
        self.assertNotIn('REFUND_FEE_LIABILITY_DIFFERS_FROM_MODEL',g['issues'])
        self.assertEqual({r['id'] for r in g['required_original_receipts']},
            {'controlled-batch-export','controlled-joined-batch-original','controlled-separate-batch-original'})

    def test_one_overrefund_cannot_offset_other_missing_unit(self):
        d,raw=refund_case(True);raw=omit_refund(d,raw,1);amount(d,0,'1000')
        g=scope_result(d,raw);e=g['declared_refund_exposure']
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'900')
        self.assertEqual(e['declared_excess_refund_gross'],'100')
        self.assertEqual(e['declared_refund_role_gross'],'1000')
        self.assertEqual(g['refunded_unit_count'],0)
        self.assertFalse(g['execution_authorized'])

    def test_late_full_refund_has_zero_unreconciled_amount_but_timing_hold(self):
        d,raw=refund_case();raw=change_refund_day(d,raw,0,'2026-12-05')
        g=scope_result(d,raw);e=g['declared_refund_exposure']
        self.assertIn('REFUND_OUTSIDE_CUTOFF_BOUND:txn-0',g['issues'])
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'0')
        self.assertEqual(e['declared_late_refund_gross'],'900')
        self.assertEqual(g['refunded_unit_count'],1)
        self.assertFalse(g['declared_comparison_complete'])

    def test_due_day_not_assumed_complete_and_supplier_cost_remains_separate(self):
        d,raw=refund_case();raw=omit_refund(d,raw,0)
        d['observed_through']='2026-12-04'
        d['joint_batch']['recorded_on']='2026-12-03'
        for k in ('objective_scope','declared_local_scope'):
            d['cohort_scope'][k]['as_of']='2026-12-04'
        # Move due day to the observation day; no elapsed-day inference.
        d['cohort_scope']['stage_timing_terms']['batch_contract.partial_refund_contract.partial_refund_days']=2
        g=scope_result(d,raw);e=g['declared_refund_exposure']
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'900')
        self.assertEqual(e['past_due_unreconciled_modeled_refund_gross'],'0')
        self.assertEqual(e['modeled_additional_refund_fee_exposure'],'5')
        self.assertEqual(e['declared_shared_supplier_liability'],'100')
        self.assertEqual(e['units'][0]['due_on'],'2026-12-04')
        self.assertFalse(g['execution_authorized'])

    def test_structural_or_original_contradictions_suppress_exposure(self):
        for kind in ('bad_source','wrong_roster','predate','wrong_supplier','wrong_deposit'):
            with self.subTest(kind=kind):
                d,raw=refund_case();raw=omit_refund(d,raw,0);kw={}
                if kind=='bad_source':kw['bad_source']=True
                elif kind=='wrong_roster':d['joint_batch']['requested_cancelled_transaction_ids']=['txn-1']
                elif kind=='predate':
                    d,raw=refund_case();raw=change_refund_day(d,raw,0,'2026-12-01')
                elif kind=='wrong_supplier':d['joint_batch']['supplier_obligation']='UNKNOWN'
                elif kind=='wrong_deposit':next(e for e in d['transaction_events'] if e['event_id']=='dep-0')['amount']='800'
                g=scope_result(d,raw,**kw)
                self.assertTrue(g['status'].startswith('HOLD_'));self.assertNotIn('declared_refund_exposure',g)

    def test_receipt_complete_still_never_authorizes_and_fee_mismatch_retained(self):
        d,raw=refund_case(True);g=scope_result(d,raw)
        self.assertEqual(g['declared_refund_exposure']['unreconciled_modeled_refund_gross'],'0')
        self.assertFalse(g['declared_refund_exposure']['liability_extinguished'])
        self.assertEqual(g['status'],'HOLD_BATCH_REFUND_LIABILITY_REVIEW_REQUIRED')
        d,raw=refund_case(True);raw=omit_refund(d,raw,1);d['joint_batch']['refund_fee_total']='5'
        g=scope_result(d,raw);self.assertIn('REFUND_FEE_LIABILITY_DIFFERS_FROM_MODEL',g['issues'])
        self.assertEqual(g['declared_refund_exposure']['modeled_additional_refund_fee_exposure'],'10')
        self.assertFalse(g['execution_authorized'])

    def test_incomplete_original_remains_a_whole_plan_hold(self):
        from test_whole_plan_ready import full_run
        import plan_integration as p
        d,raw=refund_case(True);raw=omit_refund(d,raw,1)
        observed=assess_v6(d,raw,full=True)['transaction_role_timing']['batch_scope_reconciliation']
        self.assertEqual(observed['declared_refund_exposure']['currency'],'USD')
        out,_,_=full_run()
        link=out['proposals'][0]['gb2_binding'];route=link['plan_review_resolution']
        roles=route['receipt_byte_binding']['acquisition_cohort_arithmetic']['transaction_role_timing']
        roles['batch_scope_reconciliation']=observed
        q=p.whole_plan_review_preparation(link['protected_plan_review_request'],
            out['gb2_integration']['plan_review_receipts'][0],route,out['gb2_integration']['receipt_recovery_set'])
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertIn(dict(path='acquisition.transaction_role_timing.batch_scope_reconciliation',status='HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY'),q['deterministic_holds'])
        self.assertFalse(q['whole_plan_review_verified']);self.assertFalse(q['execution_authorized'])

if __name__=='__main__':unittest.main()
