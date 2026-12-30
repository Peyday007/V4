"""Reproducible offline checks for orchestration baseline parity."""
import unittest
from execution_workbench_cohort_review_benchmark import evaluate


class CohortReviewBenchmarkTests(unittest.TestCase):
    def test_competent_baseline_parity_preserves_every_review_and_hold(self):
        result=evaluate(repeats=1)
        self.assertEqual(result["exact_parity_cases"],5)
        self.assertEqual(result["totals"],dict(declared_recorded_units=76,union_units=78,
            original_review_tasks=29,baseline_caller_review_invocations=10,integrated_caller_review_invocations=5,
            baseline_caller_task_links=29,integrated_caller_task_links=0,source_calls=0))
        self.assertEqual([r["material_unit_differences"] for r in result["cases"]],[0,0,16,0,4])
        self.assertEqual([r["consolidated_comparison_present"] for r in result["cases"]],[True,True,False,False,False])
        self.assertTrue(all(r["exact_task_scope_parity"] and r["exact_denominator_parity"] for r in result["cases"]))
        self.assertFalse(result["actual_superiority_proven"])
        self.assertFalse(result["execution_authorized"])
        for r in result["cases"]:
            self.assertTrue(all(len(values)==1 and values[0]>0 for values in r["local_wall_ns_samples"].values()))

    def test_invalid_repeat_count(self):
        for invalid in (0,26,True,"5"):
            with self.assertRaises(ValueError):evaluate(invalid)

    def test_guardrail_sensitivity_parity_and_avoided_replay(self):
        from execution_workbench_cohort_review_benchmark import evaluate_guardrail_sensitivity
        r=evaluate_guardrail_sensitivity(repeats=1)
        self.assertEqual((r["exact_parity_cases"],r["held_controls"],r["baseline_comparisons"],r["direct_comparisons"]),(3,3,6,3))
        self.assertEqual([c["pairs"] for c in r["cases"]],[6,8,12])
        self.assertTrue(all(c["exact_original_task_parity"] and c["exact_diagnostic_parity"] for c in r["cases"]))
        self.assertFalse(r["actual_superiority_proven"]);self.assertFalse(r["execution_authorized"])
