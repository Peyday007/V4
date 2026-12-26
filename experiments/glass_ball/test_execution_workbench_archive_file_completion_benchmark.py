"""Exact controlled file completion parity; no live performance claims."""
import json
from pathlib import Path
import unittest
from execution_workbench_archive_file_completion_benchmark import evaluate

class FileCompletionBenchmarkTests(unittest.TestCase):
    def test_exact_file_completions_and_actual_file_reads(self):
        r=evaluate()
        self.assertEqual(r,json.loads(Path(__file__).with_name("goal5_archive_file_completion_receipt.json").read_text()))
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["exact_file_completions"],7)
        self.assertEqual(r["actual_file_reads"],7)
        self.assertEqual(r["exact_reader_vectors"],4)
        self.assertEqual(r["final_exact_originals"],13)
        self.assertEqual(r["caller_arg_bytes_saved"],r["memory_completion_arg_bytes"]-r["file_completion_arg_bytes"])
        self.assertEqual(r["same_input_fresh_reads"],4)
        self.assertEqual(r["same_input_semantic_reviews"],8)
        self.assertGreater(r["actual_file_bytes_read"],r["caller_arg_bytes_saved"])
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertIsNone(r["actual_cash"])
        self.assertIsNone(r["actual_human_minutes"])
