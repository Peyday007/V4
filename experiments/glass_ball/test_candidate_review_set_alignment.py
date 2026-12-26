"""Synthetic protected review-set controls. No real review, network or authority."""
import copy
import unittest
from unittest.mock import patch

import plan_integration as integration
import qualification
from contextlib import contextmanager
from types import SimpleNamespace
import sys
from test_candidate_review_bridge import fixture, verified
from test_protected_plan_review_bridge import invoke

HELD='HOLD_UNRESOLVED_PROTECTED_REVIEW_REFERENCE_SET'
PASS_HELD='AUTHENTICATED_PACKET_REVIEW_HELD_INVALID_REFERENCE_SET'


def two_packets():
    state, original, proposal, goal=fixture()
    book=state['investigations']
    book['candidates']['second_freight']=copy.deepcopy(book['candidates']['freight'])
    book['dossiers']['second_freight']=copy.deepcopy(book['dossiers']['freight'])
    first,second=qualification.review_packets(state)
    assert first==original
    return state,first,second,proposal,goal


def response(packet,decision):
    checks={k:{'supported':True,'finding_ids':[i],'reason':'Controlled fixture scope check only'}
            for k,i in [('economics','price'),('demand','demand'),('acquisition','acquisition_gate'),
                        ('cash_timing','cash_timing'),('obligations','obligation_gate'),
                        ('startup_and_capacity','fulfillment')]}
    if decision!='PASS':checks['demand']['supported']=False
    return {'fingerprint':packet['fingerprint'],'decision':decision,'checks':checks,
            'cheapest_real_world_test':'Controlled fixture only, no actual customer contact.'}


def addresses(*pairs):
    return [p['fingerprint']+':'+str(i) for p,i in pairs]


def transport(rows,*,malformed=None,unavailable=None):
    def fetch(comment_id,*,issue_number):
        if comment_id==unavailable:raise OSError('controlled transport failure')
        body=rows[comment_id]
        identity={'comment_id':comment_id,'reviewer_id':7,'issue_number':issue_number,
                  'created_at':'2026-12-25T14:00:00Z'}
        if comment_id==malformed:identity['reviewer_id']=None
        return body,identity
    return fetch



@contextmanager
def controlled_authority(fetch=None):
    """At the owned boundary use the exact G1 shape validator and mock
    transport/receipt authority. Never supply real credentials or accept
    this fixture as a real independent review."""
    auth=SimpleNamespace()
    def verifier(packet,ident,issue_number=2):
        body,identity=auth.authenticated_response(ident,issue_number=issue_number)
        receipt=qualification.validate_review_response(packet,body)
        if not receipt['valid_response']:return receipt
        return dict(receipt,independently_verified=receipt['decision']=='PASS',
                    authority='AUTHENTICATED_PACKET_BOUND_INDEPENDENT_REVIEW',
                    review_identity=identity,fingerprint=packet['fingerprint'])
    with patch.object(auth,'authenticated_response',side_effect=fetch,create=True) as get,patch.dict(sys.modules,review_authority=auth):
        with patch.object(qualification,'verify_independent_review',
                          side_effect=getattr(qualification,'verify_independent_review',None) or verifier,create=True):
            yield get

class CandidateReviewSetAlignment(unittest.TestCase):
    def assert_held(self,records,qualified,expected_invalid):
        self.assertEqual(qualified,{})
        self.assertEqual(len(records),2)
        self.assertTrue(all(not r['candidate_qualification_authenticated'] for r in records))
        self.assertTrue(all(r['candidate_review_set_status']==HELD for r in records))
        by_id={r['comment_id']:r for r in records}
        self.assertEqual(by_id[42]['status'],PASS_HELD)
        self.assertEqual(by_id[42]['individual_authenticated_review_status'],'AUTHENTICATED_PACKET_REVIEW_PASS')
        self.assertTrue(by_id[42]['g1_review_receipt']['independently_verified'])
        self.assertEqual(by_id[42]['g1_review_receipt']['review_identity']['comment_id'],42)
        self.assertEqual(by_id[43]['status'],expected_invalid)

    def test_misaddressed_reject_holds_entire_submitted_set(self):
        _,p,q,_,_=two_packets()
        for order in (addresses((p,42),(q,43)),addresses((q,43),(p,42))):
            rows={42:response(p,'PASS'),43:response(p,'REJECT')}
            with self.subTest(order=order),controlled_authority(transport(rows)) as get:
                records,qualified=integration.candidate_review_receipts([p,q],order)
                self.assertEqual(get.call_count,2)
                self.assert_held(records,qualified,'PROTECTED_RESPONSE_NOT_VALID')

    def test_unavailable_malformed_and_invalid_receipts_cannot_select_favorable_subset(self):
        _,p,q,_,_=two_packets();refs=addresses((p,42),(q,43))
        rows={42:response(p,'PASS'),43:response(q,'PASS')}
        for call,expected in ((transport(rows,unavailable=43),'PROTECTED_REVIEW_UNAVAILABLE_OR_NOT_AUTHENTICATED'),
                              (transport(rows,malformed=43),'PROTECTED_RECEIPT_IDENTITY_OR_PACKET_MISMATCH'),
                              (transport(dict(rows) | {43:{}}),'PROTECTED_RESPONSE_NOT_VALID')):
            with self.subTest(expected=expected),controlled_authority(call):
                self.assert_held(*integration.candidate_review_receipts([p,q],refs),expected)

    def test_valid_disjoint_dispositions_are_not_blocked_and_stale_address_is(self):
        _,p,q,_,_=two_packets();refs=addresses((p,42),(q,43))
        for decision in ('PASS','REJECT','NEEDS_EVIDENCE'):
            rows={42:response(p,'PASS'),43:response(q,decision)}
            with self.subTest(decision=decision),controlled_authority(transport(rows)):
                records,qualified=integration.candidate_review_receipts([p,q],refs)
                self.assertEqual([r['status'] for r in records],['AUTHENTICATED_PACKET_REVIEW_PASS','AUTHENTICATED_PACKET_REVIEW_'+decision])
                self.assertEqual(set(qualified),{p['fingerprint'],q['fingerprint']} if decision=='PASS' else {p['fingerprint']})
        with controlled_authority() as get:
            records,qualified=integration.candidate_review_receipts([p,q],[refs[0],'a'*64+':43'])
            self.assertEqual(records[0]['status'],'REVIEW_PACKET_NOT_CURRENT');self.assertFalse(qualified)
            get.assert_not_called()

    def test_held_set_never_dispatches_protected_plan_review(self):
        s,p,q,proposal,goal=two_packets()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            clean=invoke(s,proposal,goal,addresses((p,42)))
        target=clean['proposals'][0]['gb2_binding']['protected_plan_review_request']['fingerprint']
        self.assertEqual(clean['gb2_integration']['authenticated_qualified_count'],1)
        rows={42:response(p,'PASS'),43:response(p,'REJECT')}
        with controlled_authority(transport(rows)) as get:
            result=invoke(s,proposal,goal,addresses((p,42),(q,43)),[target+':44'])
            self.assertEqual([c.args[0] for c in get.call_args_list],[42,43])
        info=result['gb2_integration'];link=result['proposals'][0]['gb2_binding']
        self.assertEqual(info['authenticated_qualified_count'],0)
        self.assertEqual(info['review_pending_count'],2)
        self.assertEqual(info['candidate_review_reference_set_status'],HELD)
        self.assertIn('Resolve the invalid',info['next_action'])
        self.assertFalse(link.get('candidate_qualification_authenticated',False))
        self.assertNotIn('protected_plan_review_request',link)
        self.assertFalse(info['plan_review_receipts'][0]['review_identity_authenticated'])
        self.assertIsNone(info['selected_plan']);self.assertFalse(result['execution_authorized'])
