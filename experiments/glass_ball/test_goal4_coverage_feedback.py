"""CPU-supplied coverage defects in one targeted repair (no gate changes)."""
import copy
import unittest

import investigation as inv

class CoverageFeedback(unittest.TestCase):
    def setUp(self):
        self.model = {
            'inputs': [
                {'name':'price','role':'revenue','low':None,'high':None},
                {'name':'material_cost','role':'cost','low':None,'high':None},
            ],
            'revenue':'price', 'direct_costs':'material_cost',
            'covers': {'labour':[], 'materials':['material_cost'],
                       'equipment':'not required for this task',
                       'disposal':'included in the price',
                       'permit':['permit_cost']},
        }

    def test_all_coverage_defects_supplied_at_once_without_editing_model(self):
        old = copy.deepcopy(self.model)
        got = inv.patch_coverage_feedback(self.model, [], True, 'missing price evidence')
        self.assertEqual(got, inv.uncovered(self.model, {}))
        for item in ('labour','disposal','permit'):
            self.assertIn(item, got)
        self.assertNotIn('materials', got)
        self.assertEqual(self.model, old)
        # The same invalid candidate still cannot pass the old validator.
        self.assertTrue(inv.uncovered(self.model, {}))

    def test_fully_reported_error_not_repeated_but_truncated_one_is(self):
        all_issues = inv.uncovered(self.model,{})
        self.assertIsNone(inv.patch_coverage_feedback(self.model, [], True, all_issues))
        self.assertEqual(inv.patch_coverage_feedback(self.model,[],True,all_issues[:55]),all_issues)

    def test_clean_coverage_does_not_invent_issues_or_support(self):
        self.model['covers'].update(labour='owner performs work without hired labour',
                                    disposal='no waste from this process',
                                    permit='no permit for this operation')
        self.assertIsNone(inv.patch_coverage_feedback(self.model,[],True,None))
        # No inference about truth of these assertions or missing prices.
        self.assertEqual(self.model['inputs'][0]['low'],None)

    def test_general_transaction_requires_evidenced_nonapplicability(self):
        self.model['covers']={'fulfillment':['material_cost'],
            'acquisition':{'reason':'existing direct distribution arrangement','finding_ids':['missing']},
            'payment':[], 'overhead':[], 'obligations':[]}
        got=inv.patch_coverage_feedback(self.model,[],False,None)
        self.assertIn('acquisition',got)
        self.assertNotIn('labour',got)
        self.assertIn('obligations',got)
        self.assertEqual(got,inv.uncovered_general(self.model,[]))

    def test_unreadable_expression_is_left_to_normal_validator(self):
        self.model['direct_costs']='(material_cost +'
        self.assertIsNone(inv.patch_coverage_feedback(self.model,[],True,None))
        self.assertIsNone(inv.patch_coverage_feedback(None,[],True,None))

if __name__=='__main__':
    unittest.main()
