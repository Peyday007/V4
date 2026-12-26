"""Initial completion exact held-out replay; variable timing not asserted."""
import json
from pathlib import Path
import statistics
import unittest

from execution_workbench_initial_completion_benchmark import evaluate


class InitialCompletionBenchmarkTests(unittest.TestCase):
    def test_exact_search_read_decision_and_completion_parity(self):
        out=evaluate()
        self.assertEqual(out,json.loads(Path(__file__).with_name("goal5_initial_session_completion_receipt.json").read_text()))
        self.assertEqual((out["exact_completions"],out["exact_search_and_read_vectors"]),(3,3))
        self.assertEqual((out["search_calls"],out["fresh_reads"],out["semantic_notes"]),(9,4,7))
        self.assertEqual((out["standalone_completion_history_validations"],out["session_completion_history_validations"]),(6,3))
        self.assertEqual((out["standalone_completion_wave_reviews"],out["session_completion_wave_reviews"]),(9,6))
        self.assertFalse(out["actual_superiority_proven"])
        self.assertFalse(out["execution_authorized"])

    def test_timing_receipt_arithmetic(self):
        out=json.loads(Path(__file__).with_name("goal5_initial_session_completion_timing_receipt.json").read_text())
        self.assertEqual(len(out["samples"]),7)
        self.assertEqual(out["exact_paired_cases_per_repetition"],3)
        for k,v in out["medians_ns"].items():
            self.assertEqual(v,int(statistics.median(s[k] for s in out["samples"])))
            self.assertTrue(all(s[k]>0 for s in out["samples"]))
        self.assertFalse(out["actual_superiority_proven"])
        self.assertFalse(out["execution_authorized"])
