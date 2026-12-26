"""Bound retained dispatch exact controlled comparison."""
import json
from pathlib import Path
import unittest
from execution_workbench_bound_retained_benchmark import evaluate

class BoundRetainedBenchmark(unittest.TestCase):
    def test_exact_review_and_no_worksheet_forwarding_across_four_scopes(self):
        r=evaluate()
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["exact_steps"],r["manual_steps"])
        self.assertEqual(r["exact_steps"],7)
        for k in ("exact_bound_origin_matches","exact_origin_catalog_match","exact_reader_vector_match"):
            self.assertEqual(r[k],4,k)
        self.assertEqual(r["manual_fresh_reads"],r["automatic_fresh_reads"])
        self.assertEqual(r["automatic_fresh_reads"],4)
        self.assertEqual(r["manual_semantic_reviews"],r["automatic_semantic_reviews"])
        self.assertEqual(r["automatic_semantic_reviews"],8)
        self.assertEqual(r["manual_forwarded_worksheets"],4)
        self.assertEqual(r["automatic_forwarded_worksheets"],0)
        self.assertEqual(r["manual_forwarded_worksheet_payload_bytes"],9963)
        self.assertEqual(r["automatic_forwarded_worksheet_payload_bytes"],0)
        self.assertEqual(r["added_manifest_selectors"],4)
        self.assertEqual(r["new_searches"],0)
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r,json.loads(Path(__file__).with_name("goal5_bound_retained_benchmark_receipt_20261226.json").read_text()))

if __name__=="__main__":unittest.main()
