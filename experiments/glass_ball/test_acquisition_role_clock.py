"""Controlled transaction role and receipt regressions; no actual sale inferred."""
import copy, unittest
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE, recover as recover_raw
from test_acquisition_dated_pool import dated
from test_acquisition_event_lineage import recover, ref, encode

V4='gb1_acquisition_observation_export_v4'
ROLE='gb1_acquisition_transaction_role_record_v1'

def role(event_id, role, on, *, amount=None, cash_class='NON_CASH', period_id=None,
         transaction_id='txn-0', buyer_id='buyer-0', paid_id='paid-0'):
    return dict(event_id=event_id,role=role,on=on,recorded_on=on,amount=amount,
                cash_class=cash_class,currency='USD',period_id=period_id,
                transaction_id=transaction_id,buyer_id=buyer_id,cohort_paid_event_id=paid_id)

def controlled(f):
    doc,src,raw=dated(f,[(0,1)]*8)
    doc['protocol']=V4
    doc['transaction_events']=[
        role('book-0','BOOKING','2026-12-03'),
        role('paid-0','PAID_ORDER','2026-12-04'),
        role('commit-0','SUPPLIER_COMMITMENT','2026-12-04'),
        role('accept-0','ACCEPTANCE','2026-12-05'),
        role('clear-0','SALE_CLEARANCE','2026-12-06',amount='100',cash_class='UNRESTRICTED_SALE_CASH')]
    return doc,raw

def bind_roles(doc,raw,*,mutate=None,wrong_raw=None):
    import hashlib
    from acquisition_cohort import canonical
    start=len(raw.splitlines())
    scope=hashlib.sha256(canonical(doc['cohort_scope'])).hexdigest()
    entries=[dict(protocol=ROLE,cohort_id=doc['cohort_id'],cohort_scope_sha256=scope,**event)
             for event in doc['transaction_events']]
    if mutate:mutate(entries)
    actual=wrong_raw if wrong_raw is not None else raw+b'\n'.join(encode(r) for r in entries)+b'\n'
    src=ref('controlled-role-source',actual)
    for c in doc['occurrence_receipts']+doc['availability_receipts']:c['receipt']=src
    doc['transaction_receipts']=[dict(event_id=e['event_id'],receipt=src,line_locator=f'lines:{i}-{i}')
                                 for i,e in enumerate(doc['transaction_events'],start+1)]
    return src,actual

def checked(f,doc,raw,**kw):
    src,raw=bind_roles(doc,raw,**kw)
    return recover(f,doc,src,raw)['transaction_role_timing']

class RoleClock(unittest.TestCase):
    def test_both_protected_routes_exact_original_role_bindings(self):
        for fit in (False,True):
            f=fixture(fit,collection_days=5);doc,raw=controlled(f)
            s=checked(f,doc,raw)
            self.assertEqual(s['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
            self.assertEqual(s['lineage']['matched_count'],5)
            self.assertEqual(s['clock_checks'][0]['observed_days'],3)
            self.assertFalse(s['timing_verified']);self.assertFalse(s['execution_authorized'])
    def test_restricted_deposit_never_substitutes_for_sale_clearance(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        doc['transaction_events'][-1].update(role='RESTRICTED_DEPOSIT',cash_class='RESTRICTED_CUSTOMER_FUNDS')
        s=checked(f,doc,raw)
        self.assertEqual(s['status'],'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED')
        self.assertFalse(s['clock_checks'])
    def test_original_line_role_currency_amount_and_period_mismatch(self):
        f=fixture(collection_days=5)
        for key,value in [('role','FEE_CLEARANCE'),('currency','EUR'),('amount','999'),('period_id','renewal'),('transaction_id','other')]:
            doc,raw=controlled(f);s=checked(f,doc,raw,mutate=lambda rows:rows[-1].update({key:value}))
            self.assertEqual(s['status'],'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED')
            self.assertFalse(s['clock_checks'])
    def test_invalid_transaction_binding_and_alias(self):
        f=fixture(collection_days=5)
        for key,value in [('buyer_id','buyer-1'),('cohort_paid_event_id','unrelated'),('period_id','renewal'),('cash_class','RESTRICTED_CUSTOMER_FUNDS'),('currency','EUR'),('amount','NaN')]:
            doc,raw=controlled(f);doc['transaction_events'][-1][key]=value
            s=checked(f,doc,raw)
            self.assertEqual(s['status'],'HOLD_INVALID_TRANSACTION_ROLE_EXPORT')
        doc,raw=controlled(f);src,raw=bind_roles(doc,raw)
        doc['transaction_receipts'][0]['line_locator']=doc['occurrence_receipts'][0]['line_locator']
        s=recover(f,doc,src,raw)['transaction_role_timing']
        self.assertEqual(s['status'],'HOLD_INVALID_TRANSACTION_RECEIPT_MAP')
    def test_late_cash_and_refund_missing_anchor(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        # Move booking earlier without changing generic paid date; actual
        # paid-to-clearance remains 2 days, booking-to-clearance is now 6.
        doc['transaction_events'][0].update(on='2026-12-02',recorded_on='2026-12-02')
        doc['transaction_events'][-1].update(on='2026-12-08',recorded_on='2026-12-08')
        doc['prospects'][0]['cleared'].update(on='2026-12-08',recorded_on='2026-12-08')
        # Original stage row must match too; change exact controlled bytes.
        lines=raw.splitlines()
        import json
        for i,line in enumerate(lines):
            q=json.loads(line)
            if q.get('event_id')=='clear-0':
                q.update(on='2026-12-08',recorded_on='2026-12-08');lines[i]=encode(q)
        raw=b'\n'.join(lines)+b'\n'
        s=checked(f,doc,raw)
        self.assertEqual(s['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertEqual(s['clock_checks'][0]['observed_days'],6)
    def test_actual_aggregate_does_not_manufacture_role_events(self):
        f=fixture();self.assertNotIn('transaction_role_timing',recover_raw(f,ACTUAL_AGGREGATE))
        doc,raw=controlled(f);s=checked(f,doc,raw,wrong_raw=ACTUAL_AGGREGATE)
        self.assertEqual(s['status'],'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED')
        self.assertEqual(s['lineage']['matched_count'],0)
        self.assertFalse(s['clock_checks'])
    def test_old_export_has_explicit_role_hold(self):
        f=fixture();doc,src,raw=dated(f,[(0,1)]*8)
        s=recover(f,doc,src,raw)['transaction_role_timing']
        self.assertEqual(s['status'],'HOLD_NO_TRANSACTION_ROLE_DECLARATIONS')

def diagnostic_only(doc,raw):
    """Controlled exact byte recovery on deliberately changed model scope;
    not a protected-route or real-model positive."""
    import json,hashlib
    from acquisition_cohort import canonical,audit_export,audit_occurrence_lineage,audit_transaction_roles
    scope_hash=hashlib.sha256(canonical(doc['cohort_scope'])).hexdigest()
    records=[json.loads(row) for row in raw.splitlines()]
    for r in records:r['cohort_scope_sha256']=scope_hash
    raw=b'\n'.join(encode(r) for r in records)+b'\n'
    src,actual=bind_roles(doc,raw)
    address=(src['id'],src['sha256']);source={address:actual}
    def span(s):return tuple(int(x) for x in s.split(':')[1].split('-'))
    arithmetic=audit_export(doc,doc['cohort_scope'])
    lineage=audit_occurrence_lineage(doc,('export','0'*64),{address},source,{address},span,arithmetic)
    return audit_transaction_roles(doc,('export','0'*64),{address},source,{address},span,arithmetic,lineage)

class OtherRoleClocks(unittest.TestCase):
    def test_payer_principal_separate_from_fee_and_wrong_amount(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        sc=doc['cohort_scope'];sc['model_mode']='payer_route_one_off'
        sc['stage_timing_terms'].update({'payer_route_contract.route':'COORDINATOR_ADVANCES_REIMBURSED',
            'payer_route_contract.reimbursement_lag_days':2,'payer_route_contract.vendor_amount_per_sale':'8.25'})
        doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE')
        doc['transaction_events'] += [role('advance-0','VENDOR_ADVANCE','2026-12-03',amount='8.25',cash_class='OPERATOR_PRINCIPAL_DISBURSEMENT'),
            role('principal-0','PRINCIPAL_REIMBURSEMENT','2026-12-05',amount='8.25',cash_class='PRINCIPAL_RECOVERY')]
        s=diagnostic_only(doc,raw)
        self.assertEqual(s['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual([r['stage'] for r in s['clock_checks']],['FEE_CLEARANCE','PRINCIPAL_REIMBURSEMENT'])
        doc['transaction_events'][-1]['amount']='8.00'
        s=diagnostic_only(doc,raw)
        self.assertIn('PRINCIPAL_AMOUNT_DISCREPANCY',s['role_discrepancies'])
        # Generic clearance must not stand for principal even if separately
        # claimed fee exists; no generic cleared-count upgrade.
        doc['transaction_events'][-3].update(role='PRINCIPAL_REIMBURSEMENT',cash_class='PRINCIPAL_RECOVERY')
        doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE')
        s=diagnostic_only(doc,raw)
        self.assertEqual(s['status'],'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED')
    def test_batch_payout_clock_not_deposit_and_cancel_refund(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        sc=doc['cohort_scope'];sc['model_mode']='joint_batch'
        sc['stage_timing_terms'].update({'batch_contract.payout_contract.post_acceptance_payout_days':1,'batch_contract.refund_days':2})
        doc['transaction_events'][-1].update(role='BATCH_PAYOUT',cash_class='UNRESTRICTED_BATCH_CASH')
        doc['transaction_events'].append(role('dep-0','RESTRICTED_DEPOSIT','2026-12-04',amount='100',cash_class='RESTRICTED_CUSTOMER_FUNDS'))
        s=diagnostic_only(doc,raw)
        self.assertEqual(s['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual(s['clock_checks'][0]['anchor'],'ACCEPTANCE')
        self.assertEqual(s['clock_checks'][0]['observed_days'],1)
        doc['transaction_events'].append(role('cancel-0','FULL_BATCH_CANCELLATION','2026-12-07'))
        # Contradictory successful acceptance/payout plus cancelled state:
        # cannot infer actual refund, explicitly hold.
        s=diagnostic_only(doc,raw)
        self.assertEqual(s['status'],'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED')
        self.assertTrue(any(r['stage']=='REFUND' for r in s['unresolved_clocks']))
    def test_recurring_period_identity_and_no_renewal_inference(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        sc=doc['cohort_scope'];sc['model_mode']='recurring_initial_cohort'
        sc['stage_timing_terms']['recurring_contract.periods']=[dict(id='initial',acceptance_lag_days=1),dict(id='renew1',acceptance_lag_days=2)]
        for e in doc['transaction_events']:e['period_id']='initial'
        s=diagnostic_only(doc,raw)
        self.assertEqual(s['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual(s['clock_checks'][1]['bound_days'],5)
        doc['transaction_events'][-1]['period_id']='renew1'
        self.assertEqual(diagnostic_only(doc,raw)['status'],'HOLD_INVALID_TRANSACTION_ROLE_EXPORT')
