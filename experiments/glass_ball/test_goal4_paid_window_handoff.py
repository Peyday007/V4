"""Controlled tests of exact owner workload policy from a local projection.
Never convert a statistical planning proxy into evidence or permission."""
import os
import unittest
from pathlib import Path
from goal4_review_scope_replay import load_module

PATH=os.environ.get('GOAL4_WORKLOAD_GATE')

@unittest.skipUnless(PATH,'exact integrated G1 workload projection supplied')
class WorkloadWindowTests(unittest.TestCase):
    def setUp(self):
        self.w=load_module(Path(PATH),'paid_window')
    def test_three_wave_policy_not_satisfied_by_window_too_short_to_launch(self):
        for minutes in (10,15,18):
            result=self.w.workload_decision(36,36,minutes)
            self.assertEqual(result['decision'],'HOLD_WINDOW_TOO_SHORT_FOR_MINIMUM_WAVES')
            self.assertEqual(result['minimum_model_minutes_estimate'],19)
        self.assertEqual(self.w.workload_decision(36,36,19)['decision'],'WORKLOAD_SUFFICIENT_ESTIMATE_ONLY')
    def test_bounded_exact_queue_not_future_unimplemented_capacity(self):
        with self.assertRaises(ValueError):
            self.w.workload_decision(123,140,90)
    def test_actual_short_queues_and_unreviewed_queue_remain_holds(self):
        for args in ((8,10,90),(8,8,90),(0,36,25)):
            r=self.w.workload_decision(*args)
            self.assertEqual(r['decision'],'HOLD_INSUFFICIENT_REVIEWED_WORK')
            self.assertIsNone(r['estimated_supported_window'])
            self.assertFalse(r['rental_authorized'])
        r=self.w.workload_decision(36,36,25)
        self.assertEqual(r['estimated_supported_window'],[19,33])
        self.assertEqual(r['decision'],'WORKLOAD_SUFFICIENT_ESTIMATE_ONLY')
        self.assertEqual(self.w.workload_decision(36,36,34)['decision'],'HOLD_INSUFFICIENT_REVIEWED_WORK')
        self.assertFalse(r['commercial_qualification'])
        self.assertFalse(r['rental_authorized'])
