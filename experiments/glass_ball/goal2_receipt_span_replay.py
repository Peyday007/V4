"""Actual retained illustrative E2 archive and immutable GB2 ledger controls.
No original transaction receipt or independent adjudication is supplied.
"""
import copy
import hashlib
import json
import sys
from pathlib import Path
import plan_integration as p
import qualification
from test_cash_allocation_review import funded_fit
from test_plan_review_response import synthetic_pass_shape
from test_plan_integration import invoke

def main(ledger,archive):
    raw=archive.read_bytes(); sha=hashlib.sha256(raw).hexdigest()
    assert sha=='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'
    lines=raw.split(b'\n')
    assert b'spend: review' in lines[26] and b'340.00' in lines[26]
    assert b'cost already counted' in lines[31]
    assert b'total spending' in lines[28] and b'487.00' in lines[28]
    span27=p.receipt_span_bytes(raw,sha,'lines:27-27')
    span32=p.receipt_span_bytes(raw,sha,'lines:32-32')
    span_parent=p.receipt_span_bytes(raw,sha,'lines:26-29')
    _,proposal,goal,req=funded_fit()
    base=synthetic_pass_shape(req);check=base['checks']['proof:opening_funding']
    paid=next(r for r in check['cash_allocations'] if r['funding_term']=='prior_goal_spent')
    held=next(r for r in check['cash_allocations'] if r['funding_term']=='prior_goal_held_unpaid')
    ref={'kind':'external_receipt','id':'archived-E2-illustration-not-a-receipt','sha256':sha}
    alias=dict(ref,id='same-archive-alternate-address')
    check['support_evidence'].extend([ref,alias])
    paid.update(amount='340',receipt=ref,line_locator='lines:27-27',posting_id='synthetic-paid-review')
    check['cash_allocations'].append(dict(paid,amount='147',line_locator='lines:22-26',posting_id='synthetic-other-paid'))
    # Intentionally false semantic claim: actual line 32 states cost already
    # counted. A disjoint byte span cannot make this an independently verified
    # paid/held receipt, and the complete shape is UNVERIFIED only.
    held.update(receipt=alias,line_locator='lines:32-32')
    check['cash_allocations'].sort(key=lambda r:(r['effective_date'],r['posting_id']))
    disjoint=p.validate_plan_review_response(req,base)
    assert disjoint['valid_response'] and not disjoint['evidence_verified'] and not disjoint['execution_authorized']
    tampered=copy.deepcopy(base)
    row=next(r for r in tampered['checks']['proof:opening_funding']['cash_allocations'] if r['funding_term']=='prior_goal_held_unpaid')
    row['line_locator']='lines:26-29'
    overlap=p.validate_plan_review_response(req,tampered)
    assert not overlap['valid_response']
    legacy=copy.deepcopy(base);legacy['protocol']='gb1_plan_review_response_v3'
    assert not p.validate_plan_review_response(req,legacy)['valid_response']
    try:p.receipt_span_bytes(raw+b'changed',sha,'lines:27-27')
    except ValueError: changed_digest_refused=True
    else: raise AssertionError('mutated bytes accepted')
    # Exact paid research input remains negative; no fabricated current packet.
    ledger_sha=hashlib.sha256(ledger.read_bytes()).hexdigest()
    assert ledger_sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    state=json.loads(ledger.read_bytes());assert not qualification.review_packets(state)
    proposal['gb2_binding']['candidate']='freight_brokerage'
    out=invoke(ledger,[proposal],goal)
    i=out['gb2_integration']
    assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not out['execution_authorized']
    return {'classification':'Preserved actual archive bytes, illustrative E2 T1 scenario not transactions; synthetic allocation claims and exact real failed GB2 input',
            'archive_sha256':sha,'archive_review_line_literal':lines[26].decode(),'archive_open_obligation_literal':lines[31].decode(),
            'byte_integrity':[span27,span32,span_parent],'changed_digest_refused':changed_digest_refused,
            'controlled_disjoint_false_semantic_claim':{'valid_shape':disjoint['valid_response'],'evidence_verified':False,'note':'Line 32 says cost already counted; separate claimed held expense is not established by disjoint byte spans.'},
            'controlled_overlapping_claim':{'valid_shape':overlap['valid_response'],'reason':overlap.get('reason'),'same_document_digest_distinct_address':True},
            'old_protocol_refused':True,'actual_ledger_sha256':ledger_sha,'actual_qualified_count':0,
            'actual_freight_binding_status':out['proposals'][0]['gb2_binding']['status'],
            'selected_plan':None,'execution_authorized':False,'protected_receipt_transport_available':False}

if __name__=='__main__':
    print(json.dumps(main(Path(sys.argv[1]),Path(sys.argv[2])),indent=2,sort_keys=True))
