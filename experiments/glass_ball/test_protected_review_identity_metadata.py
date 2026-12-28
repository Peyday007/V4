"""Controlled identity metadata and existing G2 review consumers (not real reviews)."""
import os
from pathlib import Path
from unittest.mock import patch
import unittest
import plan_integration as integration
import qualification
import whole_plan_review as whole
from test_candidate_review_bridge import fixture, verified
from test_candidate_review_set_alignment import two_packets, addresses
from test_protected_plan_review_bridge import prepare, identity, invoke
from test_whole_plan_originals import fixture as whole_fixture

BAD_METADATA=(
    {'created_at':'not-a-time'},
    {'created_at':'2026-02-30T14:00:00Z'},
    {'created_at':'2026-12-25T14:00:00+00:00'},
    {'comment_body_sha256':'not-a-hash'},
    {'comment_body_sha256':None},
    {'comment_body_sha256':'A'*64},
)
class ProtectedReviewIdentityMetadata(unittest.TestCase):
    def test_bad_candidate_metadata_holds_entire_set(self):
        _,p,q,_,_=two_packets()
        refs=addresses((p,42),(q,43))
        for bad in BAD_METADATA:
            with self.subTest(bad=bad):
                def gate(packet,comment_id,issue_number):
                    r=verified(packet,comment_id,issue_number)
                    if comment_id==43:r['review_identity'].update(bad)
                    return r
                with patch.object(qualification,'verify_independent_review',side_effect=gate) as read:
                    records,qualified=integration.candidate_review_receipts([p,q],refs)
                    self.assertEqual(read.call_count,2)
                self.assertEqual(qualified,{})
                self.assertTrue(all(not r['candidate_qualification_authenticated'] for r in records))
                self.assertEqual(records[1]['status'],'PROTECTED_RECEIPT_IDENTITY_OR_PACKET_MISMATCH')
    def test_valid_legacy_and_digest_candidate_remain_routable(self):
        _,p,q,_,_=two_packets()
        refs=addresses((p,42),(q,43))
        def gate(packet,comment_id,issue_number):
            r=verified(packet,comment_id,issue_number)
            if comment_id==43:r['review_identity']['comment_body_sha256']='a'*64
            return r
        with patch.object(qualification,'verify_independent_review',side_effect=gate):
            records,qualified=integration.candidate_review_receipts([p,q],refs)
        self.assertEqual(set(qualified),{p['fingerprint'],q['fingerprint']})
        self.assertEqual(records[1]['g1_review_receipt']['review_identity']['comment_body_sha256'],'a'*64)
    def test_local_protected_claim_rejects_malformed_present_digest(self):
        s,p,gproposal,g,refs,target,response=prepare()
        for bad in BAD_METADATA[-3:]:
            with self.subTest(bad=bad),patch.object(qualification,'verify_independent_review',side_effect=verified),patch('review_authority.authenticated_response',return_value=(response,dict(identity(),**bad))) as read:
                out=invoke(s,gproposal,g,refs,[target['fingerprint']+':43'])
                self.assertEqual(read.call_count,1)
                r=out['gb2_integration']['plan_review_receipts'][0]
                self.assertFalse(r['review_identity_authenticated'])
                self.assertFalse(out['execution_authorized'])
    def test_whole_protected_claim_rejects_malformed_present_digest(self):
        f,run,m,o,q,response,claim,rec=whole_fixture()
        for bad in BAD_METADATA[-3:]:
            with self.subTest(bad=bad),patch('review_authority.authenticated_response',return_value=(response,dict(claim['review_identity'],**bad))) as read:
                r=whole.protected_claim(f[2],[f[1]],o,q['fingerprint']+':44')
                self.assertEqual(read.call_count,1)
                self.assertFalse(r['review_identity_authenticated'])
                self.assertFalse(r['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual negative ledger required')
    def test_actual_negative_never_reads_review_metadata(self):
        s,p,proposal,g=fixture()
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no protected read')) as read:
            out=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),proposal,g,[p['fingerprint']+':42'])
            read.assert_not_called()
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(out['execution_authorized'])
