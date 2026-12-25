"""Controlled regressions for real paid line 45's rejected annotation shape."""
import copy
import unittest
import investigation as inv

class PeriodFeeAnnotation(unittest.TestCase):
    def setUp(self):
        self.prev={'unit':'one sale paid by store credit','inputs':[
            {'name':'sale','role':'revenue','low':None,'high':None,'finding_ids':[]},
            {'name':'payment_fee','role':'cost','low':None,'high':None,'finding_ids':[]},
        ],'revenue':'sale','direct_costs':'payment_fee','support':{t:{'established':False} for t in inv.TOPICS}}
        self.f=[{'id':'month','unit':'USD per month','low':5,'high':5,'basis':'observed','source_kind':'web',
                 'quote':'A $5 monthly fee is deducted for mailed checks.'}]
        self.patch={'input_updates':[{'name':'monthly_fee','role':'cost','low':5,'high':5,'finding_ids':['month'],
                         'meaning':'Monthly fee for mailed checks'},
                        {'name':'payment_fee','low':None,'high':None,'finding_ids':[]}],
                    'input_remove':[],'cover_updates':{},
                    'support_updates':{'monthly_fee':{'reason':'Monthly fee not allocated per sale without volume','finding_ids':['month']},
                        'payment_fee':{'reason':'No per-transaction fee evidence; monthly amount cannot be allocated','finding_ids':['month']}},
                    'set':{'decisive_gap':'payment fee per sale'}}
    def repair(self):
        before=copy.deepcopy((self.prev,self.patch,self.f))
        out=inv.retain_unallocated_period_fee_annotation(self.prev,self.patch,self.f)
        self.assertEqual(before,(self.prev,self.patch,self.f))
        return out
    def test_retain_annotations_but_never_admit_support_or_convert_period_fee(self):
        with self.assertRaisesRegex(ValueError,'unknown category'):
            inv.apply_model_patch(self.prev,self.patch)
        out, receipts=self.repair()
        self.assertEqual(out['support_updates'],{})
        self.assertEqual(receipts[0]['unapplied_support_annotations'],self.patch['support_updates'])
        model=inv.apply_model_patch(self.prev,out)
        self.assertEqual(model['support'],self.prev['support'])
        self.assertEqual(model['direct_costs'],self.prev['direct_costs'])
        self.assertIsNone(next(x for x in model['inputs'] if x['name']=='payment_fee')['low'])
        self.assertEqual(next(x for x in model['inputs'] if x['name']=='monthly_fee')['low'],5)
    def test_confirmed_support_or_mixed_gate_does_not_get_discarded(self):
        self.prev['support']['cash_timing']['established']=True
        self.assertEqual(self.repair(),(self.patch,[]))
        self.prev['support']['cash_timing']['established']=False
        self.patch['support_updates']['cash_timing']={'established':False}
        self.assertEqual(self.repair(),(self.patch,[]))
    def test_cost_cannot_be_used_or_transferred(self):
        self.patch['set']['direct_costs']='monthly_fee'
        self.assertEqual(self.repair(),(self.patch,[]))
        del self.patch['set']['direct_costs']
        self.patch['input_updates'][1]['low']=5
        self.patch['input_updates'][1]['high']=5
        self.assertEqual(self.repair(),(self.patch,[]))
    def test_invalid_period_source_and_unknown_annotation_refused(self):
        self.f[0]['unit']='USD per sale'
        self.assertEqual(self.repair(),(self.patch,[]))
        self.f[0]['unit']='USD per month'
        self.patch['support_updates']['monthly_fee']['finding_ids']=['bogus']
        self.assertEqual(self.repair(),(self.patch,[]))
    def test_new_annotation_used_as_established_or_non_explicit_unknown_refused(self):
        self.patch['support_updates']['monthly_fee']['established']=True
        self.assertEqual(self.repair(),(self.patch,[]))
        del self.patch['support_updates']['monthly_fee']['established']
        self.patch['support_updates']['monthly_fee']['reason']='ordinary fee'
        self.assertEqual(self.repair(),(self.patch,[]))
if __name__=='__main__': unittest.main()
