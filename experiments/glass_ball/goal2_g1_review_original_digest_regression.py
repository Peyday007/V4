"""Controlled protected review transport against exact G1 and G2 boundaries.

No authenticated account, genuine qualifying candidate, network or effects.
The G1-owned adapter extension is rehearsed separately from the G2 release.
"""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import qualification
import review_authority as authority
from test_candidate_review_bridge import fixture
from test_candidate_review_set_alignment import response
from test_protected_plan_review_bridge import invoke

ENV={'GB2_APPROVED_REVIEWER_IDS':'7','GB2_REVIEW_PRODUCER_ID':'22',
     'GB2_REVIEW_READ_TOKEN':'controlled-local-test-token'}
def raw_record(body,id=42,reviewer=7):
    return {'id':id,'issue_url':'https://api.github.com/repos/Peyday007/V4/issues/2',
            'user':{'id':reviewer},'created_at':'2026-12-25T14:00:00Z',
            'updated_at':'2026-12-25T14:00:00Z','body':body}
def digest(body):return hashlib.sha256(body.encode('utf-8')).hexdigest()

class G1AdapterHandoff(unittest.TestCase):
    def test_raw_authenticated_body_not_canonical_json_hash(self):
        body=' { "reason": "café" }\r\n'
        other=json.dumps(json.loads(body),ensure_ascii=True)
        with patch.dict(os.environ,ENV,clear=True):
            a,who=authority.authenticated_response(42,issue_number=2,fetch=lambda _:raw_record(body))
            b,other_who=authority.authenticated_response(42,issue_number=2,fetch=lambda _:raw_record(other))
            self.assertEqual(a,b)
            self.assertEqual(who['comment_body_sha256'],digest(body))
            self.assertEqual(other_who['comment_body_sha256'],digest(other))
            self.assertNotEqual(who,other_who)
            self.assertNotIn('body',who)
            with self.assertRaises(ValueError):
                authority.authenticated_response(42,issue_number=2,
                    fetch=lambda _:dict(raw_record(body),updated_at='edited'))
            with self.assertRaises(ValueError):
                authority.authenticated_response(42,issue_number=2,fetch=lambda _:raw_record(body,reviewer=22))

    def test_single_protected_read_binds_current_candidate_reason_to_plan_address(self):
        s,p,proposal,goal=fixture()
        a=response(p,'PASS'); b=copy.deepcopy(a);b['checks']['demand']['reason']='Different controlled evidence evaluation'
        bodies=[json.dumps(a,ensure_ascii=False),json.dumps(b,ensure_ascii=False)]
        out=[];identities=[]
        with patch.dict(os.environ,ENV,clear=True):
            for body in bodies:
                with patch.object(authority,'urlopen',return_value=io.BytesIO(json.dumps(raw_record(body)).encode())) as get:
                    o=invoke(s,proposal,goal,[p['fingerprint']+':42'])
                    self.assertEqual(get.call_count,1)
                v=o['gb2_integration']['candidate_review_receipts'][0]['g1_review_receipt']
                self.assertTrue(v['independently_verified'])
                identities.append(v['review_identity'])
                self.assertFalse(o['execution_authorized'])
                out.append(o['proposals'][0]['gb2_binding']['protected_plan_review_request'])
            self.assertNotEqual(out[0]['fingerprint'],out[1]['fingerprint'])
            self.assertEqual(out[0]['current_request']['fingerprint'],out[1]['current_request']['fingerprint'])
            for body,who in zip(bodies,identities):
                self.assertEqual(who['comment_body_sha256'],digest(body))
            # Stale local protected target is not allowed to trigger another read.
            with patch.object(authority,'urlopen',return_value=io.BytesIO(json.dumps(raw_record(bodies[1])).encode())) as get:
                o=invoke(s,proposal,goal,[p['fingerprint']+':42'],[out[0]['fingerprint']+':43'])
                self.assertEqual(get.call_count,1)
            self.assertFalse(o['gb2_integration']['plan_review_receipts'][0]['review_identity_authenticated'])
            self.assertFalse(o['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact real negative ledger required')
    def test_actual_negative_never_performs_candidate_comment_read(self):
        s,p,proposal,goal=fixture()
        with patch.object(authority,'urlopen',side_effect=AssertionError('must not read')) as get:
            o=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),proposal,goal,[p['fingerprint']+':42'])
            get.assert_not_called()
        self.assertEqual(o['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(o['execution_authorized'])

if __name__=='__main__':unittest.main()
