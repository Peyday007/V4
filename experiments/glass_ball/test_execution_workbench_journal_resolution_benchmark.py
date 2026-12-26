import unittest
from execution_workbench_journal_resolution_benchmark import evaluate

class JournalResolutionBenchmark(unittest.TestCase):
    def test_matched_exact_local_state_and_no_export(self):
        r=evaluate()
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["stages"],5)
        for key in ("exact_preparation_matches","exact_event_trace_matches","pending_matches",
                    "attempt_count_matches","journal_bytes_unchanged"):
            self.assertEqual(r[key],5,key)
        self.assertEqual(r["baseline_history_records"],8)
        self.assertGreater(r["baseline_history_payload_bytes"],0)
        self.assertEqual(r["direct_history_records"],0)
        self.assertEqual(r["direct_history_payload_bytes"],0)
        self.assertEqual(r["direct_journal_path_fields"],5)
        self.assertEqual(r["retry_rule_matches"],2)
        self.assertEqual(r["resolution_attempts"],0)
        self.assertEqual(r["external_effects"],0)
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["actual_superiority_proven"])
if __name__=="__main__":unittest.main()
