"""Controlled plan response intake: identity is not commercial proof."""
import copy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import sys
import json
import unittest

import plan_integration as integration
import qualification
import runtime
from test_candidate_review_bridge import fixture, verified
from test_plan_review_response import shaped, synthetic_pass_shape


def invoke(state, p, goal, candidate_refs, plan_refs=None, *, recovery=None, whole_request=False, whole_ref=None,whole_task=False,whole_originals=None,work_recovery=None):
    with TemporaryDirectory() as tmp:
        path=Path(tmp)
        ledger=state if isinstance(state,Path) else path/'state.json'
        if not isinstance(state,Path):ledger.write_text(json.dumps(state))
        (path/'proposal.json').write_text(json.dumps(p if isinstance(p,list) else [p]))
        (path/'goal.json').write_text(json.dumps(goal))
        recovery_path=None
        if recovery is not None:
            recovery_path=str(path/'recovery.json');Path(recovery_path).write_text(json.dumps(recovery))
        work_path=None
        if work_recovery is not None:
            work_path=str(path/'work-recovery.json');Path(work_path).write_text(json.dumps(work_recovery))
        whole_path=None
        if whole_originals is not None:
            whole_path=str(path/'whole-originals.json');Path(whole_path).write_text(json.dumps(whole_originals))
        with patch('runtime.ask',side_effect=AssertionError('No inference')):
            return runtime.gb1(SimpleNamespace(state=str(ledger),goal=str(path/'goal.json'),
                proposals=str(path/'proposal.json'),gb1_candidate_review=candidate_refs,
                gb1_plan_review=plan_refs,gb1_receipt_recovery=recovery_path,gb1_work_receipt_recovery=work_path,gb1_whole_review_request=whole_request,gb1_whole_review=whole_ref,gb1_whole_review_task=whole_task,gb1_whole_review_originals=whole_path))


def prepare(translation=False):
    s,packet,p,g=fixture()
    if translation:
        p.update(acquisition_cost_per_contact=1,
                 acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
    refs=[packet['fingerprint']+':42']
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        out=invoke(s,p,g,refs)
    target=out['proposals'][0]['gb2_binding']['protected_plan_review_request']
    response={'protocol':'gb1_protected_plan_review_response_v1',
              'protected_request_fingerprint':target['fingerprint'],
              'plan_review_response':synthetic_pass_shape(target['current_request'])}
    return s,packet,p,g,refs,target,response


def identity(comment_id=43):
    return {'comment_id':comment_id,'issue_number':2,'reviewer_id':7,'created_at':'2026-12-25T14:01:00Z'}


def read(out):
    return out['gb2_integration']['plan_review_receipts']


class ProtectedPlanReviewBridge(unittest.TestCase):
    def test_existing_identity_gate_retains_separate_fit_or_translation_claim_without_approval(self):
        for translation in (False,True):
            with self.subTest(translation=translation):
                s,packet,p,g,refs,target,response=prepare(translation)
                self.assertEqual(target['candidate_review_comment_id'],42)
                self.assertEqual(target['current_request']['candidate_packet_fingerprint'],packet['fingerprint'])
                self.assertEqual(target['fingerprint'],integration.fingerprint({k:v for k,v in target.items() if k!='fingerprint'}))
                with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
                    auth=SimpleNamespace()
                    with patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True) as getter,patch.dict(sys.modules,review_authority=auth):
                        out=invoke(s,p,g,refs,[target['fingerprint']+':43'])
                        getter.assert_called_once_with(43,issue_number=2)
                receipt=read(out)[0]
                self.assertEqual(receipt['status'],'AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED')
                self.assertTrue(receipt['review_identity_authenticated'])
                self.assertEqual(receipt['claimed_decision'],'PASS')
                self.assertEqual(receipt['response_fingerprint'],integration.fingerprint(response))
                self.assertEqual(receipt['review_response'],response)
                self.assertTrue(receipt['validation']['unresolved_external_receipts'])
                for key in ('evidence_verified','translation_verified','objective_fit_verified','independent_lineage_verified','execution_authorized'):
                    self.assertFalse(receipt[key])
                self.assertIsNone(out['gb2_integration']['selected_plan'])
                self.assertFalse(out['execution_authorized'])

    def test_stale_duplicate_candidate_overlap_or_no_qualification_never_reads_plan_comment(self):
        s,_,p,g,refs,target,response=prepare()
        exact=target['fingerprint']+':43'
        for candidate_refs,plan_refs,goal in (
            ([],[exact],g),(refs,[exact],dict(g,deadline_days=g['deadline_days']+1)),
            (refs,[target['fingerprint']+':42'],g),(refs,[exact,exact],g),
            (refs,[exact,'a'*64+':44'],g),(refs,['bad'],g)):
            with self.subTest(plan_refs=plan_refs,candidate_refs=candidate_refs,goal=goal):
                auth=SimpleNamespace()
                with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True) as getter,patch.dict(sys.modules,review_authority=auth):
                    out=invoke(s,p,goal,candidate_refs,plan_refs)
                    getter.assert_not_called()
                self.assertFalse(read(out)[0]['review_identity_authenticated'])
                self.assertFalse(out['execution_authorized'])

    def test_changed_candidate_approval_invalidates_old_review_target(self):
        s,packet,p,g,refs,target,response=prepare()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            changed=invoke(s,p,g,[packet['fingerprint']+':44'])
        fresh=changed['proposals'][0]['gb2_binding']['protected_plan_review_request']
        self.assertNotEqual(fresh['fingerprint'],target['fingerprint'])
        self.assertEqual(fresh['current_request']['fingerprint'],target['current_request']['fingerprint'])

    def test_bad_response_or_identity_never_confers_authentication_of_current_review_claim(self):
        s,_,p,g,refs,target,response=prepare()
        wrong=copy.deepcopy(response);wrong['plan_review_response']['ledger_sha256']='b'*64
        for body,who in ((dict(response,protected_request_fingerprint='a'*64),identity()),
                         (wrong,identity()),(response,identity(44)),(response,dict(identity(),issue_number=3)),
                         (response,dict(identity(),created_at='2026-12-25T13:59:00Z')),
                         (response,dict(identity(),created_at='garbage')),
                         (dict(response,independently_verified=True),identity())):
            with self.subTest(body=body.keys(),who=who):
                auth=SimpleNamespace()
                with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.object(auth,'authenticated_response',return_value=(body,who),create=True),patch.dict(sys.modules,review_authority=auth):
                    out=invoke(s,p,g,refs,[target['fingerprint']+':43'])
                row=read(out)[0]
                self.assertFalse(row['review_identity_authenticated'])
                self.assertFalse(row['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_unqualified_ledger_has_no_protected_plan_targets_and_no_review_reads(self):
        _,_,p,g,refs,target,response=prepare()
        auth=SimpleNamespace()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True) as candidate,patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True) as plan,patch.dict(sys.modules,review_authority=auth):
            out=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),p,g,refs,[target['fingerprint']+':43'])
            candidate.assert_not_called();plan.assert_not_called()
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertFalse(out['execution_authorized'])
