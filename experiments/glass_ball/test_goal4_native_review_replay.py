"""Native one-question actual successor; no review/rental/qualification authority."""
import copy
import json
import os
from pathlib import Path
import unittest

from reviewed_source_priority import fingerprint
from goal4_review_dispatch import make_review_packets

def capture():
    root = os.environ.get("G4_NATIVE22")
    if not root:
        raise unittest.SkipTest("actual 51910002967 protected artifacts required")
    d = Path(root)
    req=json.loads((d/'17897013133/request.json').read_text())
    assert fingerprint(req)=='a2be5959d3346e3e1b110ad2c669cdbb0d7ad1c5c33a820b304e2b6334eb89d4'
    return req

class NativeReviewerCapacity(unittest.TestCase):
    def test_actual_one_question_does_not_create_empty_workers(self):
        req=capture()
        for cap in (1,3,8):
            p=make_review_packets(req,reviewers=cap,expected_request_fingerprint=fingerprint(req))
            self.assertEqual(len(p),1)
            self.assertEqual(len(p[0]['slots']),5)
            self.assertEqual(sum(not s['question']['id'].startswith('control-') for s in p[0]['slots']),1)
            self.assertEqual(sum(s['question']['id'].startswith('control-') for s in p[0]['slots']),4)
            self.assertFalse(p[0]['rental_authorized'])

    def test_one_original_control_set_cannot_calibrate_many_workers(self):
        # Controlled duplicate of an actual ordinary question, with new
        # exact snapshot and ID. Never a new actual source or decision.
        req=capture()
        clone=copy.deepcopy(req['batches'][0][0])
        old=clone['text_sha256']; clone['text_sha256']='b'*64
        clone['id']=fingerprint([clone[k] for k in ('candidate','kind','phrase','decision_target','url','text_sha256')])
        req['quote_window_indexes'][clone['text_sha256']]=req['quote_window_indexes'][old]
        req['batches'][0].insert(1,clone)
        p=make_review_packets(req,reviewers=8,expected_request_fingerprint=fingerprint(req))
        self.assertEqual(len(p),1)
        self.assertEqual(len(p[0]['slots']),6)

class ActualNativeReceipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=os.environ.get("G4_NATIVE22")
        if not root:raise unittest.SkipTest("actual 51910002967 protected artifacts required")
        from goal4_native_review_replay import read_capture, load_gate
        cls.root=Path(root)
        cls.inputs=read_capture(cls.root)
        cls.gate=load_gate(cls.root/'gb2-review-gate.py')

    def test_actual_exact_positive_constraint_never_paid_ready(self):
        from goal4_native_review_replay import verify_native_capture
        o=verify_native_capture(*self.inputs,self.gate)
        self.assertTrue(o['original_response_exact'])
        self.assertEqual(o['positive_quote_prechecks'],1)
        self.assertEqual(o['conditional_constraint_contexts'],1)
        self.assertEqual(o['commercial_source_questions_ready'],0)
        self.assertEqual(o['paid_ready'],0)
        self.assertFalse(o['commercial_qualification'])
        self.assertFalse(o['rental_authorized'])
        self.assertFalse(o['review_authenticated_by_this_replay'])
        self.assertEqual(o['actual_logical_packets'],1)

    def test_native_receipt_mutation_or_promotion_refused(self):
        from goal4_native_review_replay import verify_native_capture
        for change in ('stale_request','edited_comment','fake_quote','promoted_summary',
                       'stale_preparation','paid_ready','different_scope','different_count'):
            fields=copy.deepcopy(self.inputs)
            req,comment,summary,prep,dispos,preflight=fields
            if change=='stale_request':req['context']['GITHUB_RUN_ATTEMPT']='2'
            if change=='edited_comment':comment['updated_at']='2026-12-26T07:00:00Z'
            if change=='fake_quote':summary['accepted'][0]['quote_sha256']='a'*64
            if change=='promoted_summary':summary['gate_status']='PASS'
            if change=='stale_preparation':prep['source_request_fingerprint']='a'*64
            if change=='paid_ready':dispos['paid_ready']=1
            if change=='different_scope':req['batches'][0][0]['decision_target']='revenue'
            if change=='different_count':preflight['native_scoped_association_count']=1
            with self.subTest(change=change),self.assertRaises(ValueError):
                verify_native_capture(*fields,self.gate)

    def test_actual_prior_failed_questions_not_silently_reused(self):
        from goal4_native_review_replay import pair_actual
        prior=os.environ.get('G4_REVIEW_ACTUAL21')
        if not prior:raise unittest.SkipTest('actual previous protected cohort required')
        o=pair_actual(self.root,prior,self.root/'gb2-review-gate.py')
        self.assertEqual(o['prior_reviewed_insufficient'],92)
        self.assertEqual(o['same_candidate_count'],0)
        self.assertEqual(o['exact_source_snapshot_overlap'],0)
        self.assertEqual(o['scope_revisit_counts'],{
            'unchanged_reviewed_source_questions':0,'new_or_changed_source_questions':1,
            'questions_retained_for_current_review':1})

if __name__=='__main__': unittest.main()
