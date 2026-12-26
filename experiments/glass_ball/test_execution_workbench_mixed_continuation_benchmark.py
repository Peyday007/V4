"""Matched fixture benchmark never asserts actual commercial outcome."""
import json
from pathlib import Path
import tempfile
import unittest
from execution_workbench_mixed_continuation_benchmark import evaluate

class MixedContinuationBenchmark(unittest.TestCase):
    def test_four_mechanisms_match_competent_manual_route(self):
        r=evaluate()
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["exact_steps"],r["manual_steps"])
        self.assertEqual(r["exact_steps"],7)
        self.assertEqual(r["exact_origin_catalog_matches"],4)
        self.assertEqual(r["exact_reader_vector_matches"],4)
        self.assertEqual(r["manual_fresh_reads"],r["automatic_fresh_reads"])
        self.assertEqual(r["automatic_fresh_reads"],4)
        self.assertEqual(r["manual_semantic_reviews"],r["automatic_semantic_reviews"])
        self.assertEqual(r["automatic_semantic_reviews"],8)
        self.assertEqual(r["initial_automatic_fresh_requests"],1)
        self.assertEqual(r["new_searches"],0)
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertIsNone(r["actual_cash"])
        receipt=json.loads(Path(__file__).with_name("goal5_mixed_continuation_benchmark_receipt_20261226.json").read_text())
        self.assertEqual(receipt["parent_initial_fresh_requests"],5)
        self.assertEqual(receipt["parent_initial_requests_not_needed_in_fixture_route"],2)
        keys={"exact_parent_source_blob","parent_initial_fresh_requests","deferred_initial_parent_requests",
              "parent_initial_requests_not_needed_in_fixture_route"}
        for row in receipt["cases"]:
            for k in keys:row.pop(k,None)
        for k in keys:receipt.pop(k,None)
        self.assertEqual(receipt,r)
    def test_parent_replay_refuses_unverified_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"other.py";source.write_text("raise AssertionError('must never execute')")
            with self.assertRaises(ValueError):evaluate(source)

if __name__=="__main__":unittest.main()
