"""Read-only cross-wave retention with controlled fixture source bodies."""
import copy
import unittest
from test_execution_workbench_sources import inputs
from test_execution_workbench_ingest import collection_and_notes


def wave(req, ds, cutoff="2027-01-01T00:00:00Z"):
    r, notes = collection_and_notes(req, ds)
    return {"request": req, "directives": ds, "collection": r, "notes": notes,
            "expected_fingerprint": r["collection_fingerprint"], "recheck_by": cutoff}


class RetentionTests(unittest.TestCase):
    def test_completed_alternatives_across_waves_need_no_repeat_fetch(self):
        from execution_workbench_retention import merge_context
        req, ds = inputs()
        a, b = wave(req, ds[:1]), wave(req, ds[1:2], "2027-01-02T00:00:00Z")
        result = merge_context(req, [a, b, a])
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(result["findings"][0]["status"], "CONTEXT_READY")
        self.assertEqual(len(result["findings"][0]["source_ids"]), 2)
        self.assertEqual(result["findings"][0]["valid_until"], a["recheck_by"])
        self.assertEqual(result["duplicate_waves"], 1)
        self.assertEqual(len(result["workbench"]["review_queue"]), 1)
        self.assertFalse(result["execution_authorized"])

    def test_expired_and_changed_scope_are_preserved_not_reused(self):
        from execution_workbench_retention import merge_context
        req, ds = inputs()
        a, b = wave(req, ds[:1]), wave(req, ds[1:2], "2027-01-03T00:00:00Z")
        later = dict(req, as_of="2027-01-02T00:00:00Z")
        result = merge_context(later, [a, b])
        self.assertEqual(result["findings"], [])
        self.assertEqual([h["status"] for h in result["history"]], ["EXPIRED", "ACTIVE"])
        changed = copy.deepcopy(req); changed["scope"]["offer"] = "Different offer"
        result = merge_context(changed, [a, b])
        self.assertEqual(result["findings"], [])
        self.assertTrue(all(h["status"] == "OTHER_SCOPE" for h in result["history"]))

    def test_contrary_active_wave_cannot_be_overwritten_by_support(self):
        from execution_workbench_retention import merge_context
        req, ds = inputs()
        a, b = wave(req, ds[:1]), wave(req, ds[1:2])
        contrary = copy.deepcopy(a); contrary["notes"][0]["classification"] = "CONTRADICTS"
        result = merge_context(req, [a, b, contrary])
        self.assertEqual(result["findings"][0]["status"], "CONFLICT")
        self.assertEqual(len(result["history"]), 3)

    def test_new_contrary_context_reopens_provisionally_ready_task(self):
        from execution_workbench_retention import merge_context
        req, ds = inputs()
        a = wave(req, ds[:2])
        ready = merge_context(req, [a])
        contrary = copy.deepcopy(a)
        contrary["notes"][0]["classification"] = "CONTRADICTS"
        result = merge_context(ready["next_request"], [a, contrary])
        self.assertEqual(result["findings"][0]["status"], "CONFLICT")
        task = next(t for t in result["workbench"]["next_tasks"] if t["lever"] == "permissions")
        self.assertEqual(task["route"], "RESOLVE_CONFLICT")
        self.assertEqual(len(result["next_request"]["findings"]), 2)

    def test_new_material_partial_context_reopens_previously_ready_task(self):
        from execution_workbench_retention import merge_context
        req, ds = inputs()
        a = wave(req, ds[:2])
        ready = merge_context(req, [a])
        partial = copy.deepcopy(a)
        partial["notes"][0]["classification"] = "PARTIAL"
        result = merge_context(ready["next_request"], [a, partial])
        self.assertEqual(result["findings"][0]["status"], "UNRESOLVED")
        task = next(t for t in result["workbench"]["next_tasks"] if t["lever"] == "permissions")
        self.assertEqual(task["route"], "RESOLVE_CONFLICT")

    def test_review_later_reuses_same_exact_collected_body(self):
        from execution_workbench_retention import merge_context
        req, ds = inputs()
        a = wave(req, ds[:2])
        unreviewed = copy.deepcopy(a); unreviewed["notes"] = []
        result = merge_context(req, [unreviewed, a])
        self.assertEqual(result["findings"][0]["status"], "CONTEXT_READY")
        self.assertEqual(len(result["findings"][0]["source_ids"]), 2)
        altered = copy.deepcopy(a); altered["collection"]["pages"][0]["text"] = "tampered"
        with self.assertRaises(ValueError):
            merge_context(req, [altered])


if __name__ == "__main__":
    unittest.main()
