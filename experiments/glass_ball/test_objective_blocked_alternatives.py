"""Archived GB1 plan and actual retained GB2 dossiers, with controlled missing objective inputs."""
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from plan_integration import fingerprint
import test_structural
from test_structural import GOAL, OLD
from test_historical_candidate_routing import NATIVE, held_proposal
from test_plan_integration import fixture, invoke


class ObjectiveBlockedAlternatives(unittest.TestCase):
    def test_actual_archived_gb1_proposal_not_silently_dropped(self):
        # OLD is exact captured GB1 output, run 50605234848, not qualified.
        # Missing opening cash is a controlled objective revision.
        goal=dict(GOAL,starting_cash=None)
        result=test_structural.StructuralTest().invoke(goal,[OLD])
        self.assertEqual(result['verdict'],'MISSING_OBJECTIVE_INPUTS')
        self.assertEqual(result['proposals'],[])  # no conditional audit
        i=result['gb2_integration']
        self.assertEqual(i['next_action_code'],'RESOLVE_OBJECTIVE_INPUTS')
        rows=i['objective_blocked_alternatives']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['index'],0)
        self.assertEqual(rows[0]['proposal_sha256'],fingerprint(OLD))
        self.assertEqual(rows[0]['audit_status'],'NOT_AUDITED_OBJECTIVE_HOLD')
        self.assertEqual(rows[0]['gb2_binding']['status'],'NO_PACKET_BINDING')
        self.assertFalse(rows[0]['execution_authorized'])
        self.assertIsNone(i['selected_plan'])

    @unittest.skipUnless(os.environ.get('GOAL2_LATEST_NATIVE_LEDGER'),'exact original native ledger required')
    def test_actual_native_references_remain_visible_with_no_opening_cash(self):
        path=Path(os.environ['GOAL2_LATEST_NATIVE_LEDGER'])
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),NATIVE)
        book=json.loads(raw)['investigations']
        proposals=[held_proposal(n,ds[-1]) for n,ds in book['dossiers'].items() if ds]
        self.assertEqual(len(proposals),110)
        goal=dict(GOAL,starting_cash=None)
        with patch('qualification.verify_independent_review',side_effect=AssertionError('No protected read')):
            result=invoke(path,proposals,goal)
        i=result['gb2_integration']
        self.assertEqual(result['proposals'],[])
        self.assertEqual(result['verdict'],'MISSING_OBJECTIVE_INPUTS')
        self.assertEqual(i['next_action_code'],'RESOLVE_OBJECTIVE_INPUTS')
        self.assertEqual(i['authenticated_qualified_count'],0)
        self.assertEqual(i['review_packets'],[])
        self.assertIsNone(i['selected_plan'])
        self.assertFalse(result['execution_authorized'])
        rows=i['objective_blocked_alternatives']
        self.assertEqual(len(rows),110)
        for index,(row,p) in enumerate(zip(rows,proposals,strict=True)):
            self.assertEqual(row['index'],index)
            self.assertEqual(row['proposal_sha256'],fingerprint(p))
            self.assertFalse(row['execution_authorized'])
            b=row['gb2_binding']
            self.assertEqual(b['status'],'PACKET_NOT_CURRENT')
            self.assertNotIn('protected_plan_review_request',b)
            self.assertNotIn('objective_fit_review_request',b)
            h=b['current_candidate_hold']
            self.assertEqual(h['recorded_reference']['matched_dossier']['dossier_sha256'],
                             p['gb2_binding']['packet_fingerprint'])
            self.assertFalse(h['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact original ledger required')
    def test_archived_e2_diagnostic_not_duplicated_by_held_alternative(self):
        from test_preproof_work_exposure import GOAL as E2_GOAL,HISTORICAL
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        e2={'mechanism':'Archived E-2 service','preproof_work_contract':HISTORICAL}
        # Controlled comparison of two actual previously captured proposals.
        result=invoke(path,[OLD,e2],E2_GOAL)
        self.assertEqual(result['verdict'],'MISSING_OBJECTIVE_INPUTS')
        self.assertEqual([r['index'] for r in result['proposals']],[1])
        diagnostic=result['proposals'][0]
        self.assertEqual(diagnostic['verdict'],'PREPROOF_WORK_DIAGNOSTIC_ONLY')
        self.assertIsNone(diagnostic['conditional_preproof_work_audit']['cash_backing_fits'])
        i=result['gb2_integration']
        self.assertEqual([r['index'] for r in i['objective_blocked_alternatives']],[0])
        self.assertEqual(i['objective_blocked_alternatives'][0]['proposal_sha256'],fingerprint(OLD))
        self.assertEqual(i['next_action_code'],'RESOLVE_OBJECTIVE_INPUTS')
        self.assertIsNone(i['selected_plan'])
        self.assertFalse(result['execution_authorized'])

    def test_current_packet_address_does_not_establish_fit_when_objective_blocked(self):
        state,packet,proposal=fixture() # controlled review-ready packet
        for revised in (dict(GOAL,target_kind=None),
                        dict(GOAL,objective_scope=None),
                        dict(GOAL,owner_hours_per_day=1)):
            result=invoke(state,[proposal],revised)
            i=result['gb2_integration']
            self.assertEqual(result['proposals'],[])
            self.assertEqual(i['next_action_code'],'RESOLVE_OBJECTIVE_INPUTS')
            row=i['objective_blocked_alternatives'][0]
            b=row['gb2_binding']
            self.assertEqual(b['status'],'CURRENT_PACKET_ADDRESS_ONLY_OBJECTIVE_BLOCKED')
            self.assertEqual(b['packet_fingerprint'],packet['fingerprint'])
            self.assertFalse(b['objective_fit_verified'])
            self.assertFalse(b['independently_verified'])
            self.assertNotIn('objective_fit_review_request',b)
            self.assertNotIn('protected_plan_review_request',b)
            self.assertIsNone(i['selected_plan'])


if __name__=='__main__':unittest.main()
