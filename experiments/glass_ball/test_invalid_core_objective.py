"""Controlled invalid objective revisions against archived actual proposals."""
import hashlib
import os
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from plan_integration import fingerprint
import test_structural
from test_structural import GOAL, OLD
from test_plan_integration import invoke, fixture
from test_historical_candidate_routing import NATIVE, held_proposal


class InvalidCoreObjective(unittest.TestCase):
    def check_hold(self, result, proposals):
        self.assertEqual(result['verdict'], 'INVALID_OBJECTIVE_CORE')
        self.assertTrue(result['objective_core_error'])
        self.assertEqual(result['proposals'], [])
        self.assertFalse(result['execution_authorized'])
        i=result['gb2_integration']
        self.assertEqual(i['next_action_code'], 'RESOLVE_OBJECTIVE_INPUTS')
        self.assertIsNone(i['selected_plan'])
        self.assertEqual([r['proposal_sha256'] for r in i['objective_blocked_alternatives']],
                         [fingerprint(p) for p in proposals])
        self.assertTrue(all(not r['execution_authorized'] for r in i['objective_blocked_alternatives']))
        return i

    def test_archived_proposal_invalid_objective_revisions(self):
        for revision in ({'cap':25}, {'target_kind':'monthly_recurring'}, {'target':0},
                         {'deadline_days':0}, {'starting_cash':'unknown'}, {'deadline_days':True}):
            with self.subTest(revision=revision):
                self.check_hold(test_structural.StructuralTest().invoke(dict(GOAL,**revision),[OLD]),[OLD])

    @unittest.skipUnless(os.environ.get('GOAL2_LATEST_NATIVE_LEDGER'),'original actual native ledger required')
    def test_actual_native_dossier_addresses_remain_visible(self):
        path=Path(os.environ['GOAL2_LATEST_NATIVE_LEDGER'])
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),NATIVE)
        proposals=[held_proposal(n,ds[-1]) for n,ds in json.loads(raw)['investigations']['dossiers'].items() if ds]
        self.assertEqual(len(proposals),110)
        with patch('qualification.verify_independent_review',side_effect=AssertionError('No protected read')):
            i=self.check_hold(invoke(path,proposals,dict(GOAL,cap=25)),proposals)
        self.assertEqual(i['authenticated_qualified_count'],0)
        self.assertEqual(i['review_packets'],[])
        self.assertTrue(all(r['gb2_binding']['status']=='PACKET_NOT_CURRENT' for r in i['objective_blocked_alternatives']))

    def test_controlled_packet_no_arithmetic_on_invalid_core(self):
        state,packet,proposal=fixture()
        i=self.check_hold(invoke(state,[proposal],dict(GOAL,cap=25)),[proposal])
        self.assertEqual(i['objective_blocked_alternatives'][0]['gb2_binding']['status'],
                         'CURRENT_PACKET_ADDRESS_ONLY_OBJECTIVE_BLOCKED')
        self.assertTrue(i['construction_worksheets'])
        self.assertTrue(all(w['source_arithmetic_scenario'] is None for w in i['construction_worksheets']))


if __name__=='__main__':unittest.main()
