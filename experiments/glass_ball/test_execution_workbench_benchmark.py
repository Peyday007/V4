"""Fair cache-aware controlled transport benchmark, not commercial evidence."""
import unittest


class HeldOutBenchmarkTests(unittest.TestCase):
    def test_cache_aware_baseline_comparison_preserves_expected_coverage(self):
        from execution_workbench_benchmark import evaluate
        report = evaluate(repeats=1)
        self.assertEqual(len(report["cases"]), 3)
        for case in report["cases"]:
            self.assertEqual(case["baseline"]["status_correct"], 3)
            self.assertEqual(case["workbench"]["status_correct"], 3)
            self.assertEqual(case["baseline"]["association_errors"], 0)
            self.assertEqual(case["workbench"]["association_errors"], 0)
            self.assertEqual(case["baseline"]["read_calls"], case["workbench"]["read_calls"])
            self.assertEqual(case["workbench"]["default_levers_retained"], 19)
        self.assertEqual(report["aggregate"]["requested_associations"], 12)
        self.assertEqual(report["aggregate"]["competent_baseline_reads"], 9)
        self.assertEqual(report["aggregate"]["workbench_reads"], 9)
        self.assertEqual(report["aggregate"]["expected_successful_associations"], 10)
        self.assertEqual(report["aggregate"]["workbench_status_correct"], 9)
        self.assertFalse(report["real_world_improvement_proven"])


if __name__ == "__main__":
    unittest.main()
