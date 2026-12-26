"""Exact fixture parity and measured deterministic continuation workload."""
import json
from pathlib import Path
import statistics
import unittest
from execution_workbench_continuation_session_benchmark import evaluate

class ContinuationSessionBenchmarkTests(unittest.TestCase):
    def test_exact_four_scope_replay_and_deterministic_work_counts(self):
        r=evaluate()
        self.assertEqual(r,json.loads(Path(__file__).with_name("goal5_continuation_session_receipt.json").read_text()))
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["exact_stages"],7)
        self.assertEqual(r["exact_reader_vectors"],4)
        self.assertEqual(r["final_exact_originals"],13)
        self.assertEqual((r["standalone_history_validations"],r["session_history_validations"]),(14,7))
        self.assertEqual((r["standalone_preparations"],r["session_preparations"]),(14,7))
        self.assertEqual((r["standalone_wave_review_replays"],r["session_wave_review_replays"]),(20,10))
        self.assertEqual(r["standalone_fresh_reads"],r["session_fresh_reads"])
        self.assertEqual(r["standalone_semantic_reviews"],r["session_semantic_reviews"])
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])

    def test_captured_timing_receipt_arithmetic_and_scope(self):
        r=json.loads(Path(__file__).with_name("goal5_continuation_session_timing_receipt.json").read_text())
        self.assertEqual(r["repetitions"],len(r["samples"]))
        self.assertEqual(r["exact_paired_stages_per_repetition"],7)
        self.assertEqual(r["repetitions"],7)
        for k,median in r["medians_ns"].items():
            self.assertEqual(median,int(statistics.median(s[k] for s in r["samples"])))
            self.assertTrue(all(s[k]>0 for s in r["samples"]))
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        # Never assert that variable wall time must improve on another machine.
