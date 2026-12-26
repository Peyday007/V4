import unittest
from execution_workbench_bound_continuation_benchmark import evaluate

class BoundContinuationBenchmark(unittest.TestCase):
    def test_four_matched_scopes_no_repeat_search(self):
        r=evaluate()
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["exact_decision_history_matches"],4)
        self.assertEqual(r["exact_reader_call_matches"],4)
        self.assertEqual(r["baseline_fresh_reads"],r["direct_fresh_reads"])
        self.assertEqual(r["direct_fresh_reads"],2)
        self.assertEqual(r["baseline_semantic_reviews"],r["direct_semantic_reviews"])
        self.assertEqual(r["direct_semantic_reviews"],4)
        self.assertEqual(r["baseline_forwarded_directives"],3)
        self.assertEqual(r["baseline_forwarded_round_options"],21)
        self.assertEqual(r["direct_forwarded_directives"],0)
        self.assertEqual(r["direct_forwarded_round_options"],0)
        self.assertEqual(r["direct_manifest_selectors"],3)
        self.assertEqual(r["retained_only_routes"],1)
        self.assertEqual(r["new_search_calls"],0)
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["actual_superiority_proven"])
if __name__=="__main__":unittest.main()
