"""Controlled benchmark must count actual work and retained decision scope."""
import unittest
from execution_workbench_priority_benchmark import evaluate

class PriorityBenchmarkTests(unittest.TestCase):
    def test_competent_baseline_matched_and_no_missing_work(self):
        b=evaluate(repeats=1)
        self.assertEqual(len(b["cases"]),4)
        a=b["aggregate"]
        for arm in ("baseline","workbench"):
            self.assertEqual(a[arm]["route_errors"],0)
            self.assertEqual(a[arm]["retrieval_errors"],0)
            self.assertEqual(a[arm]["wrong_deferrals"],0)
            self.assertEqual(a[arm]["retained_cells"],24)
            self.assertEqual(a[arm]["obtained_associations"],16)
            self.assertEqual(a[arm]["decision_searches"],16)
            self.assertEqual(a[arm]["reader_calls"],8)
        self.assertEqual(a["workbench"]["other_general_searches"],10)
        self.assertTrue(all(c["workbench"]["receipt_revalidations"]==3 for c in b["cases"]))
        self.assertFalse(b["real_world_improvement_proven"])
