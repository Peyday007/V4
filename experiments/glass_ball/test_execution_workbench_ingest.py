"""Controlled receipt ingestion fixtures with no actual market evidence."""
import unittest
from test_execution_workbench_sources import inputs, Reader, A, B
from test_execution_workbench import run


def collection_and_notes(req, directives, bodies=None):
    from execution_workbench_sources import collect
    r = collect(req, directives, reader=Reader(bodies or {A: "Fixture A terms.", B: "Fixture B terms."}))
    notes = [dict(review_id=x["review_id"], quote="Fixture A terms." if x["url"] == A else "Fixture B terms.",
                  classification="SUPPORTS_CONTEXT", claim="Synthetic context only",
                  decision_effect="Review before acting") for x in r["review_items"]]
    return r, notes


def ingest(req, ds, r, notes, cutoff="2027-01-01T00:00:00Z"):
    from execution_workbench_sources import ingest_context
    return ingest_context(req, ds, r, notes, recheck_by=cutoff,
                          expected_fingerprint=r["collection_fingerprint"])


class IngestTests(unittest.TestCase):
    def test_full_alternatives_advance_only_context_and_preserve_unknowns(self):
        req, ds = inputs()
        r, notes = collection_and_notes(req, ds)
        result = ingest(req, ds, r, notes)
        self.assertEqual({x["status"] for x in result["findings"]}, {"CONTEXT_READY"})
        self.assertEqual(len(result["findings"]), 2)
        self.assertEqual(len(result["next_request"]["findings"]), 2)
        self.assertEqual(len(result["workbench"]["review_queue"]), 2)
        self.assertEqual([x["lever"] for x in result["workbench"]["next_tasks"]], ["competitors"])
        self.assertEqual(len(result["workbench"]["tasks"]), 19)
        self.assertFalse(result["independent_review_authenticated"])
        self.assertFalse(result["execution_authorized"])
        self.assertIn("captured_at", r)

    def test_missing_alternative_unreviewed_and_partial_stay_pending(self):
        req, ds = inputs()
        for leads in [ds[:1], ds[:2]]:
            r, notes = collection_and_notes(req, leads)
            if len(leads) == 2:
                notes[1]["classification"] = "PARTIAL"
            result = ingest(req, leads, r, notes)
            self.assertEqual(result["findings"], [])
            self.assertEqual(len(result["workbench"]["next_tasks"]), 3)
        r, notes = collection_and_notes(req, ds[:2])
        self.assertEqual(ingest(req, ds[:2], r, notes[:1])["findings"], [])

    def test_contrary_context_requires_conflict_review_not_rejection(self):
        req, ds = inputs()
        r, notes = collection_and_notes(req, ds[:2])
        notes[0]["classification"] = "CONTRADICTS"
        result = ingest(req, ds[:2], r, notes)
        self.assertEqual(result["findings"][0]["status"], "CONFLICT")
        task = next(t for t in result["workbench"]["next_tasks"] if t["lever"] == "permissions")
        self.assertEqual(task["route"], "RESOLVE_CONFLICT")
        self.assertFalse(result["best_proven"])

    def test_expired_recheck_rejected_and_later_expiry_requeues(self):
        req, ds = inputs()
        r, notes = collection_and_notes(req, ds)
        with self.assertRaises(ValueError):
            ingest(req, ds, r, notes, cutoff=req["as_of"])
        result = ingest(req, ds, r, notes)
        later = dict(result["next_request"], as_of="2027-01-02T00:00:00Z")
        self.assertEqual(run(later)["metrics"]["reused_context_tasks"], 0)

    def test_fixture_refuses_real_reader_before_any_network(self):
        from execution_workbench_sources import collect
        from market_sources import Sources
        req, ds = inputs()
        def never(*args, **kwargs):
            raise AssertionError("network access forbidden in fixture")
        with self.assertRaises(ValueError):
            collect(req, ds, reader=Sources(index=object(), fetch=never))


if __name__ == "__main__":
    unittest.main()
