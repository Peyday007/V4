"""Controlled independent-oracle replay; not real-world execution evidence."""
import unittest
from execution_workbench_heldout_context_benchmark import evaluate

class HeldoutContextBenchmarkTests(unittest.TestCase):
    def test_exact_matched_mechanisms_without_authority(self):
        r=evaluate(repeats=1)
        self.assertEqual((r["baseline_exact"],r["workbench_exact"]),(4,4))
        self.assertEqual((r["baseline_fresh_reads"],r["workbench_fresh_reads"]),(14,14))
        self.assertEqual((r["baseline_associations"],r["workbench_associations"]),(25,25))
        for arm in ("baseline","workbench"):
            self.assertEqual(sum(w["duplicates"] for c in r["results"] for w in c[arm]),3)
        self.assertFalse(r["actual_superiority_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertIsNone(r["actual_cash"])
        self.assertIsNone(r["actual_human_minutes"])

if __name__=="__main__":unittest.main()
