"""Controlled claims must change the decision path but never prove the claim."""
import copy
from pathlib import Path
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import qualification
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import prepare,invoke,identity
from test_plan_review_response import shaped, fake_receipt


class PlanReviewRouting(unittest.TestCase):
    def run_claim(self,kind,decision):
        s,packet,p,g,refs,target,response=prepare(kind=='translation')
        request=target['current_request']
        if decision!='PASS':
            body=shaped(request,decision)
            if decision=='REJECT':
                key=next(iter(body['checks']))
                body['checks'][key].update(status='CONTRADICTED',
                      counterevidence=[fake_receipt('contrary')])
            response['plan_review_response']=body
        auth=SimpleNamespace()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True),patch.dict(sys.modules,review_authority=auth):
            out=invoke(s,p,g,refs,[target['fingerprint']+':43'])
        return out,target,response

    def test_exact_plan_check_routes_preserve_claims_and_unresolved_receipt_roles(self):
        for kind in ('fit','translation'):
            for decision,status in (('PASS','HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF'),
                                    ('NEEDS_EVIDENCE','HOLD_DECISIVE_EVIDENCE_REQUIRED'),
                                    ('REJECT','HOLD_CONTRADICTION_REVISE_OR_STOP')):
                with self.subTest(kind=kind,decision=decision):
                    out,target,response=self.run_claim(kind,decision)
                    link=out['proposals'][0]['gb2_binding']
                    route=link['plan_review_resolution']
                    expected='HOLD_MISSING_DECLARED_PLAN_INPUTS' if kind=='fit' and decision!='REJECT' else status
                    self.assertEqual(route['status'],expected)
                    self.assertEqual(route['protected_request_fingerprint'],target['fingerprint'])
                    self.assertEqual(route['review_comment_id'],43)
                    self.assertEqual(set(route['checks']),set(response['plan_review_response']['checks']))
                    self.assertEqual(route['claim_counts']['CONTRADICTED'],int(decision=='REJECT'))
                    for name,check in route['checks'].items():
                        self.assertFalse(check['verified'])
                        original=response['plan_review_response']['checks'][name]
                        self.assertEqual(check['claimed_status'],original['status'])
                        self.assertEqual(check['decisive_next_check'],original['decisive_next_check'])
                        self.assertEqual(check['support_evidence'],original['support_evidence'])
                        self.assertEqual(check['counterevidence'],original['counterevidence'])
                    if decision=='PASS':
                        self.assertTrue(route['external_receipt_requirements'])
                        self.assertFalse(route['decisive_checks'])
                    if decision=='REJECT':
                        self.assertEqual(route['decisive_checks'][0]['claimed_status'],'CONTRADICTED')
                        contrary=next(row for row in route['external_receipt_requirements'] if row['id']=='fixture-contrary')
                        self.assertEqual(contrary['check_roles'][0]['role'],'counterevidence')
                        self.assertFalse(contrary['verified'])
                    self.assertFalse(route['execution_authorized'])
                    self.assertFalse(route['evidence_verified'])
                    self.assertFalse(route['independent_lineage_verified'])
                    self.assertIsNone(out['gb2_integration']['selected_plan'])

    def test_rejected_candidate_is_explicit_stop_not_pending_qualification(self):
        s,packet,p,g,refs,target,response=prepare()
        for decision,status in (('REJECT','HOLD_CANDIDATE_REJECTED'),('NEEDS_EVIDENCE','HOLD_CANDIDATE_NEEDS_EVIDENCE')):
            def negative(pkt,ident,issue_number=2):
                return dict(verified(pkt,ident,issue_number),decision=decision,independently_verified=False)
            with patch.object(qualification,'verify_independent_review',side_effect=negative,create=True):
                out=invoke(s,p,g,refs,[target['fingerprint']+':43'])
            link=out['proposals'][0]['gb2_binding']
            self.assertEqual(link['plan_review_resolution']['status'],status)
            self.assertNotIn('protected_plan_review_request',link)
            counts=out['gb2_integration']
            self.assertEqual(counts['review_pending_count'],0)
            self.assertEqual(counts['authenticated_rejected_count'],int(decision=='REJECT'))
            self.assertEqual(counts['authenticated_needs_evidence_count'],int(decision=='NEEDS_EVIDENCE'))
            self.assertFalse(link['plan_review_resolution']['execution_authorized'])

    def test_mixed_needs_evidence_with_contradiction_holds_and_groups_receipts_without_losing_associations(self):
        s,packet,p,g,refs,target,response=prepare()
        inner=shaped(target['current_request'])
        keys=list(inner['checks'])
        shared=fake_receipt('shared-document')
        inner['checks'][keys[0]].update(status='CONTRADICTED',counterevidence=[shared])
        inner['checks'][keys[1]].update(support_evidence=[shared])
        response['plan_review_response']=inner
        auth=SimpleNamespace()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True),patch.dict(sys.modules,review_authority=auth):
            out=invoke(s,p,g,refs,[target['fingerprint']+':43'])
        route=out['proposals'][0]['gb2_binding']['plan_review_resolution']
        self.assertEqual(route['status'],'HOLD_CONTRADICTION_REVISE_OR_STOP')
        self.assertEqual(route['claimed_decision'],'NEEDS_EVIDENCE')
        self.assertEqual(len(route['external_receipt_requirements']),1)
        self.assertCountEqual(route['external_receipt_requirements'][0]['check_roles'],
            [{'check_id':keys[0],'role':'counterevidence'},{'check_id':keys[1],'role':'support_evidence'}])
        self.assertFalse(route['execution_authorized'])

    def test_revised_goal_or_actual_ledger_cannot_route_old_claim(self):
        s,packet,p,g,refs,target,response=prepare()
        auth=SimpleNamespace()
        for state,goal in ((s,dict(g,deadline_days=g['deadline_days']+1)),):
            with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True) as getter,patch.dict(sys.modules,review_authority=auth):
                out=invoke(state,p,goal,refs,[target['fingerprint']+':43'])
                getter.assert_not_called()
            self.assertNotIn('plan_review_resolution',out['proposals'][0]['gb2_binding'])
        if os.environ.get('GOAL2_REAL_LEDGER'):
            with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True) as gate:
                out=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),p,g,refs,[target['fingerprint']+':43'])
                gate.assert_not_called()
            self.assertNotIn('plan_review_resolution',out['proposals'][0]['gb2_binding'])
            self.assertIsNone(out['gb2_integration']['selected_plan'])
