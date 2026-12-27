"""Controlled original batch record comparisons, not authenticated commerce."""
import hashlib
import json
import unittest
from test_joint_batch_scope_identity import two_units
from test_acquisition_role_clock import bind_roles
from test_acquisition_event_lineage import encode, ref
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
import acquisition_cohort as ac

V5='gb1_acquisition_observation_export_v5'
BATCH_RECORD='gb1_acquisition_joint_batch_record_v1'

def scoped():
    doc,raw=two_units()
    doc['protocol']=V5
    terms=doc['cohort_scope']['stage_timing_terms'];terms.pop('delivery_contract',None)
    terms.update({'batch_contract.minimum_paid_units':2,
        'batch_contract.maximum_paid_units':3,'batch_contract.delivery_capacity_units':3,
        'batch_contract.shared_fulfillment_cost':'100',
        'batch_contract.payout_contract.scope':'CONFIRMED_CASH_BACKED_ESCROW_RELEASE_AFTER_ACCEPTANCE'})
    doc['joint_batch']=dict(batch_id='batch-0',contract_open_on='2026-12-01',
        cutoff_on='2026-12-02',recorded_on='2026-12-04',commitment_id='commitment-batch-0',
        commitment_on='2026-12-02',supplier_id='supplier-0',shared_cost='100',currency='USD',
        disposition='COMMITTED_ACCEPTED',accepted_on='2026-12-02',
        unit_transaction_ids=['txn-0','txn-1'])
    return doc,raw

def assess(doc,raw,*,mutate_original=None,bad_source=False,alias=False,full=False,separate_batch=False):
    # Exact controlled source bytes with updated scope identity. No claimed
    # producer authenticity; subsequent independent review still required.
    scope_hash=hashlib.sha256(ac.canonical(doc['cohort_scope'])).hexdigest()
    original=[]
    for line in raw.splitlines():
        rec=json.loads(line);rec['cohort_scope_sha256']=scope_hash;original.append(rec)
    raw=b'\n'.join(encode(x) for x in original)+b'\n'
    _,raw=bind_roles(doc,raw)
    record=dict(protocol=BATCH_RECORD,cohort_id=doc['cohort_id'],
        cohort_scope_sha256=scope_hash,**doc['joint_batch'])
    if mutate_original:mutate_original(record)
    batch_line=encode(record)+b'\n'
    if not separate_batch:raw+=batch_line
    source=ref('controlled-joined-batch-original',raw)
    n=len(raw.splitlines())
    for entry in doc['occurrence_receipts']+doc['availability_receipts']+doc['transaction_receipts']:
        entry['receipt']=source
    loc=doc['transaction_receipts'][0]['line_locator'] if alias else f'lines:{n}-{n}'
    batch_source=(ref('actual-campaign-aggregate',ACTUAL_AGGREGATE) if bad_source else
                    ref('controlled-separate-batch-original',batch_line) if separate_batch else source)
    if separate_batch:loc='lines:1-1'
    doc['joint_batch_receipt']=dict(batch_id=doc['joint_batch']['batch_id'],
        receipt=batch_source,line_locator=loc)
    address=(source['id'],source['sha256']);data={address:raw}
    if bad_source:data[(batch_source['id'],batch_source['sha256'])]=ACTUAL_AGGREGATE
    elif separate_batch:data[(batch_source['id'],batch_source['sha256'])]=batch_line
    if full:
        raw_export=encode(doc);export_ref=ref('controlled-batch-export',raw_export)
        data[(export_ref['id'],export_ref['sha256'])]=raw_export
        desc=dict(cohort_term_names=['price'],cohort_scope=doc['cohort_scope'])
        support=[export_ref,source,batch_source]
        reviews={'joint':dict(descriptor=desc,claimed_status='SUPPORTED',support_evidence=support),
                 'local:price':dict(descriptor={},claimed_status='SUPPORTED',support_evidence=[export_ref])}
        return ac.audit_recovered(dict(checks=reviews),data,set(data),
            lambda s:tuple(int(x) for x in s.split(':')[1].split('-')))
    all_refs=set(data);export=('export','0'*64)
    span=lambda s:tuple(int(x) for x in s.split(':')[1].split('-'))
    arithmetic=ac.audit_export(doc,doc['cohort_scope'])
    lineage=ac.audit_occurrence_lineage(doc,export,all_refs,data,all_refs,span,arithmetic)
    return ac.audit_transaction_roles(doc,export,all_refs,data,all_refs,span,arithmetic,lineage)

class JointBatchOriginal(unittest.TestCase):
    def test_exact_shared_original_recovers_declared_comparison_only(self):
        doc,raw=scoped();tx=assess(doc,raw)
        self.assertEqual(tx['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual(tx['lineage']['matched_count'],12)
        gate=tx['batch_scope_reconciliation']
        self.assertEqual(gate['status'],'DECLARED_BATCH_SCOPE_COMPARISON_ONLY')
        self.assertEqual(gate['funded_unit_count'],2)
        self.assertEqual(gate['shared_cost_comparison']['declared_gross'],'100')
        self.assertEqual(gate['shared_cost_comparison']['modeled_gross'],'100')
        self.assertFalse(gate['shared_commitment_verified'])
        self.assertFalse(gate['funded_cutoff_verified'])
        self.assertFalse(gate['execution_authorized'])
        self.assertEqual(tx['cash_reconciliation']['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertFalse(tx['cash_reconciliation']['actual_cash_verified'])

    def test_exact_v5_recovery_retains_separate_batch_original_for_challenge(self):
        doc,raw=scoped();value=assess(doc,raw,full=True,separate_batch=True)
        tx=value['transaction_role_timing']
        self.assertEqual(tx['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual({r['id'] for r in tx['required_original_receipts']},
            {'controlled-batch-export','controlled-joined-batch-original','controlled-separate-batch-original'})
        self.assertFalse(value['execution_authorized'])

    def test_paid_order_after_cutoff_is_not_funded_eligible_member(self):
        from test_batch_deposit_delivery_clock import move
        doc,raw=scoped()
        raw=move(doc,raw,{'paid-0':'2026-12-03','accept-0':'2026-12-03','clear-0':'2026-12-04'})
        doc['joint_batch']['accepted_on']='2026-12-03'
        tx=assess(doc,raw);gate=tx['batch_scope_reconciliation']
        self.assertEqual(gate['funded_unit_count'],1)
        self.assertIn('PAID_ORDER_OUTSIDE_BATCH_CONTRACT_WINDOW:txn-0',gate['issues'])
        self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')

    def test_early_individual_acceptance_not_payout_anchor(self):
        from test_batch_deposit_delivery_clock import move
        doc,raw=scoped()
        raw=move(doc,raw,{'accept-1':'2026-12-03','clear-0':'2026-12-04','clear-1':'2026-12-04'})
        doc['joint_batch']['accepted_on']='2026-12-03'
        tx=assess(doc,raw)
        self.assertEqual(tx['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        checks=[c for c in tx['clock_checks'] if c['stage']=='BATCH_PAYOUT']
        self.assertEqual([(c['anchor'],c['observed_days']) for c in checks],
                         [('JOINT_BATCH_ACCEPTANCE',1)]*2)

    def test_cash_backed_prepaid_scope_must_be_explicit(self):
        for field,value in (('customer_prepay',False),('batch_contract.payout_contract.scope','UNBACKED_PROMISE')):
            doc,raw=scoped();doc['cohort_scope']['stage_timing_terms'][field]=value
            tx=assess(doc,raw)
            self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
            self.assertEqual(tx['batch_scope_reconciliation']['status'],'HOLD_UNMAPPED_BATCH_CASH_BACKING')

    def test_partial_cancellation_scenario_not_implicitly_all_retained(self):
        doc,raw=scoped()
        doc['cohort_scope']['stage_timing_terms']['batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff']=1
        tx=assess(doc,raw)
        self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertIn('MODELED_PARTIAL_CANCELLATION_REQUIRES_SEPARATE_BATCH_RECONCILIATION',
            tx['batch_scope_reconciliation']['issues'])

    def test_existing_batch_translation_descriptor_carries_exact_comparison_scope(self):
        from test_fixed_batch_pilot import FixedBatchPilotTest
        from test_plan_integration import fixture,invoke
        import plan_integration as p
        helper=FixedBatchPilotTest();state,_,base=fixture();proposal=helper.terms()
        proposal.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[proposal],helper.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        d=p.acquisition_cohort_descriptor(req);terms=d['cohort_scope']['stage_timing_terms']
        self.assertEqual(d['cohort_scope']['model_mode'],'joint_batch')
        for key in ('minimum_paid_units','maximum_paid_units','delivery_capacity_units','shared_fulfillment_cost'):
            self.assertIn('batch_contract.'+key,terms)
        self.assertEqual(terms['batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff'],1)
        self.assertEqual(terms['batch_contract.payout_contract.scope'],'CONFIRMED_CASH_BACKED_ESCROW_RELEASE_AFTER_ACCEPTANCE')
        self.assertEqual(d['cohort_export_contract']['joint_batch_protocol'],V5)

    def test_exact_declared_batch_scope_is_mandatory_independent_challenge(self):
        from test_whole_plan_ready import full_run
        import plan_integration as p
        doc,raw=scoped();batch=assess(doc,raw,full=True,separate_batch=True)['transaction_role_timing']
        out,_,_=full_run()
        link=out['proposals'][0]['gb2_binding'];route=link['plan_review_resolution']
        roles=route['receipt_byte_binding']['acquisition_cohort_arithmetic']['transaction_role_timing']
        # Controlled consumer-only injection, not a qualified batch route.
        roles['batch_scope_reconciliation']=batch['batch_scope_reconciliation']
        roles['required_original_receipts']=batch['required_original_receipts']
        q=p.whole_plan_review_preparation(link['protected_plan_review_request'],
            out['gb2_integration']['plan_review_receipts'][0],route,out['gb2_integration']['receipt_recovery_set'])
        challenge=next(c for c in q['mandatory_independent_semantic_challenges']
            if c['path']=='acquisition.transaction_role_timing.batch_scope_reconciliation')
        self.assertEqual(challenge['comparison'],'EXACT_DECLARED_SINGLE_BATCH_SCOPE_ONLY')
        self.assertEqual(challenge['required_original_receipts'],batch['required_original_receipts'])
        self.assertEqual(q['status'],'INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY')
        self.assertFalse(q['whole_plan_review_verified']);self.assertFalse(q['execution_authorized'])

    def test_v5_extension_rejects_nonbatch_scope_and_missing_fields(self):
        doc,raw=scoped();assess(doc,raw)
        self.assertNotEqual(ac.audit_export(doc,doc['cohort_scope'])['status'],'HOLD_INVALID_MATCHED_COHORT')
        doc['cohort_scope']['model_mode']='one_off'
        self.assertEqual(ac.audit_export(doc,doc['cohort_scope'])['status'],'HOLD_INVALID_MATCHED_COHORT')
        doc['cohort_scope']['model_mode']='joint_batch';doc.pop('joint_batch_receipt')
        self.assertEqual(ac.audit_export(doc,doc['cohort_scope'])['status'],'HOLD_INVALID_MATCHED_COHORT')

    def test_missing_unrelated_roster_and_duplicate_members_never_pool(self):
        for roster in (['txn-0'],['txn-0','other'],['txn-0','txn-0'],['txn-0','txn-1','other']):
            doc,raw=scoped();doc['joint_batch']['unit_transaction_ids']=roster
            tx=assess(doc,raw);self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
            self.assertIn(tx['batch_scope_reconciliation']['status'],
                ('HOLD_INVALID_BATCH_SCOPE_EXPORT','HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY'))
    def test_source_mismatch_alias_and_real_aggregate_cannot_supply_batch(self):
        for kw in (dict(mutate_original=lambda x:x.update(batch_id='other')),
                   dict(alias=True),dict(bad_source=True)):
            doc,raw=scoped();tx=assess(doc,raw,**kw)
            self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
            self.assertTrue(tx['batch_scope_reconciliation']['status'].startswith('HOLD_'))
            self.assertFalse(tx['cash_reconciliation']['actual_cash_verified'])

    def test_funded_cutoff_threshold_and_single_cost_are_checked(self):
        for field,value,code in (
                ('batch_contract.minimum_paid_units',3,'FUNDED_UNITS_OUTSIDE_MODELED_BOUNDS'),
                ('batch_contract.booking_cutoff_day',0,'BATCH_CUTOFF_MODEL_DAY_MISMATCH'),
                ('batch_contract.shared_fulfillment_cost','200','SHARED_COST_DIFFERS_FROM_MODEL')):
            with self.subTest(field=field):
                doc,raw=scoped();doc['cohort_scope']['stage_timing_terms'][field]=value
                tx=assess(doc,raw);self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
                self.assertIn(code,tx['batch_scope_reconciliation']['issues'])

    def test_late_funds_and_inconsistent_commitment_not_shared_proof(self):
        doc,raw=scoped()
        doc['joint_batch'].update(commitment_on='2026-12-03',accepted_on='2026-12-03')
        tx=assess(doc,raw);self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertIn('COMMITMENT_NOT_AT_CUTOFF',tx['batch_scope_reconciliation']['issues'])
        doc,raw=scoped()
        doc['joint_batch'].update(cutoff_on='2026-12-01',commitment_on='2026-12-01')
        doc['cohort_scope']['stage_timing_terms']['batch_contract.booking_cutoff_day']=0
        tx=assess(doc,raw);self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertIn('DEPOSIT_AFTER_CUTOFF:txn-0',tx['batch_scope_reconciliation']['issues'])
        self.assertIn('DEPOSIT_AFTER_CUTOFF:txn-1',tx['batch_scope_reconciliation']['issues'])

    def test_batch_payout_before_shared_acceptance_is_not_proof(self):
        doc,raw=scoped()
        doc['joint_batch']['accepted_on']='2026-12-04'
        tx=assess(doc,raw)
        self.assertEqual(tx['status'],'HOLD_BATCH_SCOPE_UNRESOLVED')
        self.assertIn('PAYOUT_BEFORE_JOINT_ACCEPTANCE:txn-0',tx['batch_scope_reconciliation']['issues'])

if __name__=='__main__':unittest.main()
