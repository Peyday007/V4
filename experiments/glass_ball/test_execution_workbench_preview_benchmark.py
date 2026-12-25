"""Explicit offline research-workflow comparison, no commercial inference."""
import unittest


class PreviewBenchmarkTests(unittest.TestCase):
    def test_distinct_fixture_mechanisms_match_competent_cached_baseline(self):
        from execution_workbench_preview_benchmark import evaluate
        r=evaluate(repeats=1)
        self.assertEqual(len(r["cases"]),3)
        self.assertEqual(r["aggregate"]["task_routes_retained"],57)
        self.assertEqual(r["aggregate"]["association_errors"],0)
        self.assertEqual(r["aggregate"]["baseline_search_calls"],r["aggregate"]["workbench_search_calls"])
        self.assertEqual(r["aggregate"]["baseline_fresh_reads"],r["aggregate"]["workbench_fresh_reads"])
        self.assertEqual(r["aggregate"]["additional_resume_search_calls"],0)
        self.assertEqual(r["aggregate"]["session_association_errors"],0)
        self.assertEqual(r["aggregate"]["session_search_calls"],r["aggregate"]["baseline_search_calls"])
        self.assertEqual(r["aggregate"]["session_fresh_reads"],r["aggregate"]["baseline_fresh_reads"])
        self.assertEqual(r["aggregate"]["session_additional_resume_search_calls"],0)
        self.assertFalse(r["real_world_improvement_proven"])
