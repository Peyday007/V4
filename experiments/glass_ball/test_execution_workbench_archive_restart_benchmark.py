"""Exact controlled benchmark regression; no actual market evidence."""
import json
from pathlib import Path
import unittest
from execution_workbench_archive_restart_benchmark import evaluate

class ArchiveRestartBenchmarkTests(unittest.TestCase):
    def test_exact_four_mechanisms_and_total_payload_including_overhead(self):
        result=evaluate()
        receipt=json.loads(Path(__file__).with_name("goal5_archive_restart_receipt.json").read_text())
        self.assertEqual(result,receipt)
        self.assertEqual(len(result["cases"]),4)
        self.assertEqual(result["exact_stages"],7)
        self.assertEqual(result["exact_reader_vectors"],4)
        self.assertEqual(result["manual_fresh_reads"],result["archive_fresh_reads"])
        self.assertEqual(result["manual_semantic_reviews"],result["archive_semantic_reviews"])
        self.assertEqual(result["archive_separate_originals"],0)
        self.assertEqual(result["net_arg_bytes_saved"],result["baseline_arg_bytes"]-result["archive_arg_bytes"])
        self.assertTrue(any(r["net_arg_bytes_saved"]<0 for r in result["cases"]))
        self.assertTrue(any(r["net_arg_bytes_saved"]>0 for r in result["cases"]))
        self.assertFalse(result["actual_superiority_proven"])
        self.assertFalse(result["execution_authorized"])
        self.assertIsNone(result["actual_human_minutes"])
