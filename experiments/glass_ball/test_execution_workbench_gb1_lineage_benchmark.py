import unittest
from execution_workbench_gb1_lineage_benchmark import evaluate
class LineageBenchmark(unittest.TestCase):
    def test_matched_projections_and_measured_review_counts(self):
        r=evaluate(1)
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(sum(c["matched_reviewed_check_associations"] for c in r["cases"]),8)
        self.assertEqual(r["totals"]["index"],{"history_validation_calls":16,"nonempty_history_validation_calls":4,"history_wave_inputs":8,"archived_review_replays":8})
        self.assertEqual(r["totals"]["full_recompletion"],{"history_validation_calls":16,"nonempty_history_validation_calls":12,"history_wave_inputs":16,"archived_review_replays":16})
        self.assertEqual(r["totals"]["metadata_checklist"]["archived_review_replays"],0)
        self.assertTrue(all(c["exact_lineage_projection_equal"] for c in r["cases"]))
        self.assertFalse(r["real_world_improvement_proven"])
        self.assertEqual(r["external_provider_calls"],0)
