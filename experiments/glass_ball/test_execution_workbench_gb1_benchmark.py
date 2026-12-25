"""Offline exact upstream fixtures, not commercial superiority evidence."""
import unittest
from execution_workbench_gb1_benchmark import evaluate, compare_entry_paths

class ScopedGB1Benchmark(unittest.TestCase):
    def test_matched_checklist_transport_and_receipt_gate_preservation(self):
        r=evaluate(repeats=1)
        self.assertEqual(r["aggregate"]["reference"],r["aggregate"]["workbench"])
        self.assertEqual(r["aggregate"]["workbench"],dict(
            additional_retained_reads=0,all_checks=156,fresh_reads=4,independent_gates=1,
            out_of_scope_calls=0,receipt_line_gates=5,retained_context_checks=12,
            search_calls=8,selected_context_checks=12,unresolved_checks=156))
        self.assertFalse(r["real_world_improvement_proven"])
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r["external_provider_calls"],0)

    def test_direct_check_key_path_reduces_preparation_not_evidence_requirements(self):
        r=compare_entry_paths(repeats=1)
        self.assertEqual(r["prepare_calls_per_aggregate_pass"],{"task_id":24,"check_id":16})
        self.assertTrue(all(c["same_transport_and_gate_results"] for c in r["cases"]))
        self.assertFalse(r["real_world_improvement_proven"])
        self.assertFalse(r["execution_authorized"])
