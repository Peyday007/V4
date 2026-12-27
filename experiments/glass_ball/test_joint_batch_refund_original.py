"""Controlled exact-source cancellation reconciliation, no real settlement or qualification."""
import json
import unittest
from test_joint_batch_original import scoped, assess
from test_acquisition_role_clock import role
from test_acquisition_event_lineage import encode

V6='gb1_acquisition_observation_export_v6'
RECORD_V2='gb1_acquisition_joint_batch_record_v2'
REFUND_SCOPE='FULL_GROSS_REFUND_ON_CANCELLED_UNITS_NO_POST_DELIVERY_CLAIMS_IN_SCENARIO'
HOLD='HOLD_BATCH_REFUND_LIABILITY_REVIEW_REQUIRED'

def refund_case(full=False):
    doc,raw=scoped()
    doc['protocol']=V6
    terms=doc['cohort_scope']['stage_timing_terms']
    terms.update({'batch_contract.minimum_paid_units':2 if full else 1,
        'batch_contract.partial_refund_contract.scope':REFUND_SCOPE,
        'batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff':1,
        'batch_contract.partial_refund_contract.partial_refund_days':1,
        'batch_contract.partial_refund_contract.refund_fee_per_unit':'5'})
    record=doc['joint_batch']
    record.update(requested_cancelled_transaction_ids=['txn-0'],refund_fee_total='10' if full else '5',
        supplier_obligation='NO_SUPPLIER_COMMITMENT_OR_LIABILITY_AT_CUTOFF' if full else 'SINGLE_SHARED_COMMITMENT_AT_CUTOFF',
        disposition='CANCELLED_BELOW_RETAINED_MINIMUM' if full else 'PARTIALLY_REFUNDED_COMMITTED_ACCEPTED',
        recorded_on='2026-12-04')
    if full:record.update(commitment_id=None,commitment_on=None,accepted_on=None,shared_cost='0')
    lines=[json.loads(x) for x in raw.splitlines()]
    for i in range(2 if full else 1):
        row=doc['prospects'][i]
        remove={row['accepted']['id'],row['cleared']['id']}
        orig=next(x for x in lines if x.get('event_id')==row['paid']['id'])
        eid=f'refund-{i}';when='2026-12-04' if full else '2026-12-03'
        row.update(accepted=None,cleared=None,refund=dict(id=eid,on=when,recorded_on=when))
        lines=[x for x in lines if x.get('event_id') not in remove]
        lines.append(dict(orig,stage='refund',event_id=eid,on=when,recorded_on=when))
        doc['transaction_events']=[e for e in doc['transaction_events'] if e['event_id'] not in remove|{f'commit-{i}'}]
        common=dict(buyer_id=f'controlled-buyer-{i}',transaction_id=f'txn-{i}',paid_id=f'paid-{i}')
        doc['transaction_events'] += [role(f'cancel-{i}','FULL_BATCH_CANCELLATION' if full else 'UNIT_CANCELLATION_AT_CUTOFF','2026-12-02',**common),
              role(eid,'REFUND',when,amount='900',cash_class='CUSTOMER_REFUND',**common)]
    # Rebind exact occurrence and availability line locators after removing the
    # explicitly absent accepted/cleared events; no production receipt created.
    receipt=doc['occurrence_receipts'][0]['receipt']
    doc['occurrence_receipts']=[dict(event_id=x['event_id'],receipt=receipt,line_locator=f'lines:{i}-{i}')
        for i,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_occurrence_record_v1']
    doc['availability_receipts']=[dict(buyer_id=x['buyer_id'],receipt=receipt,line_locator=f'lines:{i}-{i}')
        for i,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_availability_record_v1']
    return doc,b'\n'.join(encode(x) for x in lines)+b'\n'

def assess_v6(doc,raw,**kw):
    mutate=kw.pop('mutate_original',None)
    def original(r):
        r['protocol']=RECORD_V2
        if mutate:mutate(r)
    return assess(doc,raw,mutate_original=original,**kw)

class BatchRefundOriginal(unittest.TestCase):
    def test_full_below_minimum_records_refunds_without_assuming_supplier_release(self):
        d,raw=refund_case(True);r=assess_v6(d,raw,full=True,separate_batch=True)
        tx=r['transaction_role_timing'];g=tx['batch_scope_reconciliation']
        self.assertEqual(g['status'],HOLD)
        self.assertTrue(g['declared_comparison_complete'])
        self.assertEqual(g['funded_unit_count'],2)
        self.assertEqual(g['refunded_unit_count'],2)
        self.assertEqual(g['retained_unit_count'],0)
        self.assertEqual(g['declared_amounts'],dict(restricted_gross='1800',refunded_gross='1800',payout_gross='0',
            shared_supplier_liability='0',additional_refund_fee_liability='10'))
        self.assertFalse(g['shared_commitment_verified'])
        self.assertFalse(g['execution_authorized'])
        self.assertFalse(tx['cash_reconciliation']['actual_cash_verified'])
        self.assertTrue(tx['status'].startswith('HOLD_'))
        self.assertEqual({x['id'] for x in g['required_original_receipts']},
            {'controlled-batch-export','controlled-joined-batch-original','controlled-separate-batch-original'})
        self.assertEqual(r['counts']['accepted_cleared_not_refunded'],0)

    def test_partial_refund_retained_one_shared_cost_not_two(self):
        d,raw=refund_case();g=assess_v6(d,raw)['batch_scope_reconciliation']
        self.assertEqual(g['status'],HOLD)
        self.assertTrue(g['declared_comparison_complete'])
        self.assertEqual(g['funded_unit_count'],2)
        self.assertEqual(g['refunded_unit_count'],1)
        self.assertEqual(g['retained_unit_count'],1)
        self.assertEqual(g['declared_amounts'],dict(restricted_gross='1800',refunded_gross='900',payout_gross='900',
            shared_supplier_liability='100',additional_refund_fee_liability='5'))
        self.assertFalse(g['execution_authorized'])

    def test_wrong_refund_cost_and_supplier_liability_fail_closed(self):
        for full,field,value,code in (
            (False,'refund_fee_total','0','REFUND_FEE_LIABILITY_DIFFERS_FROM_MODEL'),
            (True,'shared_cost','100','FULL_CANCELLATION_SUPPLIER_LIABILITY_UNRESOLVED'),
            (True,'supplier_obligation','UNKNOWN','FULL_CANCELLATION_SUPPLIER_LIABILITY_UNRESOLVED'),
            (False,'shared_cost','200','SHARED_COST_DIFFERS_FROM_MODEL'),
            (False,'requested_cancelled_transaction_ids',['txn-1'],'CANCELLATION_ROSTER_ROLE_MISMATCH:txn-0')):
            with self.subTest(field=field,value=value):
                d,raw=refund_case(full);d['joint_batch'][field]=value
                g=assess_v6(d,raw)['batch_scope_reconciliation']
                self.assertEqual(g['status'],'HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY')
                self.assertIn(code,g['issues']);self.assertFalse(g['declared_comparison_complete'])
                self.assertNotIn('declared_amounts',g)

    def test_missing_wrong_refund_or_cancelled_commitment_fails(self):
        for role_name,change,code in (
            ('REFUND',{'amount':'800'},'REFUND_NOT_FULL_MODELED_GROSS:txn-0'),
            ('UNIT_CANCELLATION_AT_CUTOFF',{'on':'2026-12-03','recorded_on':'2026-12-03'},'CANCELLATION_NOT_AT_CUTOFF:txn-0'),
            ('RESTRICTED_DEPOSIT',{'amount':'800'},'DEPOSIT_NOT_FULL_MODELED_GROSS:txn-0')):
            d,raw=refund_case()
            next(e for e in d['transaction_events'] if e['role']==role_name and e['transaction_id']=='txn-0').update(change)
            g=assess_v6(d,raw)['batch_scope_reconciliation']
            self.assertIn(code,g['issues']);self.assertFalse(g['declared_comparison_complete'])
        d,raw=refund_case()
        d['transaction_events'].append(role('bad-commit','SUPPLIER_COMMITMENT','2026-12-02',
            buyer_id='controlled-buyer-0',transaction_id='txn-0',paid_id='paid-0'))
        g=assess_v6(d,raw)['batch_scope_reconciliation']
        self.assertIn('CANCELLED_MEMBER_HAS_COMMITMENT_ACCEPTANCE_OR_PAYOUT:txn-0',g['issues'])

    def test_source_is_exact_and_prior_v5_cannot_use_v2(self):
        for kwargs in (dict(bad_source=True),dict(alias=True),dict(mutate_original=lambda x:x.update(refund_fee_total='1'))):
            d,raw=refund_case();g=assess_v6(d,raw,**kwargs)['batch_scope_reconciliation']
            self.assertTrue(g['status'].startswith('HOLD_'));self.assertFalse(g.get('declared_comparison_complete',False))
        d,raw=refund_case();d['protocol']='gb1_acquisition_observation_export_v5'
        g=assess_v6(d,raw)['batch_scope_reconciliation']
        self.assertEqual(g['status'],'HOLD_INVALID_BATCH_SCOPE_EXPORT')

    def test_receipt_refund_scope_and_minimum_branch_cannot_be_inferred(self):
        d,raw=refund_case(True);d['cohort_scope']['stage_timing_terms']['batch_contract.minimum_paid_units']=1
        g=assess_v6(d,raw)['batch_scope_reconciliation']
        self.assertIn('FULL_CANCELLATION_NOT_BELOW_RETAINED_MINIMUM',g['issues'])
        d,raw=refund_case();d['cohort_scope']['stage_timing_terms'].pop('batch_contract.partial_refund_contract.refund_fee_per_unit')
        g=assess_v6(d,raw)['batch_scope_reconciliation']
        self.assertTrue(g['status'].startswith('HOLD_'));self.assertFalse(g.get('declared_comparison_complete',False))


    def test_complete_declared_refund_does_not_waive_whole_plan_gate(self):
        from test_whole_plan_ready import full_run
        import plan_integration as p
        d,raw=refund_case();g=assess_v6(d,raw,full=True)['transaction_role_timing']['batch_scope_reconciliation']
        self.assertTrue(g['declared_comparison_complete'])
        out,_,_=full_run()
        link=out['proposals'][0]['gb2_binding'];route=link['plan_review_resolution']
        # Controlled consumer test: even if other sibling diagnostics happen
        # to be clear, the independently unresolved refund must hold.
        roles=route['receipt_byte_binding']['acquisition_cohort_arithmetic']['transaction_role_timing']
        roles['batch_scope_reconciliation']=g
        q=p.whole_plan_review_preparation(link['protected_plan_review_request'],
            out['gb2_integration']['plan_review_receipts'][0],route,out['gb2_integration']['receipt_recovery_set'])
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertIn(dict(path='acquisition.transaction_role_timing.batch_scope_reconciliation',status=HOLD),q['deterministic_holds'])
        self.assertFalse(q['execution_authorized'])

    def test_original_cannot_predate_cancelled_role_or_declared_fee(self):
        d,raw=refund_case()
        next(e for e in d['transaction_events'] if e['role']=='UNIT_CANCELLATION_AT_CUTOFF')['recorded_on']='2026-12-05'
        g=assess_v6(d,raw)['batch_scope_reconciliation']
        self.assertIn('BATCH_ORIGINAL_PREDATES_CUTOFF_ROLE_RECORD:txn-0',g['issues'])
        self.assertFalse(g['declared_comparison_complete'])

    def test_excess_requested_count_not_misclassified_as_below_minimum(self):
        d,raw=refund_case(True)
        d['cohort_scope']['stage_timing_terms']['batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff']=3
        d['joint_batch']['requested_cancelled_transaction_ids']=['txn-0','txn-1']
        g=assess_v6(d,raw)['batch_scope_reconciliation']
        self.assertIn('REQUESTED_CANCELLATION_COUNT_EXCEEDS_FUNDED_UNITS',g['issues'])
        self.assertFalse(g['declared_comparison_complete'])

    def test_typed_terminal_roles_cannot_contradict_generic_observation(self):
        for v6,index,stage in ((True,0,'refund'),(True,1,'cleared'),(True,1,'accepted'),
                               (False,0,'cleared'),(False,0,'accepted')):
            with self.subTest(v6=v6,stage=stage):
                d,raw=refund_case() if v6 else scoped()
                eid=d['prospects'][index][stage]['id']
                # Keep exact typed role line but omit the corresponding
                # generic observation and its exact original. A partial
                # evidence export cannot count this as completed.
                d['prospects'][index][stage]=None
                if stage=='accepted':
                    other=d['prospects'][index]['cleared']['id']
                    d['prospects'][index]['cleared']=None
                    remove={eid,other}
                else:remove={eid}
                lines=[x for x in map(json.loads,raw.splitlines()) if x.get('event_id') not in remove]
                receipt=d['occurrence_receipts'][0]['receipt']
                d['occurrence_receipts']=[dict(event_id=x['event_id'],receipt=receipt,line_locator=f'lines:{i}-{i}')
                    for i,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_occurrence_record_v1']
                d['availability_receipts']=[dict(buyer_id=x['buyer_id'],receipt=receipt,line_locator=f'lines:{i}-{i}')
                    for i,x in enumerate(lines,1) if x['protocol']=='gb1_acquisition_availability_record_v1']
                raw=b'\n'.join(encode(x) for x in lines)+b'\n'
                g=(assess_v6(d,raw) if v6 else assess(d,raw))['batch_scope_reconciliation']
                self.assertEqual(g['status'],'HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY')
                self.assertIn(f'TERMINAL_ROLE_WITHOUT_EXACT_GENERIC_OCCURRENCE:{stage}:txn-{index}',g['issues'])
                self.assertNotIn('declared_amounts',g)

    def test_exact_scope_exports_modeled_fee_terms(self):
        from test_fixed_batch_pilot import FixedBatchPilotTest
        from test_plan_integration import fixture,invoke
        import plan_integration as p
        helper=FixedBatchPilotTest();state,_,base=fixture();proposal=helper.terms()
        proposal.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[proposal],helper.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        descriptor=p.acquisition_cohort_descriptor(req)
        terms=descriptor['cohort_scope']['stage_timing_terms']
        self.assertEqual(terms['batch_contract.partial_refund_contract.scope'],REFUND_SCOPE)
        self.assertEqual(str(terms['batch_contract.partial_refund_contract.refund_fee_per_unit']),
            str(proposal['batch_contract']['partial_refund_contract']['refund_fee_per_unit']))
        self.assertEqual(descriptor['cohort_export_contract']['joint_batch_refund_protocol'],V6)

if __name__=='__main__':unittest.main()
