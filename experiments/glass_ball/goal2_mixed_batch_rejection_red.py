"""Controlled diagnostic, not actual market receipts or an execution test."""
from copy import deepcopy
import json
from test_joint_batch_rejection_original import rejection_case, gate
from test_joint_batch_refund_exposure import change_refund_day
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

if __name__ == '__main__':
    doc,raw=mixed_case()
    outcome=gate(doc,raw)
    print(json.dumps({k:outcome.get(k) for k in ('status','issues','funded_unit_count','refunded_unit_count',
        'declared_amounts','declared_refund_exposure','execution_authorized')},indent=2,sort_keys=True))
