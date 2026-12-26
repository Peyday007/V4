"""Controlled exact current G2 plan-review fixture; no inference/network/auth."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest
import qualification
import runtime
from contextlib import contextmanager
import sys
from test_candidate_review_bridge import fixture, verified
from test_plan_review_response import synthetic_pass_shape

@contextmanager
def controlled_authority(fetch=None):
    auth=SimpleNamespace()
    with patch.object(auth,'authenticated_response',side_effect=fetch,create=True) as get,patch.dict(sys.modules,review_authority=auth):
        yield get


def invoke(s,proposals,g,candidate_refs,plan_refs=None):
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'state.json').write_text(json.dumps(s))
        (root/'proposals.json').write_text(json.dumps(proposals))
        (root/'goal.json').write_text(json.dumps(g))
        with patch('runtime.ask',side_effect=AssertionError('No inference')):
            return runtime.gb1(SimpleNamespace(state=str(root/'state.json'),goal=str(root/'goal.json'),
                proposals=str(root/'proposals.json'),gb1_candidate_review=candidate_refs,gb1_plan_review=plan_refs))

def two_targets():
    s,first,p,g=fixture()
    book=s['investigations']
    book['candidates']['second_freight']=copy.deepcopy(book['candidates']['freight'])
    book['dossiers']['second_freight']=copy.deepcopy(book['dossiers']['freight'])
    first,second=qualification.review_packets(s)
    q=copy.deepcopy(p)
    q['gb2_binding'].update(candidate=second['candidate'],packet_fingerprint=second['fingerprint'])
    candidate_refs=[first['fingerprint']+':42',second['fingerprint']+':43']
    out=invoke(s,[p,q],g,candidate_refs)
    assert out['gb2_integration']['authenticated_qualified_count']==2
    targets=[x['gb2_binding']['protected_plan_review_request'] for x in out['proposals']]
    assert len(targets)==2 and len(set(t['fingerprint'] for t in targets))==2
    assert {t['current_request']['candidate_packet_fingerprint'] for t in targets}=={first['fingerprint'],second['fingerprint']}
    return s,[p,q],g,candidate_refs,targets

def body(t):
    return {'protocol':'gb1_protected_plan_review_response_v1',
            'protected_request_fingerprint':t['fingerprint'],
            'plan_review_response':synthetic_pass_shape(t['current_request'])}
def identity(i):
    return {'comment_id':i,'issue_number':2,'reviewer_id':7,'created_at':'2026-12-25T14:01:00Z'}

HELD='HOLD_UNRESOLVED_PROTECTED_PLAN_REVIEW_REFERENCE_SET'
CLAIM_HELD='AUTHENTICATED_COMMENT_CLAIM_HELD_INVALID_REFERENCE_SET'

class PlanSetPartialTest(unittest.TestCase):
    def assert_held(self,out,good,expected_failure):
        self.assertFalse(any('plan_review_resolution' in p['gb2_binding'] for p in out['proposals']))
        info=out['gb2_integration']
        self.assertEqual(info['authenticated_qualified_count'],2)
        self.assertEqual(info['plan_review_reference_set_status'],HELD)
        self.assertIn('Resolve the invalid',info['next_action'])
        records={r['comment_id']:r for r in info['plan_review_receipts']}
        self.assertTrue(all(r['plan_review_set_status']==HELD for r in records.values()))
        self.assertEqual(records[44]['status'],CLAIM_HELD)
        self.assertEqual(records[44]['individual_authenticated_claim_status'],'AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED')
        self.assertTrue(records[44]['review_identity_authenticated'])
        self.assertEqual(records[44]['review_response'],good)
        self.assertEqual(records[45]['status'],expected_failure)
        self.assertTrue(all(not r['execution_authorized'] and not r['evidence_verified'] for r in records.values()))
        self.assertFalse(any('plan_review_resolution' in p['gb2_binding'] for p in out['proposals']))
        self.assertIsNone(info['selected_plan']);self.assertFalse(out['execution_authorized'])

    def test_misbound_current_target_cannot_route_partial_claim(self):
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            s,proposals,g,refs,targets=two_targets()
            r0,r1=[t['fingerprint']+':'+str(i) for t,i in zip(targets,[44,45])]
            good=body(targets[0])
            # Ref r1 addresses a genuinely distinct, existing target, but comment
            # 45 repeats target 0's exact body. Both comment identities are valid.
            def fetch(i,*,issue_number):
                assert issue_number==2
                return copy.deepcopy(good),identity(i)
            for plan_refs in ([r0,r1],[r1,r0]):
                with self.subTest(plan_refs=plan_refs),controlled_authority(fetch) as getter:
                    out=invoke(s,proposals,g,refs,plan_refs)
                    self.assertEqual(getter.call_count,2)
                    info=out['gb2_integration']
                    self.assertFalse(out['execution_authorized'])
                    self.assertIsNone(info['selected_plan'])
                    self.assertFalse(any('plan_review_resolution' in p['gb2_binding'] for p in out['proposals']))
                    self.assert_held(out,good,'PROTECTED_PLAN_RESPONSE_NOT_BOUND')

    def test_invalid_malformed_or_unavailable_other_reference_holds_active_routing(self):
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            s,proposals,g,refs,targets=two_targets()
            plan_refs=[t['fingerprint']+':'+str(i) for t,i in zip(targets,[44,45])]
            good=body(targets[0]); other=body(targets[1]); invalid=copy.deepcopy(other);invalid['plan_review_response']={}
            for failure,expected in (('missing','PROTECTED_PLAN_REVIEW_UNAVAILABLE_OR_NOT_AUTHENTICATED'),
                                     ('identity','PROTECTED_PLAN_REVIEW_UNAVAILABLE_OR_NOT_AUTHENTICATED'),
                                     ('shape','PROTECTED_PLAN_RESPONSE_NOT_VALID')):
                def fetch(i,*,issue_number):
                    if i==44:return copy.deepcopy(good),identity(i)
                    if failure=='missing':raise OSError('controlled missing response')
                    if failure=='identity':return copy.deepcopy(other),dict(identity(i),reviewer_id=None)
                    return copy.deepcopy(invalid),identity(i)
                with self.subTest(failure=failure),controlled_authority(fetch) as getter:
                    out=invoke(s,proposals,g,refs,plan_refs)
                    self.assertEqual(getter.call_count,2)
                    self.assert_held(out,good,expected)

    def test_valid_disjoint_claims_route_contingent_only_and_stale_address_refuses_before_read(self):
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            s,proposals,g,refs,targets=two_targets()
            plan_refs=[t['fingerprint']+':'+str(i) for t,i in zip(targets,[44,45])]
            bodies={i:body(t) for i,t in zip([44,45],targets)}
            with controlled_authority(lambda i,issue_number:(copy.deepcopy(bodies[i]),identity(i))) as getter:
                out=invoke(s,proposals,g,refs,plan_refs)
                self.assertEqual(getter.call_count,2)
            info=out['gb2_integration']
            self.assertNotIn('plan_review_reference_set_status',info)
            self.assertEqual([r['status'] for r in info['plan_review_receipts']],['AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED']*2)
            self.assertTrue(all('plan_review_resolution' in p['gb2_binding'] for p in out['proposals']))
            self.assertIsNone(info['selected_plan']);self.assertFalse(out['execution_authorized'])
            with controlled_authority() as getter:
                held=invoke(s,proposals,g,refs,[plan_refs[0],'a'*64+':45'])
                getter.assert_not_called()
            self.assertFalse(any('plan_review_resolution' in p['gb2_binding'] for p in held['proposals']))
            self.assertEqual(held['gb2_integration']['plan_review_receipts'][0]['status'],'PROTECTED_PLAN_REQUEST_NOT_CURRENT_OR_CANDIDATE_NOT_QUALIFIED')

if __name__=='__main__':unittest.main()
