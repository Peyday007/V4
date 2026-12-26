"""Replay the independent fixed cohort oracle; no actual outcome claims."""
import unittest
from execution_workbench_heldout_cohort_benchmark import evaluate
class HeldoutCohortBenchmarkTests(unittest.TestCase):
    def test_exact_cash_guardrails_denominators_and_no_authority(self):
        r=evaluate(repeats=1)
        self.assertEqual((r["baseline_exact"],r["workbench_exact"],r["assigned_units"]),(4,4,24))
        self.assertEqual(len(r["negative_controls"]),13)
        self.assertTrue(all(r["negative_controls"].values()))
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertIsNone(r["actual_cash"])
        self.assertIsNone(r["actual_human_minutes"])
if __name__=="__main__":unittest.main()
