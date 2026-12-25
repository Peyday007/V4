"""Synthetic competing execution alternatives; no recommendation or result."""
import copy
import unittest
from test_execution_workbench_sources import inputs
from test_execution_workbench_retention import wave


def scenario():
    req, ds = inputs()
    w = wave(req, ds[:2])
    tid = ds[0]["task_id"]
    criteria = [{"key": "access", "question": "Can this operator use this exact route?",
                 "matched_basis": "Same operator, buyer, offer and geography",
                 "decision_consequence": "Do not select until access is independently checked"},
                {"key": "timing", "question": "When are obligations due?",
                 "matched_basis": "Same scope and observation window",
                 "decision_consequence": "Resolve impact on cleared funds"}]
    mappings = [{"criterion": "access", "alternative": item["alternative"],
                 "review_ids": [item["review_id"]], "scope_match": "MATCHED_CONTEXT"}
                for item in w["collection"]["review_items"]]
    return req, [w], tid, criteria, mappings


class DecisionTests(unittest.TestCase):
    def test_matrix_keeps_uncovered_criteria_and_both_alternatives(self):
        from execution_workbench_decisions import challenge
        req, waves, tid, criteria, mappings = scenario()
        r = challenge(req, waves, tid, criteria, mappings)
        self.assertEqual(len(r["cells"]), 4)
        self.assertEqual(len(r["independent_review_queue"]), 2)
        self.assertEqual(len(r["remaining_research"]), 2)
        self.assertIsNone(r["selected_alternative"])
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["matched_scope_authenticated"])

    def test_wrong_alternative_or_expired_evidence_cannot_be_transferred(self):
        from execution_workbench_decisions import challenge
        req, waves, tid, criteria, mappings = scenario()
        bad = copy.deepcopy(mappings); bad[0]["review_ids"] = bad[1]["review_ids"]
        with self.assertRaises(ValueError):
            challenge(req, waves, tid, criteria, bad)
        later = dict(req, as_of="2027-02-01T00:00:00Z")
        r = challenge(later, waves, tid, criteria, mappings)
        self.assertEqual(len(r["independent_review_queue"]), 0)
        self.assertEqual(len(r["remaining_research"]), 4)

    def test_contrary_and_mismatched_scope_do_not_become_winner(self):
        from execution_workbench_decisions import challenge
        req, waves, tid, criteria, mappings = scenario()
        waves[0]["notes"][0]["classification"] = "CONTRADICTS"
        mappings[1]["scope_match"] = "MISMATCH"
        r = challenge(req, waves, tid, criteria, mappings)
        self.assertEqual(len(r["independent_review_queue"]), 0)
        self.assertEqual(len(r["remaining_research"]), 4)
        self.assertTrue(r["active_counterevidence"])
        self.assertIsNone(r["selected_alternative"])

    def test_cli_dispatch_exact_decision_challenge(self):
        from execution_workbench_cli import dispatch
        req, waves, tid, criteria, mappings = scenario()
        r = dispatch(dict(operation="challenge", request=req, waves=waves, task_id=tid,
                          criteria=criteria, mappings=mappings))
        self.assertEqual(r["protocol"], "goal5_untrusted_decision_challenge_v1")


if __name__ == "__main__":
    unittest.main()
