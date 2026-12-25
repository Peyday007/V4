"""Actual timed, offline CPU fixture comparison; no performance thresholds."""
import unittest

class MeasurementBenchmarkTests(unittest.TestCase):
    def test_three_distinct_competent_baseline_comparisons_cover_every_trial(self):
        from execution_workbench_measurement_benchmark import evaluate
        result=evaluate(repeats=2,copies=2)
        self.assertEqual(len(result["cases"]),3)
        self.assertEqual(len({x["profile_fingerprint"] for x in result["cases"]}),3)
        for case in result["cases"]:
            self.assertEqual(case["measurement"]["baseline"],"Reference")
            for row in case["measurement"]["implementations"]:
                self.assertEqual(row["correct_count"],row["eligible_unit_trials"])
                self.assertGreater(row["eligible_unit_trials"],0)
                self.assertEqual(row["error_count"]+row["timeout_count"]+row["handoff_count"]+row["wrong_output_count"],0)
                self.assertGreaterEqual(row["wall_ns"],0)
            self.assertFalse(case["measurement"]["actual_performance_authenticated"])
        self.assertFalse(result["best_proven"])
        self.assertFalse(result["execution_authorized"])
