"""Exact captured public-safe source review packet, not commercial decisions."""
import copy
import json
import os
import unittest
from pathlib import Path
from reviewed_source_priority import fingerprint

CAPTURE='5afe30191700040b441477752e78cca41f260826c9d3b1da1bffae0277b41d49'
def captured():
    p=os.environ.get('GOAL4_PENDING_REQUEST')
    if not p:raise unittest.SkipTest('actual run 51900525119 request required')
    raw=json.loads(Path(p).read_bytes())
    assert fingerprint(raw)==CAPTURE
    return raw

class PendingReviewAssignment(unittest.TestCase):
    def test_actual_request_no_scope_or_control_dropped(self):
        from goal4_reviewed_worklist import plan_pending_review
        r=captured();plan=plan_pending_review(r,reviewers=3,expected_request_fingerprint=CAPTURE)
        self.assertEqual(plan['request_fingerprint'],CAPTURE)
        self.assertEqual(plan['counts']['actual_questions'],92)
        self.assertEqual(plan['counts']['calibration_slots'],12)
        self.assertEqual(plan['counts']['unique_source_snapshots'],79)
        self.assertEqual(plan['counts']['original_batch_snapshot_reads'],82)
        self.assertEqual(plan['counts']['assigned_snapshot_reads'],79)
        self.assertLessEqual(max(w['actual_question_count'] for w in plan['workers']),32)
        self.assertFalse(plan['rental_authorized'])
        self.assertFalse(plan['review_authenticated'])
        addresses=[]
        for worker in plan['workers']:
            for group in worker['source_groups']:
                for slot in group['slots']:
                    q=r['batches'][slot['batch']][slot['item']]
                    self.assertEqual([q[k] for k in ('source_kind','url','text_sha256')],group['snapshot'])
                    self.assertEqual(slot['item_fingerprint'],fingerprint(q))
                    addresses.append((slot['batch'],slot['item']))
            for slot in worker['calibration_slots']:
                q=r['batches'][slot['batch']][slot['item']]
                self.assertTrue(q['id'].startswith('control-'))
                addresses.append((slot['batch'],slot['item']))
        self.assertCountEqual(addresses,[(i,j) for i,b in enumerate(r['batches']) for j,_ in enumerate(b)])
        self.assertEqual(plan,plan_pending_review(r,reviewers=3,expected_request_fingerprint=CAPTURE))
    def test_altered_bound_request_refused_before_assignment(self):
        from goal4_reviewed_worklist import plan_pending_review
        r=captured();r['batches'][0][0]['buyer']='different buyer'
        with self.assertRaises(ValueError):plan_pending_review(r,reviewers=3,expected_request_fingerprint=CAPTURE)
    def test_rehashed_structurally_invalid_packet_refused(self):
        from goal4_reviewed_worklist import plan_pending_review
        for change in ('duplicate','missing_identity','missing_index','missing_control','changed_control','ambiguous_kind'):
            r=captured()
            if change=='duplicate':r['batches'][1].insert(0,copy.deepcopy(r['batches'][0][0]))
            if change=='missing_identity':del r['batches'][0][0]['phrase']
            if change=='missing_index':del r['quote_window_indexes'][r['batches'][0][0]['text_sha256']]
            if change=='missing_control':r['batches'][0].pop()
            if change=='changed_control':r['batches'][0][-1]['question']='different control'
            if change=='ambiguous_kind':
                first=r['batches'][0][0];alias=copy.deepcopy(first)
                alias['candidate']='different_candidate';alias['source_kind']='different_kind'
                alias['id']=fingerprint([alias[k] for k in ('candidate','kind','phrase','decision_target','url','text_sha256')])
                r['batches'][1].insert(0,alias)
            with self.subTest(change=change),self.assertRaises(ValueError):
                plan_pending_review(r,reviewers=3,expected_request_fingerprint=fingerprint(r))
    def test_changed_snapshot_not_reused_across_same_url(self):
        from goal4_reviewed_worklist import plan_pending_review
        r=captured();q=copy.deepcopy(r['batches'][0][0]);old=q['text_sha256'];q['text_sha256']='a'*64
        q['id']=fingerprint([q[k] for k in ('candidate','kind','phrase','decision_target','url','text_sha256')])
        r['quote_window_indexes'][q['text_sha256']]=r['quote_window_indexes'][old]
        r['batches'][0].insert(0,q)
        p=plan_pending_review(r,reviewers=3,expected_request_fingerprint=fingerprint(r))
        self.assertEqual(p['counts']['unique_source_snapshots'],80)
        self.assertEqual(p['counts']['actual_questions'],93)
