import unittest
from execution_workbench_multi_continuation_benchmark import evaluate
class MultiContinuationBenchmark(unittest.TestCase):
    def test_four_scopes_exact_union_and_shared_budget(self):
        r=evaluate()
        self.assertEqual(len(r["cases"]),4)
        for k in ("exact_origin_catalog_matches","exact_history_decision_matches","exact_reader_vector_matches"):
            self.assertEqual(r[k],4,k)
        self.assertEqual(r["original_attributions"],8)
        self.assertEqual(r["unique_lead_rows"],7)
        self.assertEqual(r["baseline_reads"],r["direct_reads"])
        self.assertEqual(r["direct_reads"],6)
        self.assertEqual(r["baseline_reviews"],r["direct_reviews"])
        self.assertEqual(r["direct_reviews"],7)
        self.assertEqual(r["baseline_union_directives"],6)
        self.assertEqual(r["direct_union_directives"],0)
        self.assertEqual(r["manifest_selectors"],4)
        self.assertEqual(r["partial_origin_holds_preserved"],1)
        self.assertEqual(r["search_calls"],0)
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
if __name__=="__main__":unittest.main()
