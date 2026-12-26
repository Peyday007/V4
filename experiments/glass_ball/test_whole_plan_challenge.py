"""Whole-objective assembly: prior actual aggregate, controlled companion routes."""
import copy
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import qualification
import plan_integration as p
from test_whole_plan_recovery import case,complete_fixture,projection
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE,fixture
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke,identity
from test_plan_review_response import shaped,fake_receipt

def challenge(out):
    c=out['gb2_integration']['whole_plan_challenge_manifest']
    assert out['gb2_integration']['selected_plan'] is None
    assert c['execution_authorized'] is False and c['whole_plan_review_verified'] is False
    assert p.whole_plan_challenge_matches_current(c['fingerprint'],out)
    return c

class ImmutableWholePlanChallenge(unittest.TestCase):
    def test_actual_aggregate_holds_and_alternative_changes_invalidate_whole_objective(self):
        f=complete_fixture();run,m=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        first=run(m);a=challenge(first)
        alternative=dict(f[1],price=100,refund_reserve=100)
        both=run(m,alternatives=[alternative]);b=challenge(both)
        self.assertEqual(projection(first),projection(both))  # existing per-fit routing unchanged
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])
        self.assertFalse(p.whole_plan_challenge_matches_current(a['fingerprint'],both))
        self.assertEqual(b['status'],'HOLD_NO_CHALLENGE_READY_ALTERNATIVE')
        self.assertEqual(b['submitted_alternative_count'],2)
        self.assertEqual(b['alternatives'][0]['preparation_status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertEqual(b['alternatives'][1]['audit_verdict'],'UNMODELED_TERMS')
        self.assertEqual(b['alternatives'][1]['disposition'],'HOLD_NO_CURRENT_WHOLE_PLAN_REVIEW')
        self.assertEqual(b['conditional_comparison_sha256'],p.fingerprint(both['conditional_approach_comparison']))
        changed=challenge(run(m,alternatives=[dict(alternative,refund_reserve=101)]))
        self.assertNotEqual(b['fingerprint'],changed['fingerprint'])
        self.assertNotEqual(b['alternatives'][1]['proposal_sha256'],changed['alternatives'][1]['proposal_sha256'])
        self.assertEqual(challenge(run(m,alternatives=[alternative])),b)
        self.assertIsNone(b['selected_alternative'])
        self.assertEqual(b['no_action_alternative'],'RETAIN_NO_NEW_COMMITMENT_AS_COMPARATOR')
    def test_original_objective_and_ordered_raw_proposals_must_match_snapshot(self):
        f=complete_fixture();run,m=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        alternative=dict(f[1],price=100,refund_reserve=100)
        out=run(m,alternatives=[alternative]);c=challenge(out);fp=c['fingerprint']
        self.assertTrue(p.whole_plan_challenge_matches_inputs(fp,f[2],[f[1],alternative],out))
        for goal,proposals in ((dict(f[2],target=1),[f[1],alternative]),(f[2],[f[1]]),
                               (f[2],[alternative,f[1]]),(f[2],[f[1],dict(alternative,refund_reserve=101)])):
            self.assertFalse(p.whole_plan_challenge_matches_inputs(fp,goal,proposals,out))
        # No recovery request preserves the old result shape.
        plain=run()
        self.assertNotIn('whole_plan_challenge_manifest',plain['gb2_integration'])
    def test_ledger_goal_and_recovery_revision_make_stale(self):
        f=complete_fixture();run,m=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        before=challenge(run(m));g=dict(f[2],deadline_days=f[2]['deadline_days']+1)
        changed=challenge(run(m,goal=g))
        self.assertNotEqual(before['objective_sha256'],changed['objective_sha256'])
        self.assertFalse(p.whole_plan_challenge_matches_current(before['fingerprint'],run(m,goal=g)))
        altered=copy.deepcopy(f[0]);altered['cycles'].append({'id':'controlled-ledger-revision'})
        self.assertNotEqual(before['ledger_sha256'],challenge(run(m,altered))['ledger_sha256'])
        stale=copy.deepcopy(m);stale['routes'][0]['response_fingerprint']='a'*64
        after=challenge(run(stale));self.assertEqual(after['status'],'HOLD_INVALID_CURRENT_REVIEW_OR_RECOVERY_SET')
        self.assertNotEqual(after['fingerprint'],before['fingerprint'])
    def test_mutated_output_siblings_cannot_reuse_manifest(self):
        run,m=case(complete_fixture(),ACTUAL_AGGREGATE,all_receipts=True)
        out=run(m);c=challenge(out)
        for mode in ('audit','alternative','candidate','receipt','comparison','manifest'):
            altered=copy.deepcopy(out)
            if mode=='audit':altered['proposals'][0]['conditional_cash']['net_cash']='999999'
            elif mode=='alternative':altered['proposals'].append(copy.deepcopy(altered['proposals'][0]))
            elif mode=='candidate':altered['gb2_integration']['candidate_review_receipts'].clear()
            elif mode=='receipt':altered['gb2_integration']['plan_review_receipts'].clear()
            elif mode=='comparison':altered['conditional_approach_comparison']['selected_approach']=0
            else:altered['gb2_integration']['whole_plan_challenge_manifest']['status']='APPROVED'
            with self.subTest(mode=mode):
                self.assertFalse(p.whole_plan_challenge_matches_current(c['fingerprint'],altered))
    def test_counterevidence_remains_associated_with_alternative(self):
        s,proposal,g,refs,t,key=complete_fixture()
        body=shaped(t['current_request'],'REJECT')
        check=next(iter(body['checks']));ref=fake_receipt('contrary')
        body['checks'][check].update(status='CONTRADICTED',counterevidence=[ref])
        answer=dict(protocol=t['response_protocol'],protected_request_fingerprint=t['fingerprint'],plan_review_response=body)
        auth=SimpleNamespace(authenticated_response=lambda *a,**k:(answer,identity()))
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.dict(sys.modules,review_authority=auth):
            out=invoke(s,[proposal,dict(proposal,buyer='wrong scope')],g,refs,[t['fingerprint']+':43'],
                       recovery={'protocol':p.RECOVERY_PROTOCOL,'routes':[]})
        c=challenge(out);a,b=c['alternatives']
        self.assertEqual(a['disposition'],'HOLD_REVIEW_CONTRADICTION')
        self.assertEqual(a['external_receipt_addresses'],[{'id':ref['id'],'sha256':ref['sha256'],'check_roles':[{'check_id':check,'role':'counterevidence'}]}])
        self.assertEqual(b['external_receipt_addresses'],[])
        self.assertEqual(b['binding_status'],'SCOPE_MISMATCH')
    def test_no_audit_and_duplicate_alternatives_are_not_hidden(self):
        f=complete_fixture();run,m=case(f,ACTUAL_AGGREGATE)
        out=run(m,alternatives=[copy.deepcopy(f[1])])
        c=challenge(out)
        self.assertEqual(c['submitted_alternative_count'],2)
        self.assertEqual(c['distinct_proposal_count'],1)
        self.assertEqual(c['alternatives'][0]['proposal_sha256'],c['alternatives'][1]['proposal_sha256'])
        missing=challenge(run(m,alternatives=[{'buyer':'other'}],goal=dict(f[2],starting_cash=None)))
        self.assertEqual(len(missing['alternatives']),2)
        self.assertTrue(all(a['audit_verdict']=='NOT_AUDITED' for a in missing['alternatives']))
        self.assertEqual(missing['status'],'HOLD_INVALID_CURRENT_REVIEW_OR_RECOVERY_SET')
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact real ledger required')
    def test_real_unqualified_ledger_cannot_prepare_challenge(self):
        run,m=case(complete_fixture(),ACTUAL_AGGREGATE,all_receipts=True)
        out=run(m,Path(os.environ['GOAL2_REAL_LEDGER']),alternatives=[{'buyer':'unmatched'}])
        c=challenge(out)
        self.assertEqual(c['authenticated_qualified_count'],0)
        self.assertEqual(c['challenge_ready_alternative_indices'],[])
        self.assertEqual(c['status'],'HOLD_NO_AUTHENTICATED_QUALIFIED_CANDIDATE')
        self.assertEqual(c['submitted_alternative_count'],2)
        self.assertIsNone(c['selected_alternative'])
if __name__=='__main__':unittest.main()
