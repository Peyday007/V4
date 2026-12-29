"""Labeled synthetic exposure histories, no real contact or evidence."""
import copy
import unittest
from test_execution_workbench_cohort import fixture, START, END
from execution_workbench_cohort import design

AT="2026-12-26T00:00:00Z"

def ev(event_id,arm,status="EXPOSURE_CONFIRMED",at=AT):
    return dict(event_id=event_id,arm=arm,status=status,occurred_at=at,receipt_ids=["ev-"+event_id])

def record(unit,events,complete=True):
    return dict(unit_id=unit,complete=complete,events=events,receipt_ids=["history-"+unit])

def setup():
    p,e,o,_=fixture();return p,e,design(p,e,**o)

class ExposureTests(unittest.TestCase):
    def test_complete_population_crossover_and_missing_never_reassign(self):
        from execution_workbench_exposure import review
        from execution_workbench_cli import dispatch
        p,e,d=setup()
        rows=[record("c1",[ev("a","control")]),
              record("c2",[ev("b","variant"),ev("c","control")]),
              record("v1",[ev("d","control")])]
        r=review(p,e,d,rows,observed_through=END)
        by={u["unit_id"]:u for u in r["units"]}
        self.assertEqual(by["c1"]["known_relation"],"ASSIGNED_ONLY_OBSERVED")
        self.assertEqual(by["c2"]["known_relation"],"BOTH_ARMS_OBSERVED")
        self.assertEqual(by["v1"]["known_relation"],"OTHER_ONLY_OBSERVED")
        self.assertEqual(by["v2"]["coverage_status"],"MISSING_HISTORY")
        self.assertEqual(r["arms"]["control"]["eligible_count"],2)
        self.assertEqual(r["arms"]["variant"]["eligible_count"],2)
        self.assertEqual(r["arms"]["control"]["known_crossover_units"],1)
        self.assertEqual(r["arms"]["variant"]["known_crossover_units"],1)
        self.assertEqual(r["arms"]["variant"]["missing_history_units"],1)
        self.assertEqual(r["review_route"],"RECONCILE_EXPOSURE_CONTEXT")
        self.assertFalse(r["actual_receipts_authenticated"])
        self.assertFalse(r["execution_authorized"])
        self.assertEqual({u["unit_id"]:u["assigned_arm"] for u in r["units"]},
                         {a["unit_id"]:a["arm"] for a in d["assignments"]})
        self.assertEqual(dispatch(dict(operation="review_matched_exposure",packet=p,experiment=e,design=d,records=rows,observed_through=END)),r)

    def test_no_exposure_not_inferred_from_attempt_or_partial_or_unknown(self):
        from execution_workbench_exposure import review
        p,e,d=setup()
        rows=[record("c1",[]),record("c2",[ev("attempt","control","ATTEMPT_ONLY")]),
              record("v1",[ev("unknown",None),ev("post","variant",at="2027-01-02T00:00:00Z")]),
              record("v2",[ev("known","control")],complete=False)]
        r=review(p,e,d,rows,observed_through=END)
        by={u["unit_id"]:u for u in r["units"]}
        self.assertTrue(by["c1"]["conditional_no_exposure_asserted"])
        for uid in ("c2","v1","v2"):
            self.assertFalse(by[uid]["conditional_no_exposure_asserted"])
        self.assertEqual(by["c2"]["coverage_status"],"COMPLETE_DECLARED_UNRESOLVED_EVENTS")
        self.assertEqual(by["v1"]["unknown_arm_confirmed_count"],1)
        self.assertEqual(by["v1"]["outside_window_event_count"],1)
        self.assertEqual(by["v2"]["coverage_status"],"INCOMPLETE_HISTORY")
        self.assertEqual(by["v2"]["known_relation"],"OTHER_ONLY_OBSERVED")
        # Known adverse observation remains visible even with incomplete history.
        self.assertEqual(r["arms"]["variant"]["known_crossover_units"],1)
        self.assertEqual(r["arms"]["control"]["conditional_no_exposure_units"],1)

    def test_exact_inclusive_common_window_and_no_history_still_complete_denominator(self):
        from execution_workbench_exposure import review
        p,e,d=setup()
        rows=[record("v2",[ev("pre","control",at="2026-12-25T12:59:59Z"),
                           ev("start","variant",at=START),ev("end","variant",at=END),
                           ev("after","control",at="2027-01-01T13:00:01Z")])]
        out=review(p,e,d,rows,observed_through=END)
        unit=next(u for u in out["units"] if u["unit_id"]=="v2")
        self.assertEqual([x["window_status"] for x in unit["events"]],
                         ["BEFORE_WINDOW","IN_WINDOW","IN_WINDOW","AFTER_WINDOW"])
        self.assertEqual(unit["known_relation"],"ASSIGNED_ONLY_OBSERVED")
        self.assertEqual(unit["confirmed_in_window_count"],2)
        self.assertEqual(unit["outside_window_event_count"],2)
        self.assertIn("OUTSIDE_WINDOW_EVENT_CONTEXT",unit["review_reasons"])
        empty=review(p,e,d,[],observed_through=END)
        self.assertEqual(len(empty["units"]),4)
        self.assertEqual(sum(a["missing_history_units"] for a in empty["arms"].values()),4)
        self.assertEqual(sum(a["conditional_no_exposure_units"] for a in empty["arms"].values()),0)
        self.assertEqual(len(empty["review_tasks"]),4)

    def test_scope_identity_window_fail_closed_and_clean_is_not_authentication(self):
        from execution_workbench_exposure import review
        p,e,d=setup()
        rows=[record(a["unit_id"],[ev(a["unit_id"],a["arm"])]) for a in d["assignments"]]
        good=review(p,e,d,rows,observed_through=END)
        self.assertEqual(good["review_route"],"INDEPENDENT_EXPOSURE_REVIEW_REQUIRED")
        self.assertEqual(good["arms"]["control"]["known_assigned_only_units"],2)
        self.assertFalse(good["actual_exposure_authenticated"])
        self.assertFalse(good["assignment_authenticated"])
        self.assertFalse(good["causal_superiority_proven"])
        for bad in ([*rows,rows[0]],[dict(rows[0],unit_id="unknown"),*rows[1:]],
                    [dict(rows[0],receipt_ids=["elig-c1"]),*rows[1:]],
                    [dict(rows[0],events=[ev("c2","control")]),*rows[1:]],
                    [dict(rows[0],events=[ev("bad","control","PAID")]),*rows[1:]],
                    [dict(rows[0],events=[ev("bad","foreign")]),*rows[1:]],
                    [dict(rows[0],complete=1),*rows[1:]],
                    [dict(rows[0],events=[ev("bad","control",at="invalid")]),*rows[1:]]):
            with self.assertRaises(ValueError):review(p,e,d,bad,observed_through=END)
        with self.assertRaises(ValueError):review(p,e,d,rows,observed_through=START)
        changed=copy.deepcopy(d);changed["assignments"][0]["arm"]="variant"
        with self.assertRaises(ValueError):review(p,e,changed,rows,observed_through=END)
