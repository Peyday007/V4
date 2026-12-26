"""Regression for controlled matched recovery, not a commercial claim."""
import unittest
from execution_workbench_automation_recovery_benchmark import evaluate

class RecoveryBenchmark(unittest.TestCase):
    def test_four_mechanisms_match_predeclared_checklist_and_atomic_history(self):
        r=evaluate()
        self.assertEqual(r["matched_cases"],4)
        self.assertEqual(r["durable_pure_matches"],4)
        self.assertEqual(r["immutability_controls"],4)
        self.assertEqual(r["checklist_attempts"],r["workbench_attempts"])
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["actual_superiority_proven"])

if __name__=="__main__":unittest.main()
