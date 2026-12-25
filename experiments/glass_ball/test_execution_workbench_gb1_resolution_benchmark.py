"""Reproducible controlled matched workbench comparison."""
import unittest
from execution_workbench_gb1_resolution_benchmark import evaluate

class ResolutionBenchmarkTests(unittest.TestCase):
    def test_explicit_reference_two_call_one_call_same_transport_and_holds(self):
        result=evaluate(1)
        self.assertEqual(len(result["cases"]),14)
        self.assertEqual(result["prepare_calls_per_pass"],{"two_call":28,"one_call":14})
        self.assertEqual(result["matched_metric_totals"],dict(all_checks=548,unverified_checks=548,
            public_associations=18,collected_context_associations=18,searches=9,fresh_reads=12,
            out_of_scope_calls=0,external_addresses=84,receipt_roles=86,declared_spans=17,contradictions=2))
        self.assertTrue(all(c["exact_rounds_equal"] for c in result["cases"]))
        self.assertFalse(result["real_world_improvement_proven"])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(result["external_provider_calls"],0)
