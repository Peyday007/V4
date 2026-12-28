"""Controlled G1 adapter transport regressions; no real reviewer or effects."""
import io
import json
import os
import unittest
from unittest.mock import patch
import review_authority as authority
from goal2_g1_review_original_digest_regression import ENV, raw_record, digest
from test_candidate_review_bridge import fixture
from test_candidate_review_set_alignment import response
from test_protected_plan_review_bridge import invoke

class StrictProtectedOriginal(unittest.TestCase):
    def test_reject_ambiguous_and_unrepresentable_originals(self):
        for body in ('{"decision":"REJECT","decision":"PASS"}',
                     '{"checks":{"demand":{"pass":false,"pass":true}}}',
                     '{"value":NaN}', '{"value":Infinity}', '{"value":1e999}',
                     '{"value":1.00000000000000001}', '{"reason":"\\ud800"}'):
            with self.subTest(body=body),patch.dict(os.environ,ENV,clear=True):
                with self.assertRaises(ValueError):
                    authority.authenticated_response(42,issue_number=2,fetch=lambda _:raw_record(body))

    def test_valid_original_still_hashes_exact_bytes(self):
        body=' {"value":0.125, "reason":"café", "n":100000000000000000001} '
        with patch.dict(os.environ,ENV,clear=True):
            result,who=authority.authenticated_response(42,issue_number=2,fetch=lambda _:raw_record(body))
        self.assertEqual(result,{'value':0.125,'reason':'café','n':100000000000000000001})
        self.assertEqual(who['comment_body_sha256'],digest(body))

    def test_duplicate_decision_cannot_promote_candidate_through_real_g2_consumer(self):
        state,p,proposal,goal=fixture()
        body=json.dumps(response(p,'PASS'))
        self.assertIn('"decision": "PASS"',body)
        body=body.replace('"decision": "PASS"','"decision": "REJECT", "decision": "PASS"',1)
        with patch.dict(os.environ,ENV,clear=True),patch.object(authority,'urlopen',return_value=io.BytesIO(json.dumps(raw_record(body)).encode())) as get:
            o=invoke(state,proposal,goal,[p['fingerprint']+':42'])
        self.assertEqual(get.call_count,1)
        self.assertEqual(o['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(o['execution_authorized'])

if __name__=='__main__':unittest.main()
