"""Controlled negative controls for retaining one unpriced direct cost."""
import copy
import unittest
from goal4_bundled_cost import restore_unpriced_bundled_cost

class BundledCostTests(unittest.TestCase):
    def setUp(self):
        self.previous={'unit':'one service','revenue':'price','direct_costs':'hours * wage + material',
          'covers':{'materials':['material']},'inputs':[{'name':'material','role':'cost','low':15,'high':22,
            'finding_ids':[],'meaning':'wholesale material expense'}]}
        self.answer=copy.deepcopy(self.previous)
        self.answer['direct_costs']='hours * wage'
        self.answer['covers']['materials']='No separate material cost because included in revenue price.'
        self.answer['inputs'][0].update(low=0,high=0,meaning='material cost is already embedded in the service price')
        self.objections=[dict(concerns='material',kind='wrong_value',low=0,high=0,
                             what_is_wrong='The material is already embedded in the service price; double counts the expense.')]
    def repair(self,wrong=True):
        return restore_unpriced_bundled_cost(self.previous,self.answer,self.objections,wrong,
                                             lambda gross,direct:(direct,[]))
    def test_restore_as_unknown_not_prior_guess_or_zero(self):
        before=copy.deepcopy((self.previous,self.answer,self.objections))
        out,receipt=self.repair()
        self.assertEqual(out['inputs'][0]['low'],None)
        self.assertEqual(out['inputs'][0]['high'],None)
        self.assertEqual(out['covers']['materials'],['material'])
        self.assertEqual(out['direct_costs'],'(hours * wage) + material')
        self.assertEqual(receipt['authority'],'UNPRICED_COST_RESTORATION_NOT_EVIDENCE')
        self.assertEqual((self.previous,self.answer,self.objections),before)
    def test_fail_closed_when_buyer_valid_or_cost_real_or_scope_changes(self):
        self.assertEqual(self.repair(False),(self.answer,None))
        for obj,key,value in [(self.previous['inputs'][0],'finding_ids',['real']),
             (self.answer['inputs'][0],'finding_ids',['real-zero']),
             (self.answer['inputs'][0],'low',5),(self.answer,'unit','different service'),
             (self.answer,'revenue','price * count'),(self.answer,'direct_costs','hours * wage + other'),
             (self.previous,'direct_costs','hours * wage + material * count'),
             (self.previous['covers'],'materials',['material','other']),
             (self.answer['covers'],'materials','Supplier supplies materials for free under contract.'),
             (self.objections[0],'what_is_wrong','A supplier quote proves zero cost.')]:
            original=obj[key];obj[key]=value
            with self.subTest(key=key,value=value):self.assertEqual(self.repair(),(self.answer,None))
            obj[key]=original

if __name__=='__main__':unittest.main()
