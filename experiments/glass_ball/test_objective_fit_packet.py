"""Synthetic fixtures only. No authenticated reviewer or market proof."""
import copy
import unittest

from plan_integration import fingerprint
from test_plan_integration import fixture, invoke
from test_structural import GOAL


class ObjectiveFitPacket(unittest.TestCase):
    def feasible(self):
        state,packet,proposal=fixture()
        goal=dict(GOAL,target=500,cap=2500,starting_cash=2500,preproof_cap=1240,deadline_days=60)
        return state,packet,proposal,goal

    def test_exact_conditional_plan_exposes_separate_review_packet(self):
        state,packet,proposal,g=self.feasible()
        r=invoke(state,[proposal],g)
        p=r['proposals'][0]
        request=p['gb2_binding']['objective_fit_review_request']
        self.assertEqual(request['candidate_packet_fingerprint'],packet['fingerprint'])
        self.assertEqual(request['ledger_sha256'],r['gb2_integration']['ledger_sha256'])
        self.assertEqual(request['conditional_sequence_sha256'],fingerprint(p['conditional_execution_sequence']))
        self.assertEqual(request['objective_proposal_fingerprint'],p['gb2_binding']['objective_proposal_fingerprint'])
        self.assertEqual(request['stage'],'WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW')
        self.assertEqual(set(request['required_proofs']),set(p['plan_defensibility']['required_receipts'])|{'source_contract_coherence'})
        self.assertFalse(request['independently_verified'])
        self.assertFalse(request['execution_authorized'])
        self.assertEqual(request['required_term_evidence'],p['evidence_required'])
        self.assertEqual(request['fingerprint'],fingerprint({k:v for k,v in request.items() if k!='fingerprint'}))
        self.assertFalse(r['commercially_supported'])

    def test_different_goal_or_evidence_snapshot_invalidates_fit_request(self):
        state,_,proposal,g=self.feasible()
        def request(s,goal):
            return invoke(s,[proposal],goal)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        orig=request(state,g)
        other_goal=request(state,dict(g,deadline_days=61))
        self.assertNotEqual(orig['fingerprint'],other_goal['fingerprint'])
        new_state=copy.deepcopy(state)
        new_state['cycles'].append({'id':'fixture_other_cycle'})
        new=request(new_state,g)
        self.assertEqual(orig['candidate_packet_fingerprint'],new['candidate_packet_fingerprint'])
        self.assertNotEqual(orig['fingerprint'],new['fingerprint'])

    def test_infeasible_mismatched_or_forged_receipt_not_ready_for_fit_review(self):
        state,_,proposal,g=self.feasible()
        cases=[
            (dict(g,target=10000000),proposal),
            (g,dict(proposal,price=901)),
            (g,dict(proposal,buyer='not a shipper')),
            (g,dict(proposal,gb2_binding=dict(proposal['gb2_binding'],fit_review_response={'decision':'PASS'}))),
        ]
        for goal,p in cases:
            with self.subTest(goal=goal,p=p):
                out=invoke(state,[p],goal)['proposals'][0]['gb2_binding']
                self.assertNotIn('objective_fit_review_request',out)
                self.assertFalse(out['execution_authorized'])
                self.assertFalse(out['independently_verified'])
