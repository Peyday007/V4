import unittest
from execution_workbench_heldout_version_benchmark import evaluate,evaluate_packing

class HeldoutVersionBenchmark(unittest.TestCase):
    def test_packing_matches_independent_cutoff_index(self):
        result=evaluate_packing()
        self.assertEqual(result["exact_cases"],4)
        self.assertEqual(sum(x["workbench"]["waves"] for x in result["cases"]),6)
        self.assertEqual(sum(x["workbench"]["reviews"] for x in result["cases"]),8)
        self.assertTrue(all(x["gates"]["original_history_preserved"] and
                            x["gates"]["remaining_pending"]==0 and not x["gates"]["execution_authorized"]
                            and x["workbench"]["reads"]==0 for x in result["cases"]))
        self.assertFalse(result["actual_superiority_proven"])

    def test_all_four_match_competent_indexed_baseline_and_keep_history(self):
        r=evaluate(repeats=1)
        self.assertEqual(r["exact_cases"],4)
        self.assertEqual(r["workbench_reads"],r["baseline_reads"])
        self.assertEqual(r["workbench_reviews"],r["baseline_reviews"])
        self.assertEqual((r["workbench_reads"],r["workbench_reviews"]),(1,7))
        self.assertTrue(all(x["gates"]["original_history_preserved"] and
                            x["gates"]["remaining_target_pending"]==0 and
                            not x["gates"]["execution_authorized"] for x in r["cases"]))
        self.assertFalse(r["actual_superiority_proven"])

if __name__=="__main__":unittest.main()
