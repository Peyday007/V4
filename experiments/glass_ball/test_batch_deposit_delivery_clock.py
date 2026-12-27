"""Controlled joint-batch scope, exact original records; no live transactions."""
import json
import unittest
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_role_clock import diagnostic_only, checked, role
from test_acquisition_role_cash import batch
from test_acquisition_event_lineage import encode


def move(doc,raw,changes):
    for e in doc['transaction_events']:
        if e['event_id'] in changes:
            d=changes[e['event_id']];e.update(on=d,recorded_on=d)
    for buyer in doc['prospects']:
        for e in (buyer[k] for k in ('contact','reply','paid','accepted','cleared','refund')):
            if e and e['id'] in changes:
                d=changes[e['id']];e.update(on=d,recorded_on=d)
    lines=raw.splitlines()
    for i,line in enumerate(lines):
        r=json.loads(line)
        if r.get('event_id') in changes:
            d=changes[r['event_id']];r.update(on=d,recorded_on=d);lines[i]=encode(r)
    return b'\n'.join(lines)+b'\n'


class JointBatchDepositDeliveryClock(unittest.TestCase):
    def test_late_deposit_not_hidden_by_timely_payout(self):
        f=fixture(collection_days=1);doc,raw=batch(f)
        self.assertEqual(diagnostic_only(doc,raw)['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        raw=move(doc,raw,{'dep-0':'2026-12-05','commit-0':'2026-12-05'})
        tx=diagnostic_only(doc,raw)
        self.assertEqual(tx['lineage']['matched_count'],6)
        self.assertEqual(tx['cash_reconciliation']['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertEqual([(c['anchor'],c['stage'],c['bound_days'],c['observed_days'])
            for c in tx['clock_checks'] if c['discrepancy']],[('BOOKING','RESTRICTED_DEPOSIT',1,2)])
        self.assertFalse(tx['execution_authorized'])

    def test_supplier_to_accepted_batch_separate_from_payout_bound(self):
        f=fixture(collection_days=5);doc,raw=batch(f)
        scope=doc['cohort_scope'];scope['stage_timing_terms']['batch_contract.fulfillment_days']=1
        self.assertEqual(diagnostic_only(doc,raw)['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        scope['stage_timing_terms']['batch_contract.fulfillment_days']=0
        tx=diagnostic_only(doc,raw)
        self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertEqual([(c['anchor'],c['stage'],c['bound_days'],c['observed_days'])
            for c in tx['clock_checks'] if c['discrepancy']],[('SUPPLIER_COMMITMENT','ACCEPTANCE',0,1)])
        scope['stage_timing_terms']['batch_contract.fulfillment_days']=1
        doc['transaction_events']=[e for e in doc['transaction_events'] if e['role']!='SUPPLIER_COMMITMENT']
        tx=diagnostic_only(doc,raw)
        self.assertEqual(tx['status'],'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED')
        self.assertTrue(any(c.get('anchor')=='SUPPLIER_COMMITMENT' for c in tx['unresolved_clocks']))

    def test_cancelled_funded_unit_cannot_clear_deposit_after_cutoff(self):
        f=fixture(collection_days=5);doc,raw=batch(f)
        row=doc['prospects'][0]
        row.update(accepted=None,cleared=None,refund=dict(id='refund-0',on='2026-12-05',recorded_on='2026-12-05'))
        doc['occurrence_receipts']=[r for r in doc['occurrence_receipts'] if r['event_id'] not in ('accept-0','clear-0')]
        orig=next(json.loads(line) for line in raw.splitlines() if json.loads(line).get('event_id')=='paid-0')
        raw+=encode(dict(orig,stage='refund',event_id='refund-0',on='2026-12-05',recorded_on='2026-12-05'))+b'\n'
        doc['occurrence_receipts'].append(dict(event_id='refund-0',receipt=doc['occurrence_receipts'][0]['receipt'],
            line_locator=f'lines:{len(raw.splitlines())}-{len(raw.splitlines())}'))
        doc['transaction_events']=[e for e in doc['transaction_events'] if e['event_id'] not in ('accept-0','clear-0','commit-0')]
        doc['transaction_events'] += [role('cancel-0','FULL_BATCH_CANCELLATION','2026-12-04'),
            role('refund-0','REFUND','2026-12-05',amount='900',cash_class='CUSTOMER_REFUND')]
        ok=diagnostic_only(doc,raw)
        self.assertEqual(ok['cash_reconciliation']['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertEqual(ok['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY') # refund still a separate liability hold
        doc['transaction_events'][-2].update(on='2026-12-03',recorded_on='2026-12-03')
        tx=diagnostic_only(doc,raw)
        self.assertIn('CHRONOLOGY:RESTRICTED_DEPOSIT>FULL_BATCH_CANCELLATION',tx['role_discrepancies'])
        self.assertEqual(tx['cash_reconciliation']['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        self.assertIn('BATCH_CANCELLATION_BEFORE_DEPOSIT',[i['code'] for i in tx['cash_reconciliation']['issues']])
        self.assertFalse(tx['execution_authorized'])

    def test_real_aggregate_remains_not_batch_payment_evidence(self):
        f=fixture(collection_days=5);doc,raw=batch(f)
        # Changed control scope cannot be made into actual paid batch events.
        # Use separately byte-bound typed one-off fixture to check actual bytes.
        from test_acquisition_role_clock import controlled
        doc,raw=controlled(f)
        self.assertEqual(checked(f,doc,raw,wrong_raw=ACTUAL_AGGREGATE)['status'],
                         'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED')

if __name__=='__main__':unittest.main()
