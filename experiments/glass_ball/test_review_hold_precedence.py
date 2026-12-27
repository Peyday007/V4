"""Real historical aggregate input, controlled review claims, no commercial approval."""
import base64
import copy
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import plan_integration as integration
import qualification
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
from test_acquisition_event_lineage import ref
from test_candidate_review_bridge import verified
from test_plan_review_response import shaped
from test_protected_plan_review_bridge import invoke, identity
from test_staged_proof_review_purpose import staged_fixture
from test_whole_plan_recovery import case, projection


def review_case(amount, decision):
    fixture, _ = staged_fixture(amount)
    state, proposal, goal, refs, target, key = fixture
    original = ref('historical-neighbor-card-aggregate', ACTUAL_AGGREGATE)
    body = shaped(target['current_request'], decision)
    if decision == 'REJECT':
        body['checks'][key].update(status='CONTRADICTED',
            reason='Controlled reviewer cannot reconcile the asserted acquisition case with the original aggregate.',
            counterevidence=[original])
    else:
        body['checks'][key].update(support_evidence=[original])
    response = dict(protocol=target['response_protocol'],
                    protected_request_fingerprint=target['fingerprint'],
                    plan_review_response=body)
    auth = SimpleNamespace(authenticated_response=lambda *a, **k: (response, identity()))
    def run(recovery=None):
        with patch.object(qualification, 'verify_independent_review', side_effect=verified, create=True), \
             patch.dict(sys.modules, review_authority=auth):
            return invoke(state, proposal, goal, refs, [target['fingerprint']+':43'],
                          recovery=recovery, whole_request=True, whole_task=True)
    first = run()
    row = first['current_result']['gb2_integration']['plan_review_receipts'][0]
    manifest = dict(protocol=integration.RECOVERY_PROTOCOL, routes=[dict(
        protected_request_fingerprint=target['fingerprint'],
        review_receipt_fingerprint=integration.fingerprint(row),
        response_fingerprint=row['response_fingerprint'],
        receipts=[dict(id=original['id'], sha256=original['sha256'],
                       data_base64=base64.b64encode(ACTUAL_AGGREGATE).decode())])])
    return run, manifest, key


class ReviewHoldPrecedence(unittest.TestCase):
    def check_hold(self, amount, decision, expected):
        run, recovery, key = review_case(amount, decision)
        out = run(recovery)
        current = out['current_result']
        link = current['proposals'][0]['gb2_binding']
        route = link['plan_review_resolution']
        binding, prep = projection(current)
        self.assertEqual(route['status'], expected)
        self.assertEqual(binding['matched_count'], 1)
        self.assertEqual(prep['status'], expected)
        self.assertEqual(prep['next_action'], route['next_action'])
        self.assertEqual(current['gb2_integration']['next_action'],
                         route['next_action'])
        self.assertEqual(current['gb2_integration']['construction_worksheets'][0]
                         ['current_local_review_routes'][0]['next_action'], route['next_action'])
        self.assertIn(key, [c['check_id'] for c in route['decisive_checks']])
        self.assertEqual(current['gb2_integration']['whole_plan_challenge_manifest']
                         ['challenge_ready_alternative_indices'], [])
        self.assertIsNone(out['whole_review_request'])
        self.assertIsNone(out['whole_review_task'])
        self.assertFalse(out['execution_authorized'])

    def test_review_contradiction_stays_first_with_and_without_scale(self):
        for amount in (560,561,1000):
            with self.subTest(amount=amount):
                self.check_hold(amount,'REJECT','HOLD_CONTRADICTION_REVISE_OR_STOP')

    def test_unresolved_check_stays_first_with_and_without_scale(self):
        for amount in (560,561,1000):
            with self.subTest(amount=amount):
                self.check_hold(amount,'NEEDS_EVIDENCE','HOLD_DECISIVE_EVIDENCE_REQUIRED')

    def test_invalid_recovery_set_still_blocks_all_routes(self):
        run, manifest, _ = review_case(561,'REJECT')
        manifest=copy.deepcopy(manifest)
        manifest['routes'][0]['response_fingerprint']='0'*64
        out=run(manifest)
        current=out['current_result']
        _,prep=projection(current)
        self.assertEqual(prep['status'],'HOLD_RECEIPT_RECOVERY_SET')
        self.assertEqual(current['gb2_integration']['next_action_code'],
                         'RESOLVE_CURRENT_REVIEW_OR_RECOVERY_SET')
        self.assertFalse(out['execution_authorized'])

    def test_pass_on_historical_aggregate_remains_staged_diagnostic(self):
        fixture,_=staged_fixture(561)
        run,manifest=case(fixture,ACTUAL_AGGREGATE,all_receipts=True)
        out=run(manifest,whole_request=True,whole_task=True)
        current=out['current_result'];binding,prep=projection(current)
        self.assertEqual(binding['acquisition_cohort_arithmetic']['status'],'HOLD_NO_MATCHED_TYPED_COHORT')
        self.assertEqual(prep['status'],'HOLD_POST_PROOF_RECONSTRUCTION_REQUIRED')
        self.assertIsNone(out['whole_review_task'])
        self.assertFalse(out['execution_authorized'])


if __name__=='__main__':unittest.main()
