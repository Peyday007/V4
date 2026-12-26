"""Controlled archive file pointer comparison with explicit I/O denominator."""
import json
from pathlib import Path
import unittest
from execution_workbench_archive_file_benchmark import evaluate

class ArchiveFileBenchmarkTests(unittest.TestCase):
    def test_exact_four_mechanisms_and_file_bytes_separately(self):
        result=evaluate()
        receipt=json.loads(Path(__file__).with_name("goal5_archive_file_receipt.json").read_text())
        self.assertEqual(result,receipt)
        self.assertEqual(len(result["cases"]),4)
        self.assertEqual(result["exact_stages"],7)
        self.assertEqual(result["exact_reader_vectors"],4)
        self.assertEqual(result["memory_fresh_reads"],result["file_fresh_reads"])
        self.assertEqual(result["memory_semantic_reviews"],result["file_semantic_reviews"])
        self.assertEqual(result["caller_arg_bytes_saved"],result["memory_arg_bytes"]-result["file_arg_bytes"])
        self.assertEqual(result["local_archive_reads"],2*result["exact_stages"])
        self.assertGreater(result["local_archive_file_bytes_read"],result["caller_arg_bytes_saved"])
        self.assertFalse(result["actual_superiority_proven"])
        self.assertFalse(result["execution_authorized"])
        self.assertIsNone(result["actual_human_minutes"])
