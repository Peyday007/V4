"""Controlled transition benchmark acceptance, never commercial evidence."""
import unittest

class TransitionBenchmarkTests(unittest.TestCase):
    def test_competent_baseline_and_seven_distinct_oracles(self):
        from execution_workbench_transition_benchmark import evaluate
        result=evaluate(repeats=1)
        self.assertEqual(len(result["cases"]),7)
        self.assertEqual(result["exact_parity_cases"],len(result["cases"]))
        self.assertTrue(all(c["oracle_passed"] and c["exact_task_scope_parity"] for c in result["cases"]))
        self.assertEqual(result["totals"]["baseline_snapshot_reviews"],3*len(result["cases"]))
        self.assertEqual(result["totals"]["integrated_snapshot_reviews"],2*len(result["cases"]))
        self.assertEqual(result["totals"]["source_calls"],0)
        self.assertFalse(result["actual_superiority_proven"])
        self.assertFalse(result["execution_authorized"])
