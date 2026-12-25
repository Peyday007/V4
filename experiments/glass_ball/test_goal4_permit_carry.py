"""Controlled contracts for an unpriced obligation; actual capture replay is separate."""
import copy
import unittest

from goal4_permit_carry import preserve_unpriced_permit

class PermitCarryTests(unittest.TestCase):
    def setUp(self):
        self.previous={
            'unit':'USD per job','revenue':'price','direct_costs':'truck_rental * days + fuel',
            'inputs':[dict(name='price',role='revenue',low=100,high=200,finding_ids=['offer']),
                      dict(name='truck_rental',role='cost',low=10,high=20,finding_ids=['equipment']),
                      dict(name='days',role='assumption',low=1,high=1,finding_ids=[]),
                      dict(name='fuel',role='cost',low=4,high=8,finding_ids=[])],
            'covers':{'labour':['hours'],'materials':'No material purchases; junk is waste.',
                      'equipment':['truck_rental','days','fuel'],'disposal':['disposal'],
                      'permit':'Operator must hold a special license; no separate permit cost identified.'},
            'startup':[],'support':{'obligations':{'established':False,'finding_ids':[],'reads':'Licensing unknown.'}}
        }
        self.answer=copy.deepcopy(self.previous)
        for part in ('materials','permit'):
            self.answer['covers'][part]=[self.previous['covers'][part]]
        self.findings=[dict(id='offer',quote='A bulk service price $100-$200',what='generic price')]
    def repair(self,wrong=True):
        return preserve_unpriced_permit(self.previous,self.answer,self.findings,wrong)
    def test_exact_carried_prose_not_absence_and_no_mutation(self):
        snapshot=copy.deepcopy((self.previous,self.answer,self.findings))
        result,receipt=self.repair()
        self.assertIsNotNone(receipt)
        self.assertEqual(result['covers']['materials'],self.previous['covers']['materials'])
        self.assertEqual(result['covers']['permit'],['permit_cost_per_job'])
        row=result['inputs'][-1]
        self.assertEqual((row['role'],row['low'],row['high'],row['finding_ids']),('cost',None,None,[]))
        self.assertEqual(result['inputs'][:-1],self.answer['inputs'])
        self.assertEqual(result['direct_costs'],'(truck_rental * days + fuel) + permit_cost_per_job')
        self.assertEqual(result['support'],self.answer['support'])
        self.assertEqual(receipt['authority'],'UNKNOWN_PERMIT_SCOPE_AND_COST_NOT_EVIDENCE')
        self.assertEqual((self.previous,self.answer,self.findings),snapshot)
    def test_no_source_or_scope_substitution_and_preserve_other_costs(self):
        self.assertEqual(self.repair(False),(self.answer,None))
        for obj,key,value in [
            (self.answer['covers'],'permit',['No permit or fee required.']),
            (self.answer['covers'],'materials',['No materials needed because included in price.']),
            (self.answer['covers'],'equipment',['fuel']),
            (self.answer,'direct_costs','fuel'),
            (self.answer,'unit','USD per year'),
            (self.answer['inputs'][1],'high',100),
            (self.answer,'startup',[{'what':'licensing cost'}]),
            (self.answer['support']['obligations'],'established',True),
            (self.previous['covers'],'permit','Local permit is unnecessary.'),
            (self.answer['inputs'][1],'name','licensing_fee'),
        ]:
            original=obj[key];obj[key]=value
            with self.subTest(key=key,value=value):
                self.assertEqual(self.repair(),(self.answer,None))
            obj[key]=original
        self.findings.append(dict(id='law',quote='A state permit is required and costs $15.'))
        self.assertEqual(self.repair(),(self.answer,None))
        self.findings.pop()
        self.answer['inputs'].append(dict(name='annual_license',role='cost',low=None,high=None))
        self.assertEqual(self.repair(),(self.answer,None))

if __name__=='__main__':unittest.main()
