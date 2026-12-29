"""Controlled exact review history deduplication and bounded comparison work."""
import unittest
from execution_workbench_decisions import (
    _parent_candidate_reviews,_parent_candidate_state,MAX_PARENT_CANDIDATE_REVIEWS,
)
from execution_workbench_scope_adjudication import prepare_scope_adjudication,MAX_SCOPE_RECORDS
from test_execution_workbench_scope_adjudication import CASES,fixture


class CountingRecord(dict):
    comparisons=0

    def __eq__(self,other):
        type(self).comparisons+=1
        return super().__eq__(other)


def scope_fixture():
    args=fixture(CASES[0])
    p=prepare_scope_adjudication(*args,[])
    aid=p["cells"][0]["scope_records"][0]["assessment_id"]
    return args,aid


def assessment(aid,reason,state="MATCHED_CONTEXT"):
    return dict(assessment_id=aid,scope_match=state,reason=reason)


def disposition(aid,reason,state="NOT_RELEVANT"):
    return dict(candidate_id=aid,disposition=state,reason=reason)


class ReviewDedupCost(unittest.TestCase):
    def test_parent_dispositions_do_not_compare_every_preceding_review(self):
        aid="a"*64
        rows=[CountingRecord(disposition(aid,"Controlled distinct reason "+str(i))) for i in range(1000)]
        CountingRecord.comparisons=0
        original,grouped=_parent_candidate_reviews(rows)
        self.assertLessEqual(CountingRecord.comparisons,2*len(rows))
        self.assertIs(original,rows)
        self.assertEqual(grouped[aid],rows)
        self.assertEqual(_parent_candidate_state(grouped[aid]),"NOT_RELEVANT")

    def test_scope_assessments_do_not_compare_every_preceding_review(self):
        args,aid=scope_fixture()
        rows=[CountingRecord(assessment(aid,"Controlled distinct reason "+str(i))) for i in range(1000)]
        CountingRecord.comparisons=0
        p=prepare_scope_adjudication(*args,rows)
        self.assertLessEqual(CountingRecord.comparisons,2*len(rows))
        row=next(e for c in p["cells"] for e in c["scope_records"] if e["assessment_id"]==aid)
        self.assertEqual(row["assessments"],rows)
        self.assertEqual(p["assessment_history"],rows)
        self.assertFalse(p["execution_authorized"])

    def test_exact_raw_identity_order_and_conflicts(self):
        args,aid=scope_fixture()
        other="b"*64
        for build,group in ((assessment,"assessment_id"),(disposition,"candidate_id")):
            with self.subTest(kind=group):
                state="UNKNOWN" if group=="assessment_id" else "UNRESOLVED"
                rows=[build(aid,"Same exact reason"),build(aid,"Same exact reason"),build(aid," Same exact reason "),
                      build(" "+aid+" ","Same exact reason"),build(aid,"Different reason",state),build(other,"Separate id")]
                expected=[r for j,r in enumerate(rows[:5]) if r not in rows[:j]]
                if group=="assessment_id":
                    p=prepare_scope_adjudication(*args,rows)
                    record=next(e for c in p["cells"] for e in c["scope_records"] if e["assessment_id"]==aid)
                    self.assertEqual(record["assessment_status"],"CONFLICT")
                    self.assertEqual(record["assessments"],expected)
                    self.assertEqual(p["assessment_history"],rows)
                    self.assertIn(rows[-1],p["inactive_or_unmatched_assessments"])
                else:
                    original,grouped=_parent_candidate_reviews(rows)
                    self.assertEqual(grouped[aid],expected)
                    self.assertEqual(grouped[other],[rows[-1]])
                    self.assertEqual(_parent_candidate_state(grouped[aid]),"CONFLICT")
                    self.assertEqual(original,rows)

    def test_malformed_or_over_capacity_history_still_rejected(self):
        args,aid=scope_fixture()
        for rows in ([assessment(aid,"Valid") for _ in range(MAX_SCOPE_RECORDS+1)],
                     [assessment(aid,"")],[assessment(aid,"Reason","UNSUPPORTED")]):
            with self.assertRaises(ValueError):prepare_scope_adjudication(*args,rows)
        for rows in ([disposition(aid,"Valid") for _ in range(MAX_PARENT_CANDIDATE_REVIEWS+1)],
                     [disposition(aid,"")],[disposition(aid,"Reason","UNSUPPORTED")]):
            with self.assertRaises(ValueError):_parent_candidate_reviews(rows)

if __name__=="__main__":unittest.main()
