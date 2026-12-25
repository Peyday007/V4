import copy
import unittest
from test_investigation import job,G,STAND
import investigation as inv

class CorrectedBase(unittest.TestCase):
    def test_corrected_unknown_revenue_not_replaced_by_older_complete_sum(self):
        old=job()
        old_result=inv.compute(old,G,standing=STAND)
        new=copy.deepcopy(old)
        new['inputs'][0].update(low=None,high=None,finding_ids=[])
        result=inv.compute(new,G,standing=STAND)
        earlier={'model':old,'result':old_result,'finished_at':'earlier'}
        latest={'model':new,'result':result,'finished_at':'later',
                'corrections':[{'model':old,'result':old_result,
                    'challenge':{'errors':[{'concerns':'price','kind':'wrong_value'}]}}],
                'challenge':{'errors':[{'concerns':'price','kind':'not_evidence'}]}}
        before=copy.deepcopy([earlier,latest])
        chosen=inv.best_earlier([earlier,latest],{f['id']:f for f in G},STAND)
        self.assertEqual(chosen['finished_at'],'later')
        self.assertEqual(chosen['result']['unknown'],['price'])
        self.assertIsNone(chosen['result'].get('middle'))
        self.assertTrue(chosen['preserved_challenge_uncertainty'])
        self.assertEqual([earlier,latest],before)
    def test_unexplained_numerical_regression_does_not_override_prior_sum(self):
        old=job();new=copy.deepcopy(old);new['inputs'][0].update(low=None,high=None,finding_ids=[])
        earlier={'model':old,'result':inv.compute(old,G,standing=STAND),'finished_at':'old'}
        latest={'model':new,'result':inv.compute(new,G,standing=STAND),'finished_at':'new'}
        self.assertEqual(inv.best_earlier([earlier,latest],{f['id']:f for f in G},STAND)['finished_at'],'old')
    def test_fresh_complete_calculation_can_supersede_corrected_unknown(self):
        old=job();new=copy.deepcopy(old);new['inputs'][0].update(low=None,high=None,finding_ids=[])
        before={'model':old,'result':inv.compute(old,G,standing=STAND),'finished_at':'old'}
        uncertain={'model':new,'result':inv.compute(new,G,standing=STAND),'finished_at':'uncertain',
                   'corrections':[{'model':old,'result':before['result'],'challenge':{'errors':[{'concerns':'price'}]}}]}
        latest=dict(before,finished_at='latest')
        self.assertEqual(inv.best_earlier([before,uncertain,latest],{f['id']:f for f in G},STAND)['finished_at'],'latest')
