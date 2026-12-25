"""Tests use controlled fixtures; historical evidence is replayed separately."""
import copy
import unittest
from goal4_tier_proxy import deferred_tier_retry

class TierProxyTests(unittest.TestCase):
    def setUp(self):
        self.frame={'customer':'Facilities manager of mid-size office buildings',
                    'job':'One unit supplies and installs 12 filters.'}
        self.model={'unit':'quarterly HVAC filter change (12) for office building',
                    'revenue':'revenue_price', 'inputs':[
                    {'name':'revenue_price','role':'revenue','low':60,'high':60,'finding_ids':['a','b']},
                    {'name':'filter_count','role':'choice','low':12,'high':12,'finding_ids':[],
                     'meaning':'Number of filters replaced as defined in the job.'}]}
        self.findings=[dict(id='a',quote='Minimum charge: $30.00 includes up to 4 filters. Each additional filter: $3.75 Includes free inspection, labor and materials.',
                          low=30,high=30,unit='per service visit (up to 4 filters)',supports='economics',basis='observed',source_kind='web',url='https://example.test/tariff'),
                       dict(id='b',quote='Each additional filter: $3.75 Includes free inspection, labor and materials.',
                          low=3.75,high=3.75,unit='per additional filter',supports='economics',basis='observed',source_kind='web',url='https://example.test/tariff')]
        self.result={'unknown':['revenue_price'],'dropped':{'revenue_price':'no cited finding states 60'},'known':{'filter_count':[12,12]},'best':None,'worst':None}
    def run_case(self):
        return deferred_tier_retry(self.model,self.result,self.findings,self.frame)
    def test_exact_reference_only_and_no_mutation(self):
        before=copy.deepcopy((self.model,self.result,self.findings,self.frame))
        got=self.run_case()
        self.assertEqual(got['reference_only_total_usd'],'60.00')
        self.assertEqual(got['authority'],'REFERENCE_ONLY_BUYER_UNVERIFIED')
        self.assertEqual((self.model,self.result,self.findings,self.frame),before)
    def test_bad_math_wrong_scope_and_no_known_quantity(self):
        for obj,key,value in [(self.model['inputs'][0],'low',59),(self.findings[1],'url','https://example.test/other'),
                              (self.findings[0],'basis','estimate'),(self.frame,'customer','Homeowner'),
                              (self.frame,'job','One service visit for 20 filters.'),
                              (self.model['inputs'][1],'role','assumption'),(self.result,'known',{}),
                              (self.findings[1],'quote','Each additional filter: $3.75, commercial office buildings only.')]:
            original=obj[key]; obj[key]=value
            with self.subTest(key=key,value=value): self.assertIsNone(self.run_case())
            obj[key]=original
    def test_possible_buyer_price_or_other_unknown_revenue_retains_retry(self):
        self.findings.append(dict(id='c',quote='Commercial office buildings pay $90 per visit.',low=90,high=90,
                                  basis='observed', supports='economics', source_kind='web'))
        self.assertIsNone(self.run_case())
        self.findings[-1]['quote']='Commercial office buildings pay $90 per visit; technician wage is $20.'
        self.assertIsNone(self.run_case())
        self.findings.pop()
        self.result['unknown'].append('another_revenue')
        self.model['inputs'].append({'name':'another_revenue','role':'revenue'})
        self.assertIsNone(self.run_case())
    def test_price_not_unknown_or_revenue_expression_complex(self):
        self.result['unknown']=[]
        self.assertIsNone(self.run_case())
        self.result['unknown']=['revenue_price']
        self.model['revenue']='revenue_price * filter_count'
        self.assertIsNone(self.run_case())

if __name__=='__main__': unittest.main()
