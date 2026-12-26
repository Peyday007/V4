import unittest
from execution_workbench_resolution_preparation_benchmark import evaluate

class PreparationBenchmark(unittest.TestCase):
    def test_matched_exact_heldout_preparation(self):
        r=evaluate()
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["stages"],5)
        for k in ("exact_event_trace_matches","pending_matches","attempt_count_matches","preparation_history_unchanged"):
            self.assertEqual(r[k],r["stages"])
        self.assertEqual(r["manual_resolution_fields"],8*r["explicit_choices"])
        self.assertEqual(r["caller_choice_fields"],4*r["explicit_choices"])
        self.assertEqual(r["retry_rule_matches"],2)
        self.assertEqual(r["resolution_attempts"],0)
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["actual_superiority_proven"])
