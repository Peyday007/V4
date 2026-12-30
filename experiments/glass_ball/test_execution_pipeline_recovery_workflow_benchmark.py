import unittest
from execution_pipeline_recovery_workflow_benchmark import evaluate_catalog_materialization,evaluate,evaluate_compatible_windows,evaluate_catalog

class HeldoutRecoveryWorkflow(unittest.TestCase):
    def test_exact_offline_parity_and_no_claimed_external_gain(self):
        x=evaluate(repeats=1)
        self.assertEqual(x["matched_completions"],6)
        self.assertEqual(x["exact_task_rows_across_stages"],504)
        self.assertEqual(x["original_question_rows_across_stages"],140)
        self.assertEqual(x["physical_fixture_observations"],3)
        self.assertEqual(x["grouped_batch_count"],4)
        self.assertEqual(x["grouped_batch_exact"],4)
        self.assertEqual(x["grouped_distinct_observation_count"],3)
        self.assertEqual(x["grouped_capture_references"],4)
        self.assertEqual(x["grouped_reused_observation_references"],1)
        self.assertGreater(x["native_median_fresh_batch_wall_ns"],0)
        self.assertGreater(x["grouped_median_fresh_batch_wall_ns"],0)
        self.assertEqual(x["competent_group_requests"],x["generated_group_requests"])
        self.assertEqual(x["grouped_requests_avoided_vs_separate"],2)
        self.assertEqual(x["selected_action_selector_fields_prepopulated"],13)
        self.assertEqual(x["selector_fields_prepopulated_across_presented_actions"],28)
        self.assertTrue(x["shared_choices_attachment_still_required"])
        self.assertLess(x["worksheet_bytes"],x["native_preview_bytes"])
        self.assertFalse(x["actual_superiority_proven"])
        self.assertEqual(x["real_source_reads"],0)
        self.assertIsNone(x["actual_cash"])


    def test_compatible_window_comparison_exact_and_competent(self):
        x=evaluate_compatible_windows(repeats=1)
        self.assertEqual(x["matched_completions"],3)
        self.assertEqual(x["original_question_rows"],20)
        self.assertEqual(x["exact_cutoff_projected_groups"],5)
        self.assertEqual(x["manual_overlap_aware_projected_slots"],3)
        self.assertEqual(x["workbench_projected_slots"],3)
        self.assertEqual(x["distinct_fixture_observations"],3)
        self.assertEqual(x["avoided_slots_vs_exact_cutoff"],2)
        self.assertEqual(x["avoided_slots_vs_overlap_aware"],0)
        self.assertTrue(all(s["exact"] for s in x["stages"]))
        self.assertEqual(x["distinct_scoped_review_associations"],5)
        self.assertFalse(x["actual_superiority_proven"])
        self.assertFalse(x["execution_authorized"])
        self.assertEqual(x["real_source_reads"],0)


    def test_catalog_benchmark_exact_and_distinct_physical_versions(self):
        x=evaluate_catalog(repeats=1)
        self.assertEqual(x["matched_native_rounds"],6)
        self.assertEqual(x["matched_completed_cases"],6)
        self.assertEqual([s["distinct_assertions"] for s in x["scenarios"]],[3,5])
        for s in x["scenarios"]:
            self.assertEqual(s["scoped_assertion_references"],6)
            self.assertEqual(s["original_questions"],20)
            self.assertEqual(s["distinct_scoped_review_associations"],5)
            self.assertEqual(s["fresh_unavailable_count"],1)
            self.assertEqual(s["native_final_chain_bytes"],s["catalog_final_chain_bytes"])
            self.assertLess(s["catalog_assertion_bytes"],s["separate_scoped_assertion_bytes"])
            self.assertTrue(s["compact_review_exact_reconstruction"])
            self.assertTrue(s["referenced_review_exact_reconstruction"])
            self.assertEqual(s["current_body_reference_count"],0)
            self.assertEqual(s["materialized_current_case_count"],3)
            self.assertLess(s["compact_review_artifact_bytes"],s["catalog_review_artifact_bytes"])
            self.assertEqual(s["call_counts"]["catalog_prepare"],dict(restores=1,native_next_views=1))
            self.assertEqual(s["call_counts"]["catalog_append"],dict(restores=1,native_next_views=3))
            self.assertEqual(s["call_counts"]["native_prepare"],dict(restores=4,native_next_views=4))
            self.assertEqual(s["call_counts"]["native_append"],dict(restores=7,native_next_views=16))
        self.assertEqual(x["real_source_reads"],0)
        self.assertFalse(x["actual_superiority_proven"]);self.assertFalse(x["execution_authorized"])

    def test_catalog_body_reference_benchmark_varied_payloads_and_versions(self):
        x=evaluate_catalog(repeats=1,reference_payloads=True)
        self.assertEqual(x["matched_native_rounds"],6);self.assertEqual(x["matched_completed_cases"],6)
        self.assertEqual([s["current_body_reference_count"] for s in x["scenarios"]],[3,5])
        for s in x["scenarios"]:
            self.assertEqual(s["materialized_current_case_count"],3)
            self.assertTrue(s["referenced_review_exact_reconstruction"])
            self.assertLess(s["referenced_review_artifact_bytes"],s["compact_review_artifact_bytes"])
            self.assertEqual(s["fresh_unavailable_count"],1)
        self.assertFalse(x["actual_superiority_proven"]);self.assertEqual(x["real_source_reads"],0)

    def test_catalog_materialization_benchmark_same_current_projection_and_native_gates(self):
        x=evaluate_catalog_materialization(repeats=1)
        self.assertEqual([s["explicitly_materialized_cases"] for s in x["scenarios"]],[3,7])
        self.assertEqual([s["unrequested_case_count"] for s in x["scenarios"]],[0,1])
        for s in x["scenarios"]:
            n=s["explicitly_materialized_cases"]
            self.assertEqual(s["exact_individual_projection_count"],n)
            self.assertEqual(s["call_counts"]["single"],dict(compact_pin_checks=n,catalog_checks=n,native_current_route_checks=n))
            self.assertEqual(s["call_counts"]["batch"],dict(compact_pin_checks=1,catalog_checks=1,native_current_route_checks=n))
        self.assertEqual(x["real_source_reads"],0);self.assertFalse(x["actual_superiority_proven"])


    def test_catalog_current_window_benchmark_exact_native_worksheets(self):
        x=evaluate_catalog_materialization(repeats=1,window_planning=True)
        self.assertEqual([s["exact_native_worksheets"] for s in x["scenarios"]],[3,7])
        self.assertEqual([s["unrequested_case_count"] for s in x["scenarios"]],[0,1])
        for s in x["scenarios"]:
            n=s["exact_native_worksheets"]
            self.assertEqual(s["call_counts"]["two_stage"],dict(catalog_context_checks=1,native_route_checks=2*n))
            self.assertEqual(s["call_counts"]["direct"],dict(catalog_context_checks=1,native_route_checks=n))
            self.assertEqual(s["returned_window_count"],2*n)
            self.assertGreater(s["omitted_windows"],0)
            self.assertGreater(s["unreviewed_associations"],0)
            self.assertGreater(s["unassigned_tasks"],0)
            self.assertLess(s["direct_worksheet_envelope_bytes"],s["baseline_intermediate_projection_bytes"])
        self.assertEqual(x["real_source_reads"],0);self.assertFalse(x["actual_superiority_proven"])

    def test_catalog_window_checkpoint_benchmark_exact_native_mixed_resume(self):
        x=evaluate_catalog_materialization(repeats=1,checkpoint_updates=True)
        self.assertEqual([s["exact_native_checkpoints"] for s in x["scenarios"]],[3,7])
        self.assertEqual([s["appended_cases"] for s in x["scenarios"]],[2,4])
        self.assertEqual([s["unrequested_case_count"] for s in x["scenarios"]],[0,1])
        for s in x["scenarios"]:
            n=s["exact_native_checkpoints"];apps=s["appended_cases"];starts=s["started_cases"]
            self.assertEqual(s["call_counts"]["two_stage"],dict(catalog_context_checks=1,native_route_checks=n+starts+2*apps))
            self.assertEqual(s["call_counts"]["direct"],dict(catalog_context_checks=1,native_route_checks=starts+2*apps))
            self.assertEqual(s["retained_raw_batches"],n+apps)
            self.assertEqual(s["failed_with_recorded_associations"],apps)
            self.assertEqual(s["context_hold_associations"],starts)
            self.assertGreater(s["unseen_associations"],0)
            self.assertGreater(s["unassigned_tasks"],0)
            self.assertLess(s["direct_checkpoint_envelope_bytes"],s["baseline_intermediate_projection_bytes"])
        self.assertEqual(x["real_source_reads"],0);self.assertFalse(x["actual_superiority_proven"])

    def test_catalog_original_window_completion_benchmark_exact_chain_and_companions(self):
        x=evaluate_catalog_materialization(repeats=1,root_completion=True)
        self.assertEqual([s["exact_ordinary_events"] for s in x["scenarios"]],[3,8])
        for s in x["scenarios"]:
            n=s["exact_ordinary_events"]
            self.assertEqual(s["exact_native_window_companions"],n)
            self.assertEqual(s["call_counts"]["two_stage"],dict(root_restores=2,native_next_views=n+1,native_completions=2*n))
            self.assertEqual(s["call_counts"]["direct"],dict(root_restores=1,native_next_views=n,native_completions=n))
            self.assertEqual(s["known_contrary_notes"]+s["unknown_notes"],n)
            self.assertGreater(s["known_contrary_notes"],0)
        self.assertEqual(x["real_source_reads"],0);self.assertFalse(x["actual_superiority_proven"])
