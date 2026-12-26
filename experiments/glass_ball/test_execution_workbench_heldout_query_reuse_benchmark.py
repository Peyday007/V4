"""Controlled benchmark, no claim of real-world research or advantage."""
import unittest
from execution_workbench_heldout_query_reuse_benchmark import evaluate

class QueryReuseBenchmark(unittest.TestCase):
    def test_matched_predeclared_cases_preserve_queries_that_matter(self):
        r=evaluate()
        self.assertEqual(r["matched_cases"],4)
        self.assertEqual((r["prior_search_calls"],r["workbench_search_calls"]),(13,11))
        self.assertTrue(all(c["other_query_associations_unchanged"] and c["original_waves_preserved"] for c in r["cases"]))
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
