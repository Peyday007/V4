"""Controlled trusted-coordinator interface tests; no actual review or effects."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import json
import os
import unittest

import qualification
import runtime
from test_objective_fit_packet import ObjectiveFitPacket


def fixture():
    s,packet,p,g=ObjectiveFitPacket().feasible()
    return s,packet,p,g


def invoke(s,proposal,goal,refs):
    with TemporaryDirectory() as tmp:
        root=Path(tmp);state=root/'state.json';p=root/'proposals.json';g=root/'goal.json'
        if isinstance(s,Path):state=s
        else:state.write_text(json.dumps(s))
        p.write_text(json.dumps([proposal]));g.write_text(json.dumps(goal))
        with patch('runtime.ask',side_effect=AssertionError('No model calls')):
            return runtime.gb1(SimpleNamespace(state=str(state),goal=str(g),proposals=str(p),
                gb1_candidate_review=refs))


def verified(packet,comment_id,issue_number=2):
    return {'valid_response':True,'independently_verified':True,'decision':'PASS',
            'authority':'AUTHENTICATED_PACKET_BOUND_INDEPENDENT_REVIEW','fingerprint':packet['fingerprint'],
            'review_identity':{'comment_id':comment_id,'reviewer_id':7,'issue_number':issue_number,
                               'created_at':'2026-12-25T14:00:00Z'}}


class CandidateReviewBridge(unittest.TestCase):
    def test_current_protected_gate_used_but_fit_and_effects_remain_unproven(self):
        s,packet,p,g=fixture()
        ref=packet['fingerprint']+':42'
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True) as gate:
            out=invoke(s,p,g,[ref])
            gate.assert_called_once_with(packet,42,issue_number=2)
        b=out['gb2_integration']
        self.assertEqual(b['authenticated_qualified_count'],1)
        self.assertEqual(b['review_pending_count'],0)
        link=out['proposals'][0]['gb2_binding']
        self.assertTrue(link['candidate_qualification_authenticated'])
        self.assertFalse(link['objective_fit_verified'])
        self.assertFalse(link['economic_input_verified'])
        self.assertFalse(link['execution_authorized'])
        self.assertIsNone(b['selected_plan'])
        self.assertFalse(out['execution_authorized'])

    def test_stale_or_duplicate_refs_result_in_no_calls_or_qualification(self):
        s,packet,p,g=fixture();ref=packet['fingerprint']+':42'
        for refs in (['a'*64+':42'],[ref,ref],[ref,packet['fingerprint']+':43'],
                     [ref,'b'*64+':42'],['bad'],[packet['fingerprint']+':0']):
            with self.subTest(refs=refs):
                with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True) as gate:
                    out=invoke(s,p,g,refs)
                    gate.assert_not_called()
                self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
                self.assertFalse(out['execution_authorized'])

    def test_unavailable_rejected_or_mismatched_authority_does_not_promote(self):
        s,packet,p,g=fixture();ref=packet['fingerprint']+':42'
        good=verified(packet,42)
        for returned in (None,{},dict(good,independently_verified=False),dict(good,decision='REJECT'),
                         dict(good,fingerprint='a'*64),dict(good,authority='SHAPE_ONLY'),
                         dict(good,review_identity=dict(good['review_identity'],comment_id=43)),
                         dict(good,review_identity=dict(good['review_identity'],issue_number=4))):
            with self.subTest(returned=returned):
                with patch.object(qualification,'verify_independent_review',return_value=returned,create=True):
                    out=invoke(s,p,g,[ref])
                self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        with patch.object(qualification,'verify_independent_review',side_effect=ValueError('not approved'),create=True):
            out=invoke(s,p,g,[ref])
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        with patch.object(qualification,'verify_independent_review',None,create=True):
            out=invoke(s,p,g,[ref])
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        self.assertEqual(out['gb2_integration']['candidate_review_receipts'][0]['status'],'PROTECTED_VERIFIER_UNAVAILABLE')

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable real ledger required')
    def test_actual_unqualified_ledger_does_not_call_protected_gate(self):
        s,packet,p,g=fixture()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True) as gate:
            out=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),p,g,[packet['fingerprint']+':42'])
            gate.assert_not_called()
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(out['gb2_integration']['selected_plan'])
