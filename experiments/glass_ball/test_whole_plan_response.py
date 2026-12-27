"""Whole-objective claim transport tests: all response/identity positives controlled."""
import copy, sys, unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import os
import whole_plan_review as w
from test_whole_plan_ready import complete_inputs,full_run
from test_whole_plan_recovery import case
from test_acquisition_event_lineage import encode
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE

def ready():
    f,d,r,raw=complete_inputs();run,m=case(f,encode(d),(r,raw),all_receipts=True)
    o=run(m);q=w.request(f[2],[f[1]],o);assert q is not None
    return f,run,m,o,q

def shape(q):
    def art(i,h):return dict(id=i,sha256=h*64)
    rows=[]
    for a in q['alternatives']:
        rows.append(dict(index=a['index'],proposal_sha256=a['proposal_sha256'],
            disposition='CONDITIONAL_PATH' if a['index']==0 else 'NEEDS_EVIDENCE',analysis='CONTROLLED independent challenge text',
            considered_original_receipts=[{k:r[k] for k in ('id','sha256')} for r in a['original_receipt_addresses']],
            semantic_challenges=[dict(path=r['path'],status=r['status'],finding='SUPPORTED',analysis='CONTROLLED original not genuine',
                                      support=r['required_original_receipts']+[art('controlled-support','e')],counterevidence=[]) for r in a['mandatory_semantic_challenges']]))
    return dict(protocol=w.PROTOCOL,request_fingerprint=q['fingerprint'],manifest_fingerprint=q['manifest_fingerprint'],
                alternatives=rows,decision='RECOMMEND_CONDITIONAL_PATH',recommended_index=0,
                no_action_analysis='CONTROLLED no-action comparison, no commitment',task_artifact=art('task','a'),response_artifact=art('answer','b'))

class WholePlanResponse(unittest.TestCase):
    def test_exact_runtime_envelope_and_current_protected_comment(self):
        f,run,m,o,q=ready()
        first=run(m,whole_request=True)
        self.assertEqual(first['current_result'],o);self.assertEqual(first['whole_review_request'],q)
        v=shape(q);result=run(m,whole_ref=q['fingerprint']+':44',whole_response=v)
        self.assertEqual(result['current_result'],o)
        r=result['whole_review_claim'];self.assertEqual(r['status'],'AUTHENTICATED_WHOLE_REVIEW_CLAIM_PENDING_ORIGINALS')
        self.assertTrue(r['review_identity_authenticated']);self.assertTrue(r['distinct_from_prior_reviewers'])
        self.assertEqual(r['validation']['claimed_recommended_index'],0)
        self.assertFalse(r['whole_plan_review_verified']);self.assertFalse(r['original_receipts_verified'])
        self.assertFalse(r['execution_authorized']);self.assertIsNone(r['selected_plan'])
        self.assertFalse(result['execution_authorized'])
    def test_each_alternative_and_evidence_preserved_no_claim_from_partial_or_stale(self):
        f,run,m,o,q=ready();v=shape(q)
        for label,mutate in [('bad_manifest',lambda x:x.update(manifest_fingerprint='c'*64)),
            ('missing_alternative',lambda x:x['alternatives'].clear()),
            ('wrong_index',lambda x:x['alternatives'][0].update(index=True)),
            ('missing_original',lambda x:x['alternatives'][0]['considered_original_receipts'].pop()),
            ('missing_challenge',lambda x:x['alternatives'][0]['semantic_challenges'].pop()),
            ('stale_challenge',lambda x:x['alternatives'][0]['semantic_challenges'][0].update(status='OTHER')),
            ('no_support',lambda x:x['alternatives'][0]['semantic_challenges'][0].update(support=[])),
            ('contrary',lambda x:x['alternatives'][0]['semantic_challenges'][0].update(counterevidence=[dict(id='counter',sha256='f'*64)])),
            ('same_artifact',lambda x:x.update(response_artifact=x['task_artifact'])),
            ('no_action_missing',lambda x:x.update(no_action_analysis='')),
            ('hold_recommendation',lambda x:x.update(decision='REJECT'))]:
            with self.subTest(label=label):
                x=copy.deepcopy(v);mutate(x);self.assertFalse(w.validate(q,x)['valid_response'])
        more=run(m,alternatives=[dict(f[1],price=1)])
        q2=w.request(f[2],[f[1],dict(f[1],price=1)],more);self.assertIsNotNone(q2)
        self.assertEqual(len(q2['alternatives']),2);bad=shape(q2);bad['alternatives'].pop()
        self.assertFalse(w.validate(q2,bad)['valid_response'])
        with patch.dict(sys.modules,review_authority=SimpleNamespace(authenticated_response=lambda *a,**k:self.fail('no stale read'))):
            self.assertEqual(w.protected_claim(f[2],[f[1],dict(f[1],price=1)],more,q['fingerprint']+':44')['status'],'HOLD_WHOLE_REVIEW_REFERENCE_NOT_CURRENT')
            self.assertEqual(w.protected_claim(f[2],[f[1]],o,q['fingerprint']+':43')['status'],'HOLD_REUSED_REVIEW_COMMENT')
    def test_identity_and_actual_negative_are_not_ready(self):
        f,run,m,o,q=ready();v=shape(q)
        for identity in [dict(comment_id=45,issue_number=2,reviewer_id=8,created_at='2026-12-25T14:02:00Z'),
                         dict(comment_id=44,issue_number=2,reviewer_id=8,created_at='2026-12-25T14:01:00Z')]:
            with patch.dict(sys.modules,review_authority=SimpleNamespace(authenticated_response=lambda *a,**k:(v,identity))):
                self.assertEqual(w.protected_claim(f[2],[f[1]],o,q['fingerprint']+':44')['status'],'HOLD_WHOLE_REVIEW_AUTHORITY_OR_IDENTITY_UNAVAILABLE')
        neg,man=case(f,ACTUAL_AGGREGATE,all_receipts=True);held=neg(man)
        self.assertIsNone(w.request(f[2],[f[1]],held))
        with patch.dict(sys.modules,review_authority=SimpleNamespace(authenticated_response=lambda *a,**k:self.fail('no unready read'))):
            self.assertEqual(w.protected_claim(f[2],[f[1]],held,q['fingerprint']+':44')['status'],'HOLD_NO_CURRENT_CHALLENGE_READY_MANIFEST')
        if os.environ.get('GOAL2_REAL_LEDGER'):
            held=run(m,Path(os.environ['GOAL2_REAL_LEDGER']),whole_request=True)
            self.assertIsNone(held['whole_review_request'])
            self.assertEqual(held['current_result']['gb2_integration']['authenticated_qualified_count'],0)
if __name__=='__main__':unittest.main()
