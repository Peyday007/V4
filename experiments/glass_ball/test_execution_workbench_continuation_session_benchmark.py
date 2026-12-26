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

    def test_full_completion_and_append_fixture_parity(self):
        r=evaluate(full=True)
        self.assertEqual(r,json.loads(Path(__file__).with_name("goal5_full_continuation_session_receipt.json").read_text()))
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["exact_stages"],7)
        self.assertEqual(r["final_exact_originals"],13)
        self.assertEqual(r["exact_reader_vectors"],4)
        for k,expected in {
            "history_validations":(21,7),"wave_review_replays":(37,17),
            "preparations":(14,7),"archive_decodes":(21,14),"round_record_checks":(21,21),
            "fresh_reads":(4,4),"semantic_reviews":(8,8),
        }.items():
            self.assertEqual((r["standalone_"+k],r["session_"+k]),expected)
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])

    def test_full_timing_receipt_arithmetic(self):
        r=json.loads(Path(__file__).with_name("goal5_full_continuation_session_timing_receipt.json").read_text())
        self.assertEqual(r["repetitions"],7)
        self.assertEqual(r["exact_paired_stages_per_repetition"],7)
        for k,median in r["medians_ns"].items():
            self.assertEqual(median,int(statistics.median(s[k] for s in r["samples"])))
            self.assertTrue(all(s[k]>0 for s in r["samples"]))
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])

    def test_bound_archive_full_three_arm_parity(self):
        r=evaluate(full=True,archive_bound=True)
        self.assertEqual(r,json.loads(Path(__file__).with_name("goal5_bound_archive_session_receipt.json").read_text()))
        self.assertEqual((r["exact_stages"],r["final_exact_originals"],r["exact_reader_vectors"]),(7,13,4))
        self.assertEqual((r["standalone_archive_decodes"],r["session_archive_decodes"],r["bound_archive_archive_decodes"]),(21,14,7))
        for key,value in (("fresh_reads",4),("semantic_reviews",8),("wave_review_replays",17),
                          ("history_validations",7),("preparations",7),("round_record_checks",21)):
            self.assertEqual(r["bound_archive_"+key],value)
            self.assertEqual(r["session_"+key],value)
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])

    def test_three_arm_timing_receipt_arithmetic(self):
        r=json.loads(Path(__file__).with_name("goal5_bound_archive_session_timing_receipt.json").read_text())
        self.assertEqual((r["repetitions"],r["exact_paired_stages_per_repetition"]),(7,7))
        self.assertEqual(len(r["samples"]),7)
        self.assertEqual(set(r["medians_ns"]),{f"{a}_{k}_ns" for a in ("standalone","session","bound_archive") for k in ("cpu","wall")})
        for k,median in r["medians_ns"].items():
            self.assertEqual(median,int(statistics.median(s[k] for s in r["samples"])))
            self.assertTrue(all(s[k]>0 for s in r["samples"]))
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
