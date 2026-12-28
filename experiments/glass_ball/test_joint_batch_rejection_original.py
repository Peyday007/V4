"""Controlled postcommit rejection originals; no claim of actual payments or liability."""
import unittest
from test_joint_batch_refund_original import refund_case, assess, assess_v6
from test_joint_batch_refund_exposure import omit_refund, change_refund_day, amount
from test_acquisition_role_clock import role

V7='gb1_acquisition_observation_export_v7'
HOLD='HOLD_BATCH_REJECTION_LIABILITY_REVIEW_REQUIRED'

def rejection_case():
    d,raw=refund_case(True)
    d['protocol']=V7
    d['cohort_scope']['stage_timing_terms']['batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff']=0
    d['joint_batch'].update(disposition='COMMITTED_DELIVERY_REJECTED',rejected_on='2026-12-03',
        commitment_id='commitment-batch-0',commitment_on='2026-12-02',shared_cost='100',
        requested_cancelled_transaction_ids=[],supplier_obligation='SINGLE_SHARED_COMMITMENT_AT_CUTOFF_NO_RECOVERY_DECLARED')
    for i in range(2):
        e=next(e for e in d['transaction_events'] if e['event_id']==f'cancel-{i}')
        e.update(role='BATCH_DELIVERY_REJECTION',event_id=f'reject-{i}',on='2026-12-03',recorded_on='2026-12-03')
        d['transaction_events'].append(role(f'commit-{i}','SUPPLIER_COMMITMENT','2026-12-02',
            buyer_id=f'controlled-buyer-{i}',transaction_id=f'txn-{i}',paid_id=f'paid-{i}'))
    return d,raw

def assess_v7(d,raw,**kw):
    mutate=kw.pop('mutate_original',None)
    def original(r):
        r['protocol']='gb1_acquisition_joint_batch_record_v3'
        if mutate:mutate(r)
    return assess(d,raw,mutate_original=original,**kw)

def gate(d,raw,**kw):
    tx=assess_v7(d,raw,**kw)
    return tx.get('batch_scope_reconciliation',tx)

class RejectionOriginal(unittest.TestCase):
    def test_exact_rejection_retains_single_shared_liability_and_no_payout(self):
        d,raw=rejection_case()
        result=assess_v7(d,raw,full=True,separate_batch=True)
        g=result['transaction_role_timing']['batch_scope_reconciliation']
        self.assertEqual(g['status'],HOLD)
        self.assertTrue(g['declared_comparison_complete'])
        self.assertEqual(g['declared_amounts'],dict(restricted_gross='1800',refunded_gross='1800',payout_gross='0',
            shared_supplier_liability='100',additional_refund_fee_liability='10'))
        self.assertFalse(g['actual_cash_verified']);self.assertFalse(g['execution_authorized'])
        self.assertEqual({r['id'] for r in g['required_original_receipts']},
            {'controlled-batch-export','controlled-joined-batch-original','controlled-separate-batch-original'})
    def test_missing_partial_and_late_refund_due_from_rejection_not_cutoff(self):
        d,raw=rejection_case();raw=omit_refund(d,raw,1);amount(d,0,'300')
        g=gate(d,raw);e=g['declared_refund_exposure']
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'1500')
        self.assertEqual(e['past_due_unreconciled_modeled_refund_gross'],'1500')
        self.assertEqual(e['declared_shared_supplier_liability'],'100')
        self.assertEqual(e['modeled_additional_refund_fee_exposure'],'10')
        self.assertEqual({u['due_on'] for u in e['units']},{'2026-12-05'})
        self.assertFalse(g['declared_comparison_complete'])
        d,raw=rejection_case();raw=change_refund_day(d,raw,0,'2026-12-06')
        g=gate(d,raw);self.assertEqual(g['declared_refund_exposure']['declared_late_refund_gross'],'900')
        self.assertFalse(g['declared_comparison_complete'])
    def test_incompatible_supplier_terms_roster_original_or_chronology_suppress_exposure(self):
        for change,kwargs in (
            ({'shared_cost':'0'},{}),({'supplier_obligation':'UNKNOWN'},{}),
            ({'unit_transaction_ids':['txn-0']},{}),({'rejected_on':'2026-12-04'},{}),
            ({'recorded_on':'2026-12-03'},{}),({'accepted_on':'2026-12-03'},{}),
            ({},{'bad_source':True}),({},{'mutate_original':lambda r:r.update(supplier_id='other')})):
            with self.subTest(change=change,kwargs=kwargs):
                d,raw=rejection_case();d['joint_batch'].update(change)
                g=gate(d,raw,**kwargs);self.assertTrue(g['status'].startswith('HOLD_'))
                self.assertFalse(g.get('declared_comparison_complete',False))
                self.assertNotIn('declared_refund_exposure',g)
        d,raw=rejection_case();d['transaction_events']=[e for e in d['transaction_events'] if e['event_id']!='commit-1']
        self.assertNotIn('declared_refund_exposure',gate(d,raw))
    def test_old_protocol_does_not_accept_new_rejection_role(self):
        d,raw=rejection_case();d['protocol']='gb1_acquisition_observation_export_v6'
        self.assertTrue(assess_v6(d,raw)['status'].startswith('HOLD_'))
    def test_due_date_censored_and_no_cross_unit_netting(self):
        d,raw=rejection_case();raw=omit_refund(d,raw,1);amount(d,0,'1000')
        d['observed_through']='2026-12-05'
        for k in ('objective_scope','declared_local_scope'):
            d['cohort_scope'][k]['as_of']='2026-12-05'
        g=gate(d,raw);e=g['declared_refund_exposure']
        self.assertEqual(e['unreconciled_modeled_refund_gross'],'900')
        self.assertEqual(e['declared_excess_refund_gross'],'100')
        self.assertEqual(e['past_due_unreconciled_modeled_refund_gross'],'0')
        self.assertFalse(g['execution_authorized'])

    def test_complete_rejection_still_blocks_whole_plan(self):
        from test_whole_plan_ready import full_run
        import plan_integration as p
        d,raw=rejection_case();g=assess_v7(d,raw,full=True)['transaction_role_timing']['batch_scope_reconciliation']
        self.assertTrue(g['declared_comparison_complete'])
        out,_,_=full_run()
        link=out['proposals'][0]['gb2_binding'];route=link['plan_review_resolution']
        route['receipt_byte_binding']['acquisition_cohort_arithmetic']['transaction_role_timing']['batch_scope_reconciliation']=g
        q=p.whole_plan_review_preparation(link['protected_plan_review_request'],
            out['gb2_integration']['plan_review_receipts'][0],route,out['gb2_integration']['receipt_recovery_set'])
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertIn(dict(path='acquisition.transaction_role_timing.batch_scope_reconciliation',status=HOLD),q['deterministic_holds'])
        self.assertFalse(q['execution_authorized'])
