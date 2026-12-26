"""Controlled comparison, no real evidence, action, or economic outcome."""
import unittest
from execution_workbench_recovery_worklist_benchmark import evaluate

class WorklistBenchmark(unittest.TestCase):
    def test_exact_reconstruction(self):
        r=evaluate()
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["matched_snapshots"],r["snapshots"])
        self.assertEqual(r["restart_matches"],r["snapshots"])
        self.assertEqual(r["manual_original_event_lookups"],r["pending_rows"])
        self.assertEqual(r["generated_row_reads"],r["pending_rows"])
        self.assertEqual(r["generated_caller_address_values_assembled"],0)
        self.assertEqual(r["empty_restart_attempts"],0)
        self.assertEqual(r["selected_outcomes"],0)
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["actual_superiority_proven"])
