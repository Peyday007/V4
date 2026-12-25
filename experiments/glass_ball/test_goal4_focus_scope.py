import unittest
import test_goal4_reviewed_source_priority as fixtures
from reviewed_source_priority import prepared_focus_frame

class FocusScopeTest(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ReviewRoutingTest(); fixture.setUp()
        self.query = dict(fixture.query, decision_target='dimension_supplier_access')
        for item in fixture.items:
            item['decision_target'] = self.query['decision_target']
            from reviewed_source_priority import fingerprint, KEYS
            item['id'] = fingerprint([item[k] for k in KEYS])
        fixture.bundle['candidates'][0]['queries'] = [self.query]
        fixture.bundle['question_screen_receipts'] = [dict(q,own_question=True) for q in fixture.items]
        for row, item in zip(fixture.summary['accepted'],fixture.items): row['question_sha256'] = item['id']
        self.frame = dict(fixture.frame,business='Unverified broker hypothesis',biggest_doubt='Actual costs unknown')
        self.candidate = {'name':'candidate','focus_research_frame':self.frame}
        fixture.rebind(); self.reviewed=fixture.route()

    def select(self, candidate=None, question=None, prior=(), reviewed=True):
        return prepared_focus_frame(candidate if candidate is not None else self.candidate,
            question if question is not None else self.query, prior,
            self.reviewed if reviewed else None)

    def test_exact_scope_reuses_only_unverified_frame(self):
        frame, receipt=self.select()
        self.assertEqual(frame['customer'],self.frame['customer'])
        self.assertEqual(frame['job'],self.frame['job'])
        self.assertIsNone(frame['reached_by'])
        self.assertEqual(frame['searches'],[self.query])
        self.assertEqual(len(receipt['reviewed_question_ids']),2)
        self.assertIn('NOT_QUALIFICATION',receipt['authority'])
        self.assertEqual(frame['biggest_doubt'],self.frame['biggest_doubt'])

    def test_no_authority_or_prior(self):
        self.assertIsNone(self.select(reviewed=False))
        self.assertIsNone(self.select(prior=[{'frame':self.frame}]))

    def test_wrong_candidate_question_scope_or_incomplete(self):
        for c,q in [(dict(self.candidate,name='other'),self.query),
                    (self.candidate,dict(self.query,phrase='other question')),
                    (self.candidate,dict(self.query,decision_target='dimension_cash_timing')),
                    (dict(self.candidate,focus_research_frame=dict(self.frame,customer='Homeowners')),self.query),
                    (dict(self.candidate,focus_research_frame=dict(self.frame,job='Different transaction')),self.query),
                    (dict(self.candidate,focus_research_frame=dict(self.frame,biggest_doubt='')),self.query)]:
            self.assertIsNone(self.select(c,q))

    def test_no_opportunistic_scope_equivalence(self):
        self.assertIsNone(self.select(dict(self.candidate,focus_research_frame=dict(self.frame,customer='Property management firms'))))

if __name__=='__main__':unittest.main()
