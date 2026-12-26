"""Controlled transport boundary and exact physical receipt byte tests."""
import copy, hashlib, os, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import plan_integration as p
import qualification
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import prepare,invoke,identity
from test_plan_review_response import shaped

def recovered_case(translation=False):
    s,_,proposal,g,refs,target,response=prepare(translation)
    req=target['current_request']
    body=shaped(req)
    data=b'one\nsecond\nthird\n'
    ref={'kind':'external_receipt','id':'controlled-doc','sha256':hashlib.sha256(data).hexdigest()}
    body['checks']['local:price']['support_evidence']=[ref]
    body['checks']['local:cost_per_sale']['counterevidence']=[ref]
    response['plan_review_response']=body
    auth=SimpleNamespace(authenticated_response=lambda *a,**k:(response,identity()))
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.dict(sys.modules,review_authority=auth):
        out=invoke(s,proposal,g,refs,[target['fingerprint']+':43'])
    route=out['proposals'][0]['gb2_binding']['plan_review_resolution']
    receipt=out['gb2_integration']['plan_review_receipts'][0]
    return target,receipt,route,dict(id=ref['id'],sha256=ref['sha256'],data=data)

class PlanReceiptRecovery(unittest.TestCase):
    def test_current_both_routes_bind_exact_bytes_without_certifying_claim(self):
        for translation in (False,True):
            t,r,route,doc=recovered_case(translation)
            result=p.bind_plan_review_receipt_bytes(t,r,route,[doc])
            self.assertEqual(result['status'],'ALL_REQUESTED_BYTES_MATCH_ONLY')
            self.assertEqual(result['matched_count'],1)
            self.assertEqual(result['receipts'][0]['check_roles'],route['external_receipt_requirements'][0]['check_roles'])
            self.assertFalse(result['execution_authorized'])
            self.assertFalse(result['evidence_verified'])
            self.assertFalse(result['independent_lineage_verified'])
            self.assertFalse(result['receipt_authenticated'])
    def test_missing_or_bad_bytes_do_not_complete(self):
        t,r,route,doc=recovered_case()
        self.assertEqual(p.bind_plan_review_receipt_bytes(t,r,route,[])['status'],'HOLD_MISSING_OR_INVALID_RECEIPT_BYTES')
        for docs in ([dict(doc,data=b'changed')],[dict(doc,id='unknown')],[doc,doc],[dict(doc,sha256='a'*64)],[dict(doc,data='not bytes')]):
            a=p.bind_plan_review_receipt_bytes(t,r,route,docs)
            self.assertNotEqual(a['status'],'ALL_REQUESTED_BYTES_MATCH_ONLY')
            self.assertFalse(a['execution_authorized'])
    def test_stale_tampered_and_held_reviews_never_resolve(self):
        t,r,route,doc=recovered_case()
        for change in ('target','response','route','comment','identity','held','validation'):
            tt,rr,qq=copy.deepcopy((t,r,route))
            if change=='target':tt['review_purpose']='new'
            if change=='response':rr['review_response']['plan_review_response']['cheapest_real_world_test']='Different action proposed'
            if change=='route':qq['external_receipt_requirements']=[]
            if change=='comment':rr['comment_id']=44
            if change=='identity':rr['review_identity']['reviewer_id']=99
            if change=='held':rr['status']='AUTHENTICATED_COMMENT_CLAIM_HELD_INVALID_REFERENCE_SET'
            if change=='validation':rr['validation']['valid_response']=False
            x=p.bind_plan_review_receipt_bytes(tt,rr,qq,[doc])
            self.assertEqual(x['status'],'HOLD_INVALID_CURRENT_REVIEW_BINDING',change)
            self.assertFalse(x['execution_authorized'])
    def test_no_receipts_is_explicit_not_complete(self):
        s,_,proposal,g,refs,t,response=prepare()
        response['plan_review_response']=shaped(t['current_request'])
        auth=SimpleNamespace(authenticated_response=lambda *a,**k:(response,identity()))
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.dict(sys.modules,review_authority=auth):
            out=invoke(s,proposal,g,refs,[t['fingerprint']+':43'])
        r=out['gb2_integration']['plan_review_receipts'][0];route=out['proposals'][0]['gb2_binding']['plan_review_resolution']
        self.assertEqual(p.bind_plan_review_receipt_bytes(t,r,route,[])['status'],'HOLD_NO_EXTERNAL_RECEIPTS_REQUESTED')
    def test_current_request_byte_coverage_is_exposed_in_actual_routing(self):
        t,r,route,doc=recovered_case()
        self.assertEqual(route['receipt_byte_binding']['status'],'HOLD_MISSING_OR_INVALID_RECEIPT_BYTES')
        self.assertEqual(route['receipt_byte_binding']['missing_count'],1)
    def test_actual_unqualified_ledger_has_no_recovery_route(self):
        if not os.environ.get('GOAL2_REAL_LEDGER'):self.skipTest('Requires actual ledger')
        _,_,proposal,g,refs,t,_=prepare()
        out=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),proposal,g,refs,[t['fingerprint']+':43'])
        self.assertNotIn('plan_review_resolution',out['proposals'][0]['gb2_binding'])
        self.assertIsNone(out['gb2_integration']['selected_plan'])

def funded_recovered_case(data,invalid_span=False):
    from test_cash_allocation_review import funded_fit
    from test_plan_review_response import synthetic_pass_shape
    s,proposal,g,_=funded_fit();packet=qualification.review_packets(s)[0]
    refs=[packet['fingerprint']+':42']
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        out=invoke(s,proposal,g,refs)
    t=out['proposals'][0]['gb2_binding']['protected_plan_review_request']
    req=t['current_request'];body=synthetic_pass_shape(req)
    key=req['review_response_schema']['cash_allocation_contract']['opening_funding']['check_id']
    check=body['checks'][key]
    ref={'kind':'external_receipt','id':'controlled-archive-address','sha256':hashlib.sha256(data).hexdigest()}
    check['support_evidence'].append(ref)
    for i,row in enumerate(check['cash_allocations'],1):
        line=100000 if invalid_span and i==1 else i
        row.update(receipt=ref,line_locator=f'lines:{line}-{line}')
    response={'protocol':t['response_protocol'],'protected_request_fingerprint':t['fingerprint'],'plan_review_response':body}
    auth=SimpleNamespace(authenticated_response=lambda *a,**k:(response,identity()))
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.dict(sys.modules,review_authority=auth):
        out=invoke(s,proposal,g,refs,[t['fingerprint']+':43'])
    return t,out['gb2_integration']['plan_review_receipts'][0],out['proposals'][0]['gb2_binding']['plan_review_resolution'],dict(id=ref['id'],sha256=ref['sha256'],data=data)

class AllocationRecovery(unittest.TestCase):
    def test_exact_captured_archive_is_not_proof_of_claimed_funding(self):
        # Captured actual negative replay, not a cash receipt. Exact physical
        # lines can match while the asserted dollar amounts are entirely false.
        data=Path(__file__).with_name('goal2_receipt_role_replay_receipt.json').read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),'8d6ed50b612675ff8f553e6de9549d5e04d17316f4e120938975d64afa399da7')
        for invalid in (False,True):
            t,r,route,doc=funded_recovered_case(data,invalid)
            x=p.bind_plan_review_receipt_bytes(t,r,route,[doc])
            self.assertEqual(x['status'],'HOLD_MISSING_OR_INVALID_RECEIPT_BYTES')
            row=next(a for a in x['receipts'] if a['id']==doc['id'])
            self.assertTrue(row['exact_bytes_match'])
            self.assertEqual(row['status'],'ALLOCATION_SPAN_UNRESOLVED' if invalid else 'EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY')
            self.assertEqual(len(row['allocation_spans']),4)
            self.assertEqual(row['allocation_spans'][0]['status'],'SPAN_UNRESOLVED' if invalid else 'SPAN_MATCH_ONLY')
            self.assertFalse(x['semantic_scope_verified'])
            self.assertFalse(x['execution_authorized'])
    def test_nontext_bytes_with_claimed_text_locator_do_not_resolve(self):
        t,r,route,doc=funded_recovered_case(b'\xff\n\xff\n\xff\n\xff\n')
        x=p.bind_plan_review_receipt_bytes(t,r,route,[doc])
        row=next(a for a in x['receipts'] if a['id']==doc['id'])
        self.assertTrue(row['exact_bytes_match'])
        self.assertEqual(row['status'],'ALLOCATION_SPAN_UNRESOLVED')
        self.assertEqual(x['invalid_count'],1)
