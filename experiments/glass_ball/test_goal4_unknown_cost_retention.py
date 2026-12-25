"""Controlled unit tests for the exact unrelated coverage repair boundary."""
import copy
import unittest
import investigation as inv
from goal4_unknown_cost_retention import preserve_dropped_cost
from test_goal4_retained_cost_context import MODEL,RESULT,WRONG,ALT

class UnknownCostRetention(unittest.TestCase):
    def setUp(self):
        self.model=copy.deepcopy(MODEL)
        self.model['covers']={'equipment':['truck_rental_per_day','job_days','fuel_per_job'],'permit':['old permit prose']}
        self.delta={'input_remove':['truck_rental_per_day'],'input_updates':[],'support_updates':{},
                   'cover_updates':{'equipment':['fuel_per_job'],'permit':'Permit applicability still unknown'},
                   'set':{'direct_costs':'fuel_per_job'}}
        self.error='permit is said to be paid for by old permit prose, which direct_costs does not use'
    def go(self):
        old=copy.deepcopy((self.model,self.delta))
        out=preserve_dropped_cost(self.model,self.delta,self.error,[WRONG,ALT],compute=lambda *a,**k:RESULT,
                                  standing={'fixture':True},states=inv.unit_economics.states,example=inv.EXAMPLE)
        self.assertEqual(old,(self.model,self.delta))
        return out
    def test_exact_omission_restores_unknown_and_cost_formula(self):
        fixed,receipt=self.go()
        self.assertEqual(fixed['input_remove'],[])
        self.assertEqual(fixed['set']['direct_costs'],self.model['direct_costs'])
        self.assertEqual(fixed['cover_updates']['equipment'],self.model['covers']['equipment'])
        self.assertIsNone(fixed['input_updates'][0]['low'])
        self.assertIsNone(fixed['input_updates'][0]['high'])
        self.assertEqual(fixed['input_updates'][0]['finding_ids'],[])
        self.assertFalse(receipt[0]['scope_verified'])
    def test_no_projection_for_other_economics_or_express_cost_repair(self):
        tests=[{'set':{'direct_costs':'fuel_per_job + replacement_cost'}},
               {'set':{'direct_costs':'fuel_per_job','revenue':'new_price'}},
               {'input_updates':[{'name':'supplier_cost','low':1,'high':1}]},
               {'support_updates':{'demand':{'established':True}}},
               {'input_remove':['truck_rental_per_day','job_days']}]
        original=copy.deepcopy(self.delta)
        for fields in tests:
            self.delta=original|fields
            self.assertEqual(self.go(),(self.delta,[]))
        self.delta=original
        self.error='truck_rental_per_day which direct_costs does not use'
        self.assertEqual(self.go(),(self.delta,[]))

    def test_retry_permit_requires_exact_carried_claim_and_no_new_license_evidence(self):
        from goal4_unknown_cost_retention import preserve_retry_permit
        from goal4_permit_carry import MATERIALS,NAME
        self.model['unit']='USD per job'
        self.model['startup']=[]
        self.model['support']={'obligations':{'established':False,'finding_ids':[]}}
        old='Operator must hold a commercial waste‑hauler license; no separate permit cost identified.'
        self.model['covers'].update(materials=[MATERIALS],permit=[old])
        answer=copy.deepcopy(self.model)
        answer['inputs'][0].update(low=None,high=None,finding_ids=[])
        answer['covers'].update(materials='There are no material purchases; the junk is waste, so no material cost applies.',
                               permit='Operator must hold a commercial waste‑hauler license; no separate permit fee is required.')
        fixed,note=preserve_retry_permit(self.model,answer,[{'input':'truck_rental_per_day'}],[WRONG,ALT],True)
        self.assertIsNotNone(note)
        self.assertEqual(fixed['covers']['permit'],[NAME])
        self.assertIsNone(fixed['inputs'][-1]['low'])
        self.assertIsNone(fixed['inputs'][0]['low'])
        self.assertEqual(preserve_retry_permit(self.model,answer,[{}],[dict(ALT,what='license fee'),WRONG],True),(answer,None))
        self.assertEqual(preserve_retry_permit(self.model,answer,[{}],[WRONG,ALT],False),(answer,None))
