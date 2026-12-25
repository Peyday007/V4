import unittest
import investigation as inv

class WrongBuyer(unittest.TestCase):
    def setUp(self):
        self.support={t:{'established':True} for t in inv.TOPICS}
        self.r={'best':-10,'worst':-40,'middle':-25,'unknown':[],'assumed':[]}
        self.stress={'best':-15,'middle':-30,'worst':-50,'unknown':[]}
        self.challenge={'errors':[],'fatal':False}
    def decide(self,wrong,r=None,challenge=None,blocker=None,findings=None):
        return inv.verdict(r or self.r,self.support,challenge or self.challenge,blocker,findings or [],self.stress,looks=2,wrong_buyer=wrong)
    def test_wrong_buyer_negative_best_is_unresolved_not_abandoned(self):
        self.assertEqual(self.decide(False)[0],'ABANDONED')
        v=self.decide(True)
        self.assertEqual(v[0],'OPEN')
        self.assertIn('not what this buyer pays',v[1])
    def test_wrong_buyer_negative_middle_also_unresolved(self):
        r=dict(self.r,best=20)
        self.assertEqual(self.decide(False,r)[0],'ABANDONED')
        self.assertEqual(self.decide(True,r)[0],'OPEN')
    def test_wrong_buyer_positive_remains_unqualified(self):
        r=dict(self.r,best=100,worst=50,middle=75,price_middle=500)
        self.assertEqual(self.decide(True,r)[0],'OPEN')
    def test_separate_evidenced_fatal_blocker_unchanged(self):
        blocker={'finding_ids':['x'],'reason':'Necessary permission unavailable'}
        self.assertEqual(self.decide(True,challenge={'fatal':True,'errors':[]},blocker=blocker,findings=[{'id':'x'}])[0],'ABANDONED')
        self.assertEqual(self.decide(True,challenge={'fatal':True,'errors':[]},blocker=blocker,findings=[{'id':'unrelated'}])[0],'OPEN')
