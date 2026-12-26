"""Labeled controlled archive completion and restart comparison."""
import json
from pathlib import Path
import unittest
from execution_workbench_archive_completion_benchmark import evaluate

class ArchiveCompletionBenchmarkTests(unittest.TestCase):
    def test_exact_four_scopes_and_complete_original_round_retention(self):
        r=evaluate()
        self.assertEqual(r,json.loads(Path(__file__).with_name("goal5_archive_completion_receipt.json").read_text()))
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["exact_stages"],7)
        self.assertEqual(r["exact_reader_vectors"],4)
        self.assertEqual(r["newly_retained_rounds"],7)
        self.assertEqual(r["final_exact_originals"],13)
        self.assertEqual(r["omission_controls_reproduced"],7)
        self.assertEqual(r["stale_recompletion_refused"],7)
        self.assertEqual(r["manual_completion_calls"],14)
        self.assertEqual(r["bound_completion_calls"],7)
        self.assertEqual(r["manual_fresh_reads"],r["bound_fresh_reads"])
        self.assertEqual(r["manual_semantic_reviews"],r["bound_semantic_reviews"])
        self.assertEqual(r["net_completion_argument_bytes_saved"],r["manual_completion_payload_bytes"]-r["bound_completion_payload_bytes"])
        self.assertTrue(all(c["net_completion_argument_bytes_saved"]>0 for c in r["cases"]))
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertIsNone(r["actual_cash"])
        self.assertIsNone(r["actual_human_minutes"])
