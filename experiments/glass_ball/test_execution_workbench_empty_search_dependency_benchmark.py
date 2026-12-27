"""Controlled empty search cannot reject an alternative or unlock a dependent."""
import unittest
from execution_workbench_empty_search_dependency_benchmark import evaluate

class EmptySearchDependencyBenchmark(unittest.TestCase):
    def test_four_exact_manual_comparator_cases(self):
        r=evaluate(repeats=1)
        self.assertEqual(r["matched_cases"],4)
        self.assertEqual(sum(c["workbench"]["search_calls"] for c in r["cases"]),12)
        self.assertEqual(sum(c["workbench"]["source_reads"] for c in r["cases"]),8)
        self.assertEqual(sum(c["workbench"]["association_reviews"] for c in r["cases"]),14)
        self.assertEqual(sum(c["workbench"]["dependent_reviewed"] for c in r["cases"]),2)
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertTrue(all(c["exact_trace_match"] and c["exact_frontier_match"] for c in r["cases"]))

if __name__=="__main__":unittest.main()
