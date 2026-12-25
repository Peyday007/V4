"""Supplemental decision pivots: labeled controlled fixtures only."""
import copy
import unittest
from test_execution_workbench import request, run, finding


def pivot():
    return dict(key="processor_access", lever="payment", priority="BLOCKING", depends_on=[],
                question="Can the operator receive cleared deposits under either proposed method?",
                alternatives=["Provider A settlement", "Provider B settlement"],
                decision="Hold the offer if neither route is available",
                evidence_needed="Exact provider operator eligibility and settlement terms")


class PriorityTests(unittest.TestCase):
    def test_independent_material_pivot_does_not_erase_or_unblock_generic_lever(self):
        req = request(); req["supplemental"] = [pivot()]
        res = run(req)
        self.assertEqual(res["next_tasks"][0]["key"], "processor_access")
        self.assertEqual(res["metrics"]["total_levers"], 19)
        self.assertEqual(res["metrics"]["total_tasks"], 20)
        base = next(t for t in res["tasks"] if t["lever"] == "payment" and "key" not in t)
        self.assertEqual(base["route"], "DEFER_PREREQUISITES")
        req["findings"] = [finding(res["next_tasks"][0])]
        res = run(req)
        self.assertEqual(len(res["review_queue"]), 1)
        self.assertEqual(next(t for t in res["tasks"] if t["task_id"] == base["task_id"])["route"],
                         "DEFER_PREREQUISITES")

    def test_priority_change_does_not_invalidate_exact_evidence_but_scope_change_does(self):
        req = request(); req["supplemental"] = [pivot()]
        old = run(req)["next_tasks"][0]["task_id"]
        req["supplemental"][0]["priority"] = "LATER"
        new = next(t for t in run(req)["tasks"] if t.get("key") == "processor_access")
        self.assertEqual(new["task_id"], old)
        req["supplemental"][0]["decision"] = "Different decision"
        self.assertNotEqual(next(t for t in run(req)["tasks"] if t.get("key") == "processor_access")["task_id"], old)

    def test_supplemental_dependencies_preserve_prerequisite_and_reject_cycles(self):
        req = request(); second = dict(pivot(), key="deposit_terms", depends_on=["processor_access"])
        req["supplemental"] = [pivot(), second]
        first = run(req)
        self.assertEqual(next(t for t in first["tasks"] if t.get("key") == "deposit_terms")["route"],
                         "DEFER_PREREQUISITES")
        req["findings"] = [finding(first["next_tasks"][0])]
        self.assertEqual(run(req)["next_tasks"][0]["key"], "deposit_terms")
        bad = copy.deepcopy(req); bad["supplemental"][0]["depends_on"] = ["deposit_terms"]
        with self.assertRaises(ValueError): run(bad)
        with self.assertRaises(ValueError): run(dict(req, supplemental=[pivot(), pivot()]))
        with self.assertRaises(ValueError): run(dict(req, supplemental=[dict(pivot(), key="payment")]))


if __name__ == "__main__":
    unittest.main()
