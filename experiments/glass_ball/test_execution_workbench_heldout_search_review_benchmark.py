"""The four controlled end-to-end cases must preserve every scoped decision."""
import unittest
from execution_workbench_heldout_search_review_benchmark import evaluate

class IntegratedSearchReviewBenchmark(unittest.TestCase):
    def test_matches_independent_checklist(self):
        receipt=evaluate()
        self.assertEqual(receipt["exact_cases"],4)
        self.assertEqual(receipt["checklist_reads"],receipt["workbench_reads"])
        self.assertEqual(receipt["checklist_reviews"],receipt["workbench_reviews"])
        self.assertFalse(receipt["actual_superiority_proven"])
        self.assertFalse(receipt["execution_authorized"])

if __name__=="__main__":unittest.main()
