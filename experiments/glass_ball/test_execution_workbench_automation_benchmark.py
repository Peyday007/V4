"""Matched fixture paths; no live human, provider or commercial outcomes."""
import unittest

class AutomationBenchmarkTests(unittest.TestCase):
    def test_complete_distinct_fixtures_match_independent_checklist(self):
        from execution_workbench_automation_benchmark import evaluate
        out=evaluate(repeats=1)
        self.assertEqual(len(out["cases"]),4)
        for c in out["cases"]:
            self.assertEqual(c["baseline"]["decision_errors"],0)
            self.assertEqual(c["workbench"]["decision_errors"],0)
            self.assertEqual(c["workbench"]["units_observed"],c["eligible_units"])
            self.assertEqual(c["baseline"]["units_observed"],c["eligible_units"])
            self.assertEqual(c["baseline"]["attempts"],c["workbench"]["attempts"])
            self.assertEqual(c["baseline"]["human_review_flags"],c["workbench"]["human_review_flags"])
            self.assertEqual(c["baseline"]["event_visits"],c["incoming_events"])
            self.assertGreater(c["workbench"]["event_visits"],c["incoming_events"])
            self.assertEqual(c["external_effects"],0)
            self.assertTrue(c["exact_trace_agreement"])
            self.assertEqual(c["workbench_coalesced"]["event_visits"],c["incoming_events"])
            self.assertEqual(c["workbench_coalesced"]["decision_errors"],0)
            self.assertTrue(c["coalesced_trace_agreement"])
            self.assertTrue(c["coalesced_final_history_agreement"])
        self.assertFalse(out["actual_superiority_proven"])
        self.assertFalse(out["execution_authorized"])
